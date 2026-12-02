"""Marcado de texto: resaltar, subrayar y tachar (PyMuPDF).

No importa nada de ui/. Las coordenadas son las de la página tal como se ve
(ya con la rotación aplicada), en puntos (1 pt = 1/72 pulgada). Son las mismas
que devuelven `page.rect` y `page.get_text("words")`, así que no hace falta
"des-rotar" nada: PyMuPDF lo resuelve al crear la anotación.
"""

try:
    import pymupdf as fitz  # nombre nuevo (PyMuPDF >= 1.24.3)
except ImportError:  # pragma: no cover
    import fitz  # nombre clásico

# Colores RGB de 0 a 1 (lo que pide PyMuPDF)
COLORES = {
    "amarillo": (1.0, 0.92, 0.0),
    "verde": (0.4, 0.85, 0.3),
    "azul": (0.4, 0.7, 1.0),
    "rosa": (1.0, 0.5, 0.75),
    "rojo": (0.9, 0.1, 0.1),
}

TIPOS = ("resaltar", "subrayar", "tachar")

# Color que se elige al activar cada herramienta (el usuario puede cambiarlo)
COLOR_POR_DEFECTO = {"resaltar": "amarillo", "subrayar": "rojo", "tachar": "rojo"}


def _palabras_en_rectangulo(pagina, rect):
    """Palabras cuyo centro cae dentro del rectángulo.

    Si ninguna cumple (por ejemplo, un arrastre muy corto sobre una sola
    palabra), se usan las que al menos tocan el rectángulo.
    """
    palabras = pagina.get_text("words")  # (x0, y0, x1, y1, texto, bloque, línea, nro)
    dentro = [
        p for p in palabras
        if rect.contains(fitz.Point((p[0] + p[2]) / 2, (p[1] + p[3]) / 2))
    ]
    if dentro:
        return dentro
    return [p for p in palabras if fitz.Rect(p[:4]).intersects(rect)]


def _unir_por_linea(palabras):
    """Junta las palabras de una misma línea en un solo rectángulo."""
    lineas = {}
    for p in palabras:
        clave = (p[5], p[6])  # (bloque, línea)
        r = fitz.Rect(p[:4])
        if clave in lineas:
            lineas[clave] |= r  # unión de rectángulos
        else:
            lineas[clave] = r
    return list(lineas.values())


def aplicar_marcado(pagina, tipo, rect, color="amarillo"):
    """Marca el texto que está dentro de `rect` (x0, y0, x1, y1 en puntos).

    Devuelve cuántas líneas se marcaron (0 si ahí no hay texto, por ejemplo
    en un PDF escaneado). El cambio queda en memoria; el archivo original no
    se toca hasta que el usuario guarde.
    """
    if tipo not in TIPOS:
        raise ValueError(f"Tipo de marcado no válido: {tipo}")

    r = fitz.Rect(rect)
    r.normalize()  # ordena las esquinas aunque se arrastre hacia atrás
    palabras = _palabras_en_rectangulo(pagina, r)
    if not palabras:
        return 0

    cuadros = [linea.quad for linea in _unir_por_linea(palabras)]
    if tipo == "resaltar":
        anotacion = pagina.add_highlight_annot(quads=cuadros)
    elif tipo == "subrayar":
        anotacion = pagina.add_underline_annot(quads=cuadros)
    else:
        anotacion = pagina.add_strikeout_annot(quads=cuadros)

    anotacion.set_colors(stroke=COLORES.get(color, COLORES["amarillo"]))
    anotacion.update()
    return len(cuadros)
