"""Marcado de texto: resaltar, subrayar y tachar (PyMuPDF).

No importa nada de ui/. Las coordenadas son puntos (1 pt = 1/72 pulgada).

El marcado funciona como en un lector de PDF: el usuario arrastra desde una
letra hasta otra y se marca todo el texto que hay entre las dos, siguiendo
el orden de lectura (no un recuadro). Para eso cada página tiene una lista de
caracteres; la interfaz la pide con `caracteres_visibles` y después solo habla
de "posición N" (un cursor entre dos letras). Así ui/ no necesita saber nada
de PyMuPDF.
"""
from core import geometria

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


# ---------------------------------------------- caracteres de la página

def _caracteres_pdf(pagina):
    """Letras de la página en orden de lectura: (rect real del PDF, línea, letra).

    Es la única fuente de la lista: tanto la vista previa como el marcado la
    usan, así el número de cada letra es siempre el mismo.
    """
    datos = pagina.get_text("rawdict")
    for b, bloque in enumerate(datos.get("blocks", [])):
        if bloque.get("type") != 0:  # 0 = texto; lo demás son imágenes
            continue
        for n, linea in enumerate(bloque.get("lines", [])):
            for tramo in linea.get("spans", []):
                for caracter in tramo.get("chars", []):
                    r = fitz.Rect(caracter["bbox"])
                    if r.width <= 0 or r.height <= 0:
                        continue
                    yield r, (b, n), caracter["c"]


def caracteres_visibles(pagina):
    """Letras de la página en orden de lectura.

    Cada una es (x0, y0, x1, y1, línea, es_espacio): el rectángulo en puntos de
    la página tal como se ve (ya con la rotación), una clave que identifica su
    línea y si es un espacio. Devuelve [] si la página no tiene texto (un escaneo).
    """
    resultado = []
    for r, linea, letra in _caracteres_pdf(pagina):
        v = geometria.a_visible(pagina, r)
        resultado.append((v.x0, v.y0, v.x1, v.y1, linea, letra.isspace()))
    return resultado


def caracter_en(caracteres, x, y, margen=1.5):
    """Número de la letra que está justo debajo del punto (x, y), o None."""
    for i, c in enumerate(caracteres):
        if c[0] - margen <= x <= c[2] + margen and c[1] - margen <= y <= c[3] + margen:
            return i
    return None


def posicion_cursor(caracteres, x, y):
    """Posición del cursor de texto más cercana al punto (x, y), o None si no hay texto.

    La posición N es el hueco que queda antes de la letra N (0 = antes de la
    primera, total = después de la última). Se elige la letra más cercana y,
    según el punto caiga en su mitad izquierda o derecha, el hueco de un lado o
    del otro. La distancia vertical pesa más: un punto en el margen o entre
    líneas elige la letra de su misma línea.
    """
    mejor, mejor_distancia = None, None
    for i, c in enumerate(caracteres):
        dx = max(c[0] - x, 0, x - c[2])
        dy = max(c[1] - y, 0, y - c[3])
        distancia = dx * dx + 4 * dy * dy
        if mejor_distancia is None or distancia < mejor_distancia:
            mejor, mejor_distancia = i, distancia
    if mejor is None:
        return None
    c = caracteres[mejor]
    return mejor + 1 if x > (c[0] + c[2]) / 2 else mejor


def texto_de_rango(pagina, desde, hasta):
    letras = list(_caracteres_pdf(pagina))
    desde, hasta = sorted((desde, hasta))
    desde, hasta = max(desde, 0), min(hasta, len(letras) - 1)
    if desde > hasta:
        return ""
    lineas = []
    ultima = None
    for _rect, clave, letra in letras[desde:hasta + 1]:
        if clave != ultima:
            lineas.append([])
            ultima = clave
        lineas[-1].append(letra)
    return "\n".join("".join(linea).strip() for linea in lineas)


def lineas_de_seleccion(caracteres, desde, hasta):
    """Un rectángulo (x0, y0, x1, y1) por cada línea que toca la selección.

    `desde` y `hasta` son números de letra (ambos incluidos). Sirve para mostrar
    la vista previa mientras se arrastra. Los espacios de los extremos no cuentan.
    """
    desde, hasta = sorted((desde, hasta))
    lineas = {}
    for c in caracteres[max(desde, 0):hasta + 1]:
        if c[5]:  # espacio: no se marca solo, pero queda cubierto si va entre letras
            continue
        caja = lineas.get(c[4])
        if caja is None:
            lineas[c[4]] = tuple(c[:4])
        else:
            lineas[c[4]] = (min(caja[0], c[0]), min(caja[1], c[1]),
                            max(caja[2], c[2]), max(caja[3], c[3]))
    return list(lineas.values())


# ------------------------------------------------------------- marcado

def aplicar_marcado(pagina, tipo, desde, hasta, color="amarillo"):
    """Marca las letras número `desde` a `hasta` (ambas incluidas) de la página.

    Devuelve cuántas líneas se marcaron (0 si no hay nada que marcar).
    El cambio queda en memoria; el archivo original no se toca hasta que el
    usuario guarde.
    """
    if tipo not in TIPOS:
        raise ValueError(f"Tipo de marcado no válido: {tipo}")

    letras = list(_caracteres_pdf(pagina))  # mismo orden que `caracteres_visibles`
    desde, hasta = sorted((desde, hasta))
    desde, hasta = max(desde, 0), min(hasta, len(letras) - 1)
    if desde > hasta:
        return 0

    lineas = {}
    for r, clave, letra in letras[desde:hasta + 1]:
        if letra.isspace():
            continue
        if clave in lineas:
            lineas[clave] |= r  # unión de rectángulos
        else:
            lineas[clave] = fitz.Rect(r)
    if not lineas:
        return 0
    cuadros = [r.quad for r in lineas.values()]

    if tipo == "resaltar":
        anotacion = pagina.add_highlight_annot(quads=cuadros)
    elif tipo == "subrayar":
        anotacion = pagina.add_underline_annot(quads=cuadros)
    else:
        anotacion = pagina.add_strikeout_annot(quads=cuadros)

    anotacion.set_colors(stroke=COLORES.get(color, COLORES["amarillo"]))
    anotacion.update()
    return len(cuadros)
