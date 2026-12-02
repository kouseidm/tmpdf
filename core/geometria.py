"""Conversión entre la página "como se ve" y la página "real" del PDF (rotación).

Toda la interfaz trabaja con puntos de la página tal como se ve (ya rotada).
Las anotaciones de PyMuPDF se guardan en el plano real del PDF (sin rotar).
Estas dos funciones son el único lugar donde se pasa de uno a otro; si alguna
vez una página rotada se ve desplazada, el ajuste se hace aquí.
"""

try:
    import pymupdf as fitz  # nombre nuevo (PyMuPDF >= 1.24.3)
except ImportError:  # pragma: no cover
    import fitz  # nombre clásico


def a_pdf(pagina, rect):
    """Rectángulo de la página como se ve -> rectángulo del plano real del PDF."""
    r = fitz.Rect(rect) * pagina.derotation_matrix
    r.normalize()
    return r


def a_visible(pagina, rect):
    """Rectángulo del plano real del PDF -> rectángulo de la página como se ve."""
    r = fitz.Rect(rect) * pagina.rotation_matrix
    r.normalize()
    return r
