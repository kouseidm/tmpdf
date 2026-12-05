"""Convertir Word, PowerPoint, Excel e imágenes a PDF.

No importa nada de ui/.

- Imágenes: se hacen con PyMuPDF y Pillow (no hace falta nada más).
- Word, PowerPoint y Excel: Python no sabe abrirlos solo. Se necesita un
  programa instalado en el PC. TmPDF usa el que encuentre, en este orden:
    1. Microsoft Office: se maneja con PowerShell (viene con Windows), así que
       no hace falta ninguna librería de Python.
    2. LibreOffice (gratis): se llama por línea de comandos.

Los archivos originales nunca se modifican: se abren en modo solo lectura y el
PDF se escribe en un archivo nuevo con guardado seguro.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from io import BytesIO
from pathlib import Path

try:
    import pymupdf as fitz  # nombre nuevo (PyMuPDF >= 1.24.3)
except ImportError:  # pragma: no cover
    import fitz  # nombre clásico

from PIL import Image, ImageOps

from core.archivos import escribir_seguro
from core.errores import ErrorPDF

TIPOS = {
    "word": (".doc", ".docx", ".rtf", ".odt"),
    "ppt": (".ppt", ".pptx", ".pps", ".ppsx", ".odp"),
    "excel": (".xls", ".xlsx", ".xlsm", ".ods", ".csv"),
    "imagen": (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff", ".webp"),
}
NOMBRES_TIPO = {"word": "Word", "ppt": "PowerPoint", "excel": "Excel", "imagen": "imágenes"}

TIEMPO_MAX = 300  # segundos que se espera a Office o LibreOffice por cada archivo

# Programa de Office que maneja cada tipo (nombre con el que Windows lo registra).
_PROGID = {"word": "Word.Application", "ppt": "PowerPoint.Application", "excel": "Excel.Application"}

# Las rutas viajan por variables de entorno para no tener problemas con comillas ni acentos.
_SCRIPTS = {
    "word": """
$ErrorActionPreference = 'Stop'
$app = New-Object -ComObject Word.Application
$app.Visible = $false
$app.DisplayAlerts = 0
try {
    $doc = $app.Documents.Open($env:TMPDF_ENTRADA, $false, $true)
    try { $doc.ExportAsFixedFormat($env:TMPDF_SALIDA, 17) } finally { $doc.Close($false) }
} finally { $app.Quit() }
""",
    "ppt": """
$ErrorActionPreference = 'Stop'
$app = New-Object -ComObject PowerPoint.Application
try {
    $pres = $app.Presentations.Open($env:TMPDF_ENTRADA, -1, 0, 0)
    try { $pres.SaveAs($env:TMPDF_SALIDA, 32) } finally { $pres.Close() }
} finally { $app.Quit() }
""",
    "excel": """
