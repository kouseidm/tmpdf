"""Escribir texto sobre una página (PyMuPDF).

No importa nada de ui/. Las coordenadas son las de la página tal como se ve
(con la rotación ya aplicada), en puntos (1 pt = 1/72 pulgada).
Se usan las fuentes estándar de PDF (Helvetica, Times y Courier): no hace falta
instalar nada y se ven igual en cualquier lector.
"""
from dataclasses import dataclass

try:
    import pymupdf as fitz  # nombre nuevo (PyMuPDF >= 1.24.3)
except ImportError:  # pragma: no cover
    import fitz  # nombre clásico

FAMILIAS = ("Helvetica", "Times", "Courier")

# Nombres internos de PyMuPDF: [normal, negrita, cursiva, negrita + cursiva]
_FUENTES = {
    "Helvetica": ("helv", "hebo", "heit", "hebi"),
    "Times": ("tiro", "tibo", "tiit", "tibi"),
    "Courier": ("cour", "cobo", "coit", "cobi"),
}

# Colores RGB de 0 a 1
COLORES_TEXTO = {
    "negro": (0.0, 0.0, 0.0),
    "rojo": (0.85, 0.1, 0.1),
    "azul": (0.1, 0.3, 0.85),
    "verde": (0.1, 0.55, 0.2),
}

# Comillas y rayas "elegantes" que no existen en estas fuentes: se cambian por las simples.
_SUSTITUTOS = {"“": '"', "”": '"', "‘": "'", "’": "'", "–": "-", "—": "-", "…": "...", "•": "*"}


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


def agregar_texto(pagina, texto: str, x: float, y: float, estilo: EstiloTexto) -> int:
    """Escribe `texto` con su esquina superior izquierda en (x, y).

    Devuelve cuántos caracteres no eran compatibles y se cambiaron por «?».
    El cambio queda en memoria; el archivo original no se toca hasta guardar.
    """
    texto, cambiados = _limpiar(texto)
    if not texto.strip():
        return 0

    nombre = nombre_fuente(estilo)
    try:
        ascendente = fitz.Font(nombre).ascender  # altura de la letra sobre la línea base
    except Exception:
        ascendente = 0.9

    # insert_text pide el punto de la línea base, no la esquina de arriba.
    base_visible = fitz.Point(x, y + ascendente * estilo.tamano)
    # En una página rotada hay que pasar del plano "visible" al plano real del PDF
    # y girar el texto para que se lea derecho.
    punto = base_visible * pagina.derotation_matrix
    pagina.insert_text(
        punto,
        texto,
        fontsize=estilo.tamano,
        fontname=nombre,
        color=estilo.color,
        rotate=pagina.rotation,
    )
    return cambiados
