"""Dividir un PDF en varios (PyMuPDF).

No importa nada de ui/. Los índices de página empiezan en 0 (la persona escribe
desde 1; la conversión se hace en `leer_rangos`).

Un «grupo» es la lista de páginas que va dentro de un mismo PDF nuevo.
El PDF original nunca se modifica: cada archivo nuevo se escribe con guardado
seguro (temporal y luego reemplazo).
"""
import os
import re

try:
    import pymupdf as fitz  # nombre nuevo (PyMuPDF >= 1.24.3)
except ImportError:  # pragma: no cover
    import fitz  # nombre clásico

from PIL import Image

from core.archivos import escribir_seguro
from core.errores import ErrorPDF

# «5», «1-3» o «7-» (de la 7 hasta el final)
_RANGO = re.compile(r"(\d+)(?:\s*[-–]\s*(\d*))?")


# ------------------------------------------------------------ abrir y mirar

def abrir_en_memoria(ruta: str):
    """Abre el PDF desde memoria (así el archivo no queda bloqueado). Cierra el documento quien lo pida."""
    ruta = os.path.abspath(ruta)
    nombre = os.path.basename(ruta)
    try:
        with open(ruta, "rb") as archivo:
            datos = archivo.read()
    except OSError as error:
        raise ErrorPDF(f"No se pudo leer «{nombre}». Revisa que exista y que puedas abrirlo.") from error
    if b"%PDF-" not in datos[:1024]:
        raise ErrorPDF(f"«{nombre}» no parece ser un PDF válido.")
    try:
        doc = fitz.open(stream=datos, filetype="pdf")
    except Exception as error:
        raise ErrorPDF(f"No se pudo abrir «{nombre}». Puede estar dañado.") from error
    if doc.needs_pass:
        doc.close()
        raise ErrorPDF(f"«{nombre}» está protegido con contraseña. Quítale la contraseña para poder dividirlo.")
    if doc.page_count == 0:
        doc.close()
        raise ErrorPDF(f"«{nombre}» no tiene páginas.")
    return doc


def miniatura(doc, indice: int, ancho_max: int, alto_max: int) -> Image.Image:
    """Imagen reducida de una página (cabe dentro de ancho_max x alto_max).

    Si la página no se puede dibujar, devuelve un cuadro gris para que la pantalla no se caiga.
    """
    try:
        pagina = doc[indice]
        escala = min(ancho_max / pagina.rect.width, alto_max / pagina.rect.height)
        pix = pagina.get_pixmap(matrix=fitz.Matrix(escala, escala), alpha=False)
        return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    except Exception:
        return Image.new("RGB", (ancho_max, alto_max), "#E5E7EB")


# ----------------------------------------------------- qué páginas van juntas

def _paginas(cantidad: int) -> str:
    return "1 página" if cantidad == 1 else f"{cantidad} páginas"


def leer_rangos(texto: str, total: int):
    """Convierte «1-3, 5, 8-10» en grupos de índices: [[0, 1, 2], [4], [7, 8, 9]].

    También entiende «7-» (de la 7 hasta el final). Lanza ValueError con un
    mensaje claro si algo no se entiende o la página no existe.
    """
    grupos = []
    for trozo in re.split(r"[,;]", texto):
        trozo = trozo.strip()
        if not trozo:
            continue  # una coma de más no es un error
        parte = _RANGO.fullmatch(trozo)
        if parte is None:
            raise ValueError(f"«{trozo}» no se entiende. Usa números y guiones, por ejemplo: 1-3, 5, 8-10.")

        inicio = int(parte.group(1))
        if parte.group(2) is None:      # «5»
            fin = inicio
        elif parte.group(2) == "":      # «7-»
            fin = total
        else:                           # «1-3»
            fin = int(parte.group(2))

        if inicio < 1 or fin < 1:
            raise ValueError("Las páginas empiezan en 1.")
        for numero in (inicio, fin):
            if numero > total:
                raise ValueError(f"La página {numero} no existe: el PDF tiene {_paginas(total)}.")
        if inicio > fin:
            raise ValueError(f"«{trozo}»: el primer número debe ser menor que el segundo.")
        grupos.append(list(range(inicio - 1, fin)))
    return grupos


def grupos_cada(total: int, cantidad: int):
    """Un grupo cada `cantidad` páginas. Con 9 páginas y 4: [0-3], [4-7], [8]."""
    if cantidad < 1:
        raise ValueError("El número de páginas por archivo debe ser mayor que 0.")
    return [list(range(i, min(i + cantidad, total))) for i in range(0, total, cantidad)]


# ------------------------------------------------------------------ nombres

