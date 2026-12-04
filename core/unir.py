"""Unir varios PDF en uno solo (PyMuPDF).

No importa nada de ui/. Los índices de página empiezan en 0.
Los archivos originales nunca se modifican: el resultado se escribe en un
archivo nuevo con guardado seguro (temporal y luego reemplazo).
"""
import os
import re
from dataclasses import dataclass

try:
    import pymupdf as fitz  # nombre nuevo (PyMuPDF >= 1.24.3)
except ImportError:  # pragma: no cover
    import fitz  # nombre clásico

from PIL import Image

from core.archivos import escribir_seguro
from core.errores import ErrorPDF


@dataclass
class InfoPDF:
    """Lo mínimo que la pantalla necesita saber de cada PDF agregado."""

    ruta: str
    nombre: str
    paginas: int
    miniatura: Image.Image  # primera página, ya reducida


def _leer_bytes(ruta: str, nombre: str) -> bytes:
    try:
        with open(ruta, "rb") as archivo:
            return archivo.read()
    except OSError as error:
        raise ErrorPDF(f"No se pudo leer «{nombre}». Revisa que exista y que puedas abrirlo.") from error


def _abrir(ruta: str, nombre: str):
    """Abre el PDF desde memoria (así el archivo no queda bloqueado). Valida que sirva para unir."""
    datos = _leer_bytes(ruta, nombre)
    try:
        doc = fitz.open(stream=datos, filetype="pdf")
    except Exception as error:
        raise ErrorPDF(f"No se pudo abrir «{nombre}». Puede estar dañado.") from error
    if doc.needs_pass:
        doc.close()
        raise ErrorPDF(f"«{nombre}» está protegido con contraseña. Quítale la contraseña para poder unirlo.")
    if doc.page_count == 0:
        doc.close()
        raise ErrorPDF(f"«{nombre}» no tiene páginas.")
    return doc


def leer_info(ruta: str, ancho_max: int, alto_max: int) -> InfoPDF:
    """Datos del PDF y la miniatura de su primera página (cabe dentro de ancho_max x alto_max)."""
    ruta = os.path.abspath(ruta)
    nombre = os.path.basename(ruta)
    doc = _abierto_con_formato(ruta, nombre)
    try:
        pagina = doc[0]
        escala = min(ancho_max / pagina.rect.width, alto_max / pagina.rect.height)
        pix = pagina.get_pixmap(matrix=fitz.Matrix(escala, escala), alpha=False)
        miniatura = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        return InfoPDF(ruta, nombre, doc.page_count, miniatura)
    except Exception as error:
        raise ErrorPDF(f"No se pudo mostrar la primera página de «{nombre}».") from error
    finally:
        doc.close()


def _abierto_con_formato(ruta: str, nombre: str):
    # Un PDF válido siempre empieza con «%PDF-» (puede haber unos bytes antes).
    try:
        with open(ruta, "rb") as archivo:
            if b"%PDF-" not in archivo.read(1024):
                raise ErrorPDF(f"«{nombre}» no parece ser un PDF válido.")
    except OSError as error:
        raise ErrorPDF(f"No se pudo leer «{nombre}». Revisa que exista y que puedas abrirlo.") from error
    return _abrir(ruta, nombre)


def unir(rutas, destino: str, progreso=None) -> int:
    """Une los PDF de `rutas` (en ese orden) y guarda el resultado en `destino`.

    progreso: función opcional (texto, fraccion) para avisar el avance; fraccion va de 0 a 1.
    Devuelve el total de páginas del PDF nuevo.
    """
    rutas = list(rutas)
    if len(rutas) < 2:
        raise ErrorPDF("Agrega al menos 2 PDF para poder unirlos.")

    def avisar(texto, fraccion):
        if progreso:
            progreso(texto, fraccion)

    total = len(rutas)
    salida = fitz.open()
    try:
        for numero, ruta in enumerate(rutas, start=1):
            nombre = os.path.basename(ruta)
            avisar(f"Uniendo {numero} de {total}: {nombre}", (numero - 1) / (total + 1))
            origen = _abierto_con_formato(os.path.abspath(ruta), nombre)
            try:
                salida.insert_pdf(origen)  # copia todas las páginas con sus anotaciones
            except Exception as error:
                raise ErrorPDF(f"No se pudo agregar «{nombre}» al PDF nuevo.") from error
            finally:
                origen.close()

        avisar("Guardando el PDF nuevo…", total / (total + 1))
        try:
            paginas = salida.page_count
            datos = salida.tobytes(garbage=3, deflate=True)
        except Exception as error:
            raise ErrorPDF("No se pudo generar el PDF unido.") from error
    finally:
        salida.close()

    escribir_seguro(datos, destino)
    avisar("Listo", 1.0)
    return paginas


def clave_orden(nombre: str):
    """Orden «natural» para A-Z: «doc2.pdf» va antes que «doc10.pdf»."""
    return [int(t) if t.isdigit() else t.casefold() for t in re.split(r"(\d+)", nombre)]
