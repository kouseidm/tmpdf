"""Escribir texto sobre una página como anotación de texto libre (PyMuPDF).

No importa nada de ui/. Las coordenadas son las de la página tal como se ve
(con la rotación ya aplicada), en puntos (1 pt = 1/72 pulgada).
Se usan las fuentes estándar de PDF (Helvetica, Times y Courier): no hace falta
instalar nada y se ven igual en cualquier lector.

El texto se guarda como anotación (FreeText) y no como parte del contenido de la
página. Así se puede seleccionar, mover, editar y borrar después.
"""
import re
from dataclasses import dataclass

try:
    import pymupdf as fitz  # nombre nuevo (PyMuPDF >= 1.24.3)
except ImportError:  # pragma: no cover
    import fitz  # nombre clásico

from core import geometria

FAMILIAS = ("Helvetica", "Times", "Courier")

# Nombres internos de PyMuPDF: [normal, negrita, cursiva, negrita + cursiva]
_FUENTES = {
    "Helvetica": ("helv", "hebo", "heit", "hebi"),
    "Times": ("tiro", "tibo", "tiit", "tibi"),
    "Courier": ("cour", "cobo", "coit", "cobi"),
}

# Al revés: nombre de fuente -> (familia, negrita, cursiva). Sirve para leer un texto ya escrito.
_INVERSO = {}
for _familia, _variantes in _FUENTES.items():
    for _i, _nombre in enumerate(_variantes):
        _INVERSO[_nombre.lower()] = (_familia, bool(_i & 1), bool(_i & 2))
_INVERSO.update({"heob": ("Helvetica", False, True), "coob": ("Courier", False, True)})

# Colores RGB de 0 a 1
COLORES_TEXTO = {
    "negro": (0.0, 0.0, 0.0),
    "rojo": (0.85, 0.1, 0.1),
    "azul": (0.1, 0.3, 0.85),
    "verde": (0.1, 0.55, 0.2),
}

# Comillas y rayas "elegantes" que no existen en estas fuentes: se cambian por las simples.
_SUSTITUTOS = {"“": '"', "”": '"', "‘": "'", "’": "'", "–": "-", "—": "-", "…": "...", "•": "*"}

# Tamaño de la caja que rodea al texto
MARGEN_CAJA = 3.0      # espacio libre alrededor, en puntos
HOLGURA_ANCHO = 1.08   # un poco de sobra para que ninguna línea se parta sola
INTERLINEADO = 1.25    # alto de cada línea = tamaño de letra * esto

# Piezas de la cadena "DA" de una anotación, por ejemplo "0 0 0 rg /Helv 14 Tf"
_RE_FUENTE = re.compile(r"/(\S+)\s+([\d.]+)\s+Tf")
_RE_RGB = re.compile(r"([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+rg")
_RE_GRIS = re.compile(r"([\d.]+)\s+g\b")


@dataclass(frozen=True)
class EstiloTexto:
    familia: str = "Helvetica"
    negrita: bool = False
    cursiva: bool = False
    tamano: float = 14.0
    color: tuple = (0.0, 0.0, 0.0)


def nombre_fuente(estilo: EstiloTexto) -> str:
    variantes = _FUENTES.get(estilo.familia, _FUENTES["Helvetica"])
    return variantes[(1 if estilo.negrita else 0) + (2 if estilo.cursiva else 0)]


def estilo_desde_da(da: str) -> EstiloTexto:
    """Reconstruye el estilo a partir de la cadena DA de una anotación de texto."""
    da = da or ""
    familia, negrita, cursiva, tamano = "Helvetica", False, False, 14.0

    pieza = _RE_FUENTE.search(da)
    if pieza:
        familia, negrita, cursiva = _INVERSO.get(pieza.group(1).lower(), (familia, negrita, cursiva))
        try:
            tamano = float(pieza.group(2))
        except ValueError:
            pass
    if tamano <= 0:  # 0 significa "automático" en algunos PDF
        tamano = 12.0

    color = (0.0, 0.0, 0.0)
    pieza = _RE_RGB.search(da)
    if pieza:
        color = tuple(float(g) for g in pieza.groups())
    else:
        pieza = _RE_GRIS.search(da)
        if pieza:
            gris = float(pieza.group(1))
            color = (gris, gris, gris)

    return EstiloTexto(familia=familia, negrita=negrita, cursiva=cursiva, tamano=tamano, color=color)


