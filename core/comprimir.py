"""Comprimir un PDF (PyMuPDF).

No importa nada de ui/.

Cómo se comprime:
- Siempre se limpia y optimiza la estructura del archivo (objetos sin usar,
  streams comprimidos). Eso no cambia nada de lo que se ve.
- Según el nivel, además se reducen las imágenes (menos resolución y JPEG con
  menos calidad). Casi todo el peso de un PDF pesado está en sus imágenes.

El PDF original nunca se modifica: el resultado se escribe en un archivo nuevo
con guardado seguro (temporal y luego reemplazo). Si el resultado no queda más
pequeño que el original, no se crea ningún archivo.
"""
import os

try:
    import pymupdf as fitz  # nombre nuevo (PyMuPDF >= 1.24.3)
except ImportError:  # pragma: no cover
    import fitz  # nombre clásico

from core.archivos import escribir_seguro
from core.dividir import miniatura
from core.errores import ErrorPDF

# Cada nivel: título, explicación corta y cómo se tratan las imágenes.
# «imagenes» es None (no se tocan) o (ppp mínimos para reducir, ppp de destino, calidad JPEG).
NIVELES = {
    "suave": {
        "titulo": "Suave",
        "detalle": "Sin perder calidad. Reduce poco.",
        "imagenes": None,
    },
    "equilibrado": {
        "titulo": "Equilibrado (recomendado)",
        "detalle": "Buena calidad y bastante menos peso.",
        "imagenes": (200, 150, 75),
    },
    "maximo": {
        "titulo": "Máximo",
        "detalle": "El archivo más liviano. Las imágenes pierden calidad.",
        "imagenes": (130, 96, 50),
    },
}


# ------------------------------------------------------------------ textos

def texto_tamano(cantidad: int) -> str:
    """Tamaño en letras: «800 B», «350 KB» o «4.2 MB»."""
    if cantidad < 1024:
        return f"{cantidad} B"
    kb = cantidad / 1024
    if kb < 1024:
        return f"{kb:.0f} KB"
    return f"{kb / 1024:.1f} MB"


def porcentaje_menos(original: int, nuevo: int) -> int:
    """Cuánto se redujo, en porcentaje entero (0 si no mejoró)."""
    if original <= 0 or nuevo >= original:
        return 0
    return round((original - nuevo) * 100 / original)


# ------------------------------------------------------------ abrir y mirar

def _abrir(ruta: str):
    """Lee el PDF a memoria (así el archivo no queda bloqueado). Devuelve (bytes, documento)."""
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
        raise ErrorPDF(f"«{nombre}» está protegido con contraseña. Quítale la contraseña para poder comprimirlo.")
    if doc.page_count == 0:
        doc.close()
        raise ErrorPDF(f"«{nombre}» no tiene páginas.")
    return datos, doc


def informacion(ruta: str, ancho_max: int, alto_max: int) -> dict:
    """Datos para mostrar el PDF: páginas, tamaño en bytes y miniatura de la primera página."""
    datos, doc = _abrir(ruta)
    try:
        return {
            "paginas": doc.page_count,
            "tamano": len(datos),
            "miniatura": miniatura(doc, 0, ancho_max, alto_max),
        }
    finally:
        doc.close()


# --------------------------------------------------------------- comprimir

def _a_bytes(doc) -> bytes:
    """Guarda el documento en memoria con la limpieza y compresión de PyMuPDF."""
    opciones = dict(garbage=4, deflate=True, deflate_images=True, deflate_fonts=True)
    try:
        return doc.tobytes(use_objstms=True, **opciones)  # agrupa objetos: archivo más chico
    except TypeError:  # PyMuPDF viejo que no conoce use_objstms
        return doc.tobytes(**opciones)


def comprimir(ruta: str, destino: str, nivel: str, progreso=None) -> dict:
    """Comprime `ruta` y escribe el resultado en `destino`.

    nivel:     una clave de NIVELES.
    progreso:  función opcional (texto, fraccion) para avisar el avance; fraccion va de 0 a 1.

    Devuelve un diccionario:
        original, nuevo:  tamaños en bytes.
        guardado:         False si no quedó más pequeño (entonces no se creó el archivo).
        aviso:            texto con algo que el usuario debería saber (puede ir vacío).
    """
    if nivel not in NIVELES:
        raise ErrorPDF("El nivel de compresión elegido no existe.")
    if os.path.abspath(destino) == os.path.abspath(ruta):
        raise ErrorPDF("Elige un nombre distinto al del PDF original para no reemplazarlo.")

    def avisar(texto, fraccion):
        if progreso:
            progreso(texto, fraccion)

    avisar("Leyendo el PDF…", 0.05)
    datos, doc = _abrir(ruta)
    original = len(datos)
    aviso = ""
    try:
        imagenes = NIVELES[nivel]["imagenes"]
        if imagenes is not None:
            avisar("Reduciendo las imágenes…", 0.2)
            umbral, objetivo, calidad = imagenes
            try:
                doc.rewrite_images(dpi_threshold=umbral, dpi_target=objetivo, quality=calidad)
            except Exception:
                # Algunos PDF tienen imágenes raras; igual se optimiza el resto.
                aviso = "No se pudieron reducir las imágenes de este PDF; solo se optimizó su estructura."
        avisar("Optimizando el archivo…", 0.6)
        nuevo = _a_bytes(doc)
    except Exception as error:
        raise ErrorPDF("No se pudo comprimir el PDF. Puede tener partes dañadas.") from error
    finally:
        doc.close()

    if len(nuevo) >= original:
        avisar("Listo", 1.0)
        return {"original": original, "nuevo": original, "guardado": False, "aviso": aviso}

    avisar("Guardando…", 0.85)
    escribir_seguro(nuevo, destino)
    avisar("Listo", 1.0)
    return {"original": original, "nuevo": len(nuevo), "guardado": True, "aviso": aviso}