$ErrorActionPreference = 'Stop'
$app = New-Object -ComObject Excel.Application
$app.Visible = $false
$app.DisplayAlerts = $false
try {
    $libro = $app.Workbooks.Open($env:TMPDF_ENTRADA, 0, $true)
    try { $libro.ExportAsFixedFormat(0, $env:TMPDF_SALIDA) } finally { $libro.Close($false) }
} finally { $app.Quit() }
""",
}


# ------------------------------------------------------------ tipos y motores

def tipo_de(ruta: str):
    """«word», «ppt», «excel», «imagen» o None si TmPDF no sabe convertir ese archivo."""
    extension = os.path.splitext(ruta)[1].lower()
    for tipo, extensiones in TIPOS.items():
        if extension in extensiones:
            return tipo
    return None


def _office_instalado(tipo: str) -> bool:
    try:
        import winreg  # solo existe en Windows
    except ImportError:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, _PROGID[tipo] + r"\CLSID"):
            return True
    except OSError:
        return False


def _buscar_libreoffice():
    ruta = shutil.which("soffice")
    if ruta:
        return ruta
    for carpeta in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        if carpeta:
            candidata = os.path.join(carpeta, "LibreOffice", "program", "soffice.exe")
            if os.path.isfile(candidata):
                return candidata
    return None


def motores_disponibles() -> dict:
    """Para word, ppt y excel: «office», «libreoffice» o None si no hay con qué convertir."""
    hay_libre = _buscar_libreoffice() is not None
    motores = {}
    for tipo in _PROGID:
        if _office_instalado(tipo):
            motores[tipo] = "office"
        else:
            motores[tipo] = "libreoffice" if hay_libre else None
    return motores


def tipos_sin_motor(tipos, motores=None):
    """Nombres (Word, Excel…) de los tipos que no se podrían convertir en este PC."""
    motores = motores if motores is not None else motores_disponibles()
    return [NOMBRES_TIPO[t] for t in ("word", "ppt", "excel") if t in tipos and motores.get(t) is None]


def _mensaje_sin_motor(nombres) -> str:
    return (
        f"Para convertir {', '.join(nombres)} a PDF hace falta tener instalado Microsoft Office "
        "o LibreOffice (es gratis: libreoffice.org). TmPDF usa el que tengas. "
        "Después de instalarlo, vuelve a abrir TmPDF."
    )


# ------------------------------------------------------- Office y LibreOffice

def _sin_ventana() -> dict:
    """Opciones para que no aparezca una ventana negra de consola (solo Windows)."""
    if sys.platform == "win32":
        return {"creationflags": subprocess.CREATE_NO_WINDOW}
    return {}


def _con_office(tipo: str, entrada: str, salida: str) -> None:
    nombre = os.path.basename(entrada)
    entorno = dict(os.environ, TMPDF_ENTRADA=entrada, TMPDF_SALIDA=salida)
    try:
        resultado = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-Command", _SCRIPTS[tipo]],
            env=entorno, capture_output=True, text=True, errors="replace",
            timeout=TIEMPO_MAX, **_sin_ventana(),
        )
    except subprocess.TimeoutExpired as error:
        raise ErrorPDF(f"Office tardó demasiado en convertir «{nombre}».") from error
    except OSError as error:
        raise ErrorPDF("No se pudo usar Microsoft Office para convertir el archivo.") from error
    if resultado.returncode != 0 or not os.path.isfile(salida):
        raise ErrorPDF(
            f"Office no pudo convertir «{nombre}». Puede estar dañado, protegido con contraseña "
            "o abierto en otro programa."
        )


def _con_libreoffice(entrada: str, salida: str) -> None:
    nombre = os.path.basename(entrada)
    soffice = _buscar_libreoffice()
    if soffice is None:
        raise ErrorPDF("No se encontró LibreOffice.")
    with tempfile.TemporaryDirectory(prefix="tmpdf_lo_") as temporal:
        carpeta_salida = os.path.join(temporal, "salida")
        os.makedirs(carpeta_salida)
        # Perfil propio: así funciona aunque LibreOffice ya esté abierto.
        perfil = Path(temporal, "perfil").as_uri()
        try:
            subprocess.run(
                [soffice, f"-env:UserInstallation={perfil}", "--headless", "--convert-to", "pdf",
                 "--outdir", carpeta_salida, entrada],
                capture_output=True, timeout=TIEMPO_MAX, **_sin_ventana(),
            )
        except subprocess.TimeoutExpired as error:
            raise ErrorPDF(f"LibreOffice tardó demasiado en convertir «{nombre}».") from error
        except OSError as error:
            raise ErrorPDF("No se pudo usar LibreOffice para convertir el archivo.") from error
        generado = os.path.join(carpeta_salida, os.path.splitext(nombre)[0] + ".pdf")
        if not os.path.isfile(generado):
            raise ErrorPDF(f"LibreOffice no pudo convertir «{nombre}». Puede estar dañado.")
        shutil.move(generado, salida)


def _office_a_pdf(ruta: str, tipo: str, salida: str) -> None:
    """Convierte un Word, PowerPoint o Excel al PDF `salida` con el programa que haya."""
    ultimo_error = None
    if _office_instalado(tipo):
        try:
            _con_office(tipo, ruta, salida)
            return
        except ErrorPDF as error:
            ultimo_error = error  # se intenta con LibreOffice si está
    if _buscar_libreoffice() is not None:
        _con_libreoffice(ruta, salida)
        return
    if ultimo_error is not None:
        raise ultimo_error
    raise ErrorPDF(_mensaje_sin_motor([NOMBRES_TIPO[tipo]]))


# ------------------------------------------------------------------ imágenes

def _imagen_a_bytes(ruta: str):
    """Imagen lista para el PDF: (bytes, ancho, alto). Respeta la rotación de las fotos del celular."""
    nombre = os.path.basename(ruta)
    try:
        with Image.open(ruta) as original:
            formato = original.format
            imagen = ImageOps.exif_transpose(original)  # fotos del celular sin quedar de lado
            if imagen.mode in ("RGBA", "LA") or (imagen.mode == "P" and "transparency" in imagen.info):
                rgba = imagen.convert("RGBA")  # lo transparente se pone sobre blanco
                fondo = Image.new("RGB", rgba.size, "white")
                fondo.paste(rgba, mask=rgba.split()[-1])
                imagen = fondo
            else:
                imagen = imagen.convert("RGB")
            salida = BytesIO()
            if formato == "JPEG":
                imagen.save(salida, "JPEG", quality=92)
            else:
                imagen.save(salida, "PNG")
            return salida.getvalue(), imagen.width, imagen.height
    except Exception as error:
        raise ErrorPDF(f"No se pudo leer la imagen «{nombre}». Puede estar dañada.") from error


def _agregar_imagen(doc, ruta: str, tamano: str) -> None:
    """Agrega una página con la imagen. tamano: «imagen» (página del tamaño de la imagen) o «a4»."""
    datos, ancho, alto = _imagen_a_bytes(ruta)
    if tamano == "a4":
        ancho_pagina, alto_pagina = (842, 595) if ancho > alto else (595, 842)  # horizontal o vertical
        margen = 24
        k = min((ancho_pagina - 2 * margen) / ancho, (alto_pagina - 2 * margen) / alto)
        w, h = ancho * k, alto * k
        x, y = (ancho_pagina - w) / 2, (alto_pagina - h) / 2
        caja = fitz.Rect(x, y, x + w, y + h)
    else:
        k = min(0.75, 1190 / max(ancho, alto))  # 96 ppp a puntos; las fotos enormes se reducen
        ancho_pagina, alto_pagina = ancho * k, alto * k
        caja = fitz.Rect(0, 0, ancho_pagina, alto_pagina)
    pagina = doc.new_page(width=ancho_pagina, height=alto_pagina)
    pagina.insert_image(caja, stream=datos)


# ------------------------------------------------------------------ convertir

def _agregar_archivo(doc, ruta: str, tipo: str, tamano: str, temporal: str, numero: int) -> None:
    """Suma al PDF `doc` las páginas de un archivo."""
    if tipo == "imagen":
        _agregar_imagen(doc, ruta, tamano)
        return
    pdf_temporal = os.path.join(temporal, f"{numero}.pdf")
    _office_a_pdf(ruta, tipo, pdf_temporal)
    try:
        parte = fitz.open(pdf_temporal)
        try:
            doc.insert_pdf(parte)
        finally:
            parte.close()
    except Exception as error:
        raise ErrorPDF(f"No se pudo leer el PDF que salió de «{os.path.basename(ruta)}».") from error


def _bytes_del_doc(doc) -> bytes:
    if doc.page_count == 0:
        raise ErrorPDF("El archivo no tiene páginas para convertir.")
    try:
        return doc.tobytes(garbage=3, deflate=True)
    except Exception as error:
        raise ErrorPDF("No se pudo generar el PDF.") from error


def carpeta_nueva(padre: str) -> str:
    """Ruta de una carpeta que todavía no existe: «PDF_convertidos», «PDF_convertidos (2)»…"""
    candidata = os.path.join(padre, "PDF_convertidos")
    numero = 2
    while os.path.exists(candidata):
        candidata = os.path.join(padre, f"PDF_convertidos ({numero})")
        numero += 1
    return candidata


def convertir(rutas, destino: str, unir: bool = False, tamano: str = "imagen", progreso=None):
    """Convierte los archivos de `rutas` a PDF. Devuelve (archivos_creados, fallos).

    Si `unir` es True, o si hay un solo archivo, `destino` es el PDF que se crea.
    Si no, `destino` es una carpeta NUEVA y cada archivo queda como su propio PDF.
    `fallos` es una lista de (nombre, mensaje) de los que no se pudieron convertir;
    solo ocurre al convertir por separado (al unir, si uno falla se cancela todo).
    progreso: función opcional (texto, fraccion) para avisar el avance; fraccion va de 0 a 1.
    """
    rutas = list(rutas)
    if not rutas:
        raise ErrorPDF("Agrega al menos un archivo para convertir.")
    tipos = []
    for ruta in rutas:
        tipo = tipo_de(ruta)
        if tipo is None:
            raise ErrorPDF(f"«{os.path.basename(ruta)}» no es un tipo de archivo que se pueda convertir.")
        tipos.append(tipo)
    faltan = tipos_sin_motor(set(tipos))
    if faltan:
        raise ErrorPDF(_mensaje_sin_motor(faltan))

    def avisar(texto, fraccion):
        if progreso:
            progreso(texto, fraccion)

    total = len(rutas)
    un_archivo = unir or total == 1

    with tempfile.TemporaryDirectory(prefix="tmpdf_conv_") as temporal:
        if un_archivo:
            doc = fitz.open()
            try:
                for numero, (ruta, tipo) in enumerate(zip(rutas, tipos), start=1):
                    avisar(f"Convirtiendo {numero} de {total}: {os.path.basename(ruta)}", (numero - 1) / (total + 1))
                    _agregar_archivo(doc, ruta, tipo, tamano, temporal, numero)
                avisar("Guardando el PDF…", total / (total + 1))
                datos = _bytes_del_doc(doc)
            finally:
                doc.close()
            escribir_seguro(datos, destino)
            avisar("Listo", 1.0)
            return [destino], []

        try:
            os.makedirs(destino, exist_ok=False)
        except OSError as error:
            raise ErrorPDF(
                "No se pudo crear la carpeta para los PDF nuevos. Revisa que tengas permiso en ese lugar."
            ) from error

        creados, fallos, usados = [], [], set()
        for numero, (ruta, tipo) in enumerate(zip(rutas, tipos), start=1):
            nombre = os.path.basename(ruta)
            avisar(f"Convirtiendo {numero} de {total}: {nombre}", (numero - 1) / total)
            doc = fitz.open()
            try:
                _agregar_archivo(doc, ruta, tipo, tamano, temporal, numero)
                datos = _bytes_del_doc(doc)
                ruta_nueva = os.path.join(destino, _nombre_unico(os.path.splitext(nombre)[0], usados))
                escribir_seguro(datos, ruta_nueva)
                creados.append(ruta_nueva)
            except ErrorPDF as error:
                fallos.append((nombre, str(error)))
            except Exception:
                fallos.append((nombre, "Ocurrió un error inesperado al convertirlo."))
            finally:
                doc.close()

        if not creados:
            try:
                os.rmdir(destino)  # no dejar una carpeta vacía
            except OSError:
                pass
            raise ErrorPDF(fallos[0][1] if len(fallos) == 1 else "No se pudo convertir ninguno de los archivos.")
        avisar("Listo", 1.0)
        return creados, fallos


def _nombre_unico(base: str, usados: set) -> str:
    """«informe.pdf»; si ya existe otro igual, «informe (2).pdf», y así."""
    nombre, numero = f"{base}.pdf", 2
    while nombre.lower() in usados:
        nombre = f"{base} ({numero}).pdf"
        numero += 1
    usados.add(nombre.lower())
    return nombre