def _limpiar(texto: str):
    """Deja solo caracteres que la fuente puede dibujar. Devuelve (texto, cuántos se cambiaron por «?»)."""
    salida, cambiados = [], 0
    for c in texto.replace("\r", ""):
        if c in _SUSTITUTOS:
            salida.append(_SUSTITUTOS[c])
        elif c == "\t":
            salida.append("    ")
        elif c == "\n" or (32 <= ord(c) <= 126) or (160 <= ord(c) <= 255):
            salida.append(c)
        else:
            salida.append("?")
            cambiados += 1
    return "".join(salida), cambiados


def _medir(texto: str, estilo: EstiloTexto):
    """(ancho, alto) en puntos de la caja que necesita este texto (ya limpio)."""
    lineas = texto.split("\n")
    nombre = nombre_fuente(estilo)
    try:
        ancho = max(fitz.get_text_length(l, fontname=nombre, fontsize=estilo.tamano) for l in lineas)
    except Exception:
        ancho = max(len(l) for l in lineas) * estilo.tamano * 0.6  # cálculo aproximado
    ancho = ancho * HOLGURA_ANCHO + 2 * MARGEN_CAJA
    alto = len(lineas) * estilo.tamano * INTERLINEADO + 2 * MARGEN_CAJA
    return ancho, alto


def medir_caja(texto: str, estilo: EstiloTexto):
    """(ancho, alto) en puntos que ocupará el texto al escribirlo."""
    limpio, _ = _limpiar(texto)
    return _medir(limpio or " ", estilo)


def _crear_freetext(pagina, rect, texto, estilo):
    argumentos = dict(
        fontsize=estilo.tamano,
        text_color=estilo.color,
        align=fitz.TEXT_ALIGN_LEFT,
        rotate=pagina.rotation,  # en una página rotada el texto debe leerse derecho
    )
    try:
        anotacion = pagina.add_freetext_annot(rect, texto, fontname=nombre_fuente(estilo), **argumentos)
    except Exception:
        # Si PyMuPDF no acepta esa variante de fuente, se usa Helvetica normal.
        anotacion = pagina.add_freetext_annot(rect, texto, fontname="helv", **argumentos)
    if anotacion is None:
        raise RuntimeError("PyMuPDF no pudo crear la anotación de texto.")
    return anotacion


def crear_anotacion_texto(pagina, texto: str, x: float, y: float, estilo: EstiloTexto):
    """Crea el texto con su esquina superior izquierda en (x, y).

    Devuelve (anotación, cuántos caracteres se cambiaron por «?»).
    Si el texto queda vacío devuelve (None, 0) y no escribe nada.
    """
    limpio, cambiados = _limpiar(texto)
    if not limpio.strip():
        return None, 0

    ancho, alto = _medir(limpio, estilo)
    visible = fitz.Rect(x, y, x + ancho, y + alto)
    anotacion = _crear_freetext(pagina, geometria.a_pdf(pagina, visible), limpio, estilo)
    return anotacion, cambiados


def agregar_texto(pagina, texto: str, x: float, y: float, estilo: EstiloTexto) -> int:
    """Escribe `texto` con su esquina superior izquierda en (x, y).

    Devuelve cuántos caracteres no eran compatibles y se cambiaron por «?».
    El cambio queda en memoria; el archivo original no se toca hasta guardar.
    """
    _anotacion, cambiados = crear_anotacion_texto(pagina, texto, x, y, estilo)
    return cambiados