def _tramos(indices):
    """Agrupa los índices en tramos seguidos conservando el orden: [0,1,2,5] -> [[0,2],[5,5]]."""
    tramos = []
    for i in indices:
        if tramos and i == tramos[-1][1] + 1:
            tramos[-1][1] = i
        else:
            tramos.append([i, i])
    return tramos


def etiqueta(indices, total: int) -> str:
    """Parte del nombre del archivo: «p01-03», «p05» o «seleccion» si las páginas no son seguidas."""
    ancho = len(str(total))  # con ceros a la izquierda, el Explorador los ordena bien

    def numero(i):
        return str(i + 1).zfill(ancho)

    tramos = _tramos(indices)
    if len(tramos) != 1:
        return "seleccion"
    inicio, fin = tramos[0]
    return f"p{numero(inicio)}" if inicio == fin else f"p{numero(inicio)}-{numero(fin)}"


def nombres_salida(base: str, grupos, total: int):
    """Nombre de cada archivo nuevo. Si dos se llamarían igual, el segundo lleva _2, y así."""
    veces = {}
    nombres = []
    for grupo in grupos:
        clave = f"{base}_{etiqueta(grupo, total)}"
        veces[clave] = veces.get(clave, 0) + 1
        nombres.append(f"{clave}.pdf" if veces[clave] == 1 else f"{clave}_{veces[clave]}.pdf")
    return nombres


def carpeta_nueva(padre: str, base: str) -> str:
    """Ruta de una carpeta que todavía no existe: «base_dividido», «base_dividido (2)»…"""
    candidata = os.path.join(padre, f"{base}_dividido")
    numero = 2
    while os.path.exists(candidata):
        candidata = os.path.join(padre, f"{base}_dividido ({numero})")
        numero += 1
    return candidata


# ----------------------------------------------------------------- dividir

def _construir(origen, indices) -> bytes:
    """Un PDF nuevo (en bytes) solo con esas páginas, en ese orden."""
    salida = fitz.open()
    try:
        for inicio, fin in _tramos(indices):
            salida.insert_pdf(origen, from_page=inicio, to_page=fin)  # copia también las anotaciones
        return salida.tobytes(garbage=3, deflate=True)
    except Exception as error:
        raise ErrorPDF("No se pudo crear uno de los PDF nuevos.") from error
    finally:
        salida.close()


def dividir(ruta: str, grupos, destino: str, en_un_pdf: bool = False, progreso=None):
    """Crea los PDF nuevos a partir de `ruta`. Devuelve la lista de archivos creados.

    grupos:    lista de listas de índices (empiezan en 0).
    destino:   si en_un_pdf es False, la carpeta NUEVA donde se crean los archivos;
               si es True, el archivo único que se crea.
    progreso:  función opcional (texto, fraccion) para avisar el avance; fraccion va de 0 a 1.
    """
    grupos = [list(grupo) for grupo in grupos if grupo]
    if not grupos:
        raise ErrorPDF("No hay páginas para dividir.")
    if en_un_pdf and os.path.abspath(destino) == os.path.abspath(ruta):
        raise ErrorPDF("Elige un nombre distinto al del PDF original para no reemplazarlo.")

    def avisar(texto, fraccion):
        if progreso:
            progreso(texto, fraccion)

    origen = abrir_en_memoria(ruta)
    try:
        total = origen.page_count
        for grupo in grupos:
            if min(grupo) < 0 or max(grupo) >= total:
                raise ErrorPDF("Alguna de las páginas elegidas ya no existe en el PDF.")

        if en_un_pdf:
            avisar("Creando el PDF nuevo…", 0.1)
            datos = _construir(origen, [i for grupo in grupos for i in grupo])
            avisar("Guardando…", 0.8)
            escribir_seguro(datos, destino)
            avisar("Listo", 1.0)
            return [destino]

        try:
            os.makedirs(destino, exist_ok=False)
        except OSError as error:
            raise ErrorPDF(
                "No se pudo crear la carpeta para los archivos nuevos. Revisa que tengas permiso en ese lugar."
            ) from error

        base = os.path.splitext(os.path.basename(ruta))[0]
        nombres = nombres_salida(base, grupos, total)
        creados = []
        for numero, (grupo, nombre) in enumerate(zip(grupos, nombres), start=1):
            avisar(f"Creando {numero} de {len(grupos)}: {nombre}", (numero - 1) / len(grupos))
            ruta_nueva = os.path.join(destino, nombre)
            escribir_seguro(_construir(origen, grupo), ruta_nueva)
            creados.append(ruta_nueva)
        avisar("Listo", 1.0)
        return creados
    finally:
        origen.close()
