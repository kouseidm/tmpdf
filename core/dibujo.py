"""Dibujo sobre la página: lápiz, marcador, figuras, flecha y línea (PyMuPDF).

No importa nada de ui/. Los puntos que entran y salen son de la página tal como
se ve (con la rotación aplicada), en puntos (1 pt = 1/72 pulgada).

Todo se guarda como anotación, igual que el texto, para poder seleccionarlo,
moverlo y borrarlo después. En el campo "subject" de cada una se anota qué
herramienta la creó; así TmPDF reconoce sus dibujos y no toca los de otros programas.
"""
import math
from dataclasses import dataclass

try:
    import pymupdf as fitz  # nombre nuevo (PyMuPDF >= 1.24.3)
except ImportError:  # pragma: no cover
    import fitz  # nombre clásico

TIPOS = ("lapiz", "marcador", "rectangulo", "circulo", "triangulo", "flecha", "linea")

# Colores RGB de 0 a 1
COLORES_TRAZO = {
    "negro": (0.0, 0.0, 0.0),
    "rojo": (0.85, 0.1, 0.1),
    "azul": (0.1, 0.3, 0.85),
    "verde": (0.1, 0.55, 0.2),
    "amarillo": (1.0, 0.85, 0.0),
}

OPACIDAD_MARCADOR = 0.4
MARCA = "TmPDF"


@dataclass(frozen=True)
class EstiloTrazo:
    color: tuple = (0.85, 0.1, 0.1)
    grosor: float = 2.0  # puntos


def _etiqueta(tipo, puntos) -> str:
    # Las figuras guardan sus esquinas originales: el rectángulo de la anotación
    # puede crecer o cambiar al moverla, así que necesitamos los puntos exactos.
    if tipo not in ("rectangulo", "circulo", "triangulo"):
        return f"{MARCA}|{tipo}"
    esquinas = ";".join(f"{x:.3f},{y:.3f}" for x, y in puntos)
    return f"{MARCA}|{tipo}|{esquinas}"


def tipo_de(anotacion):
    """Qué dibujo de TmPDF es esta anotación (None si no es uno)."""
    partes = anotacion.info.get("subject", "").split("|")
    if len(partes) >= 2 and partes[0] == MARCA and partes[1] in TIPOS:
        return partes[1]
    return None


def _crear(pagina, tipo, trazo, estilo):
    """Crea la anotación. `trazo` son puntos del plano real del PDF (sin rotar)."""
    if tipo in ("lapiz", "marcador"):
        anotacion = pagina.add_ink_annot([trazo])
    elif tipo in ("rectangulo", "circulo", "triangulo"):
        rect = fitz.Rect(trazo[0], trazo[1])
        rect.normalize()
        trazo = [(rect.x0, rect.y0), (rect.x1, rect.y1)]
        if tipo == "rectangulo":
            anotacion = pagina.add_rect_annot(rect)
        elif tipo == "circulo":
            anotacion = pagina.add_circle_annot(rect)
        else:
            puntos = [
                fitz.Point((rect.x0 + rect.x1) / 2, rect.y0),
                fitz.Point(rect.x1, rect.y1),
                fitz.Point(rect.x0, rect.y1),
            ]
            anotacion = pagina.add_polygon_annot(puntos)
    else:
        anotacion = pagina.add_line_annot(trazo[0], trazo[1])
        if tipo == "flecha":
            anotacion.set_line_ends(fitz.PDF_ANNOT_LE_NONE, fitz.PDF_ANNOT_LE_CLOSED_ARROW)

    anotacion.set_info(subject=_etiqueta(tipo, trazo))
    anotacion.set_border(width=estilo.grosor)
    if tipo == "flecha":
        anotacion.set_colors(stroke=estilo.color, fill=estilo.color)  # punta rellena
    else:
        anotacion.set_colors(stroke=estilo.color)
    anotacion.update(opacity=OPACIDAD_MARCADOR if tipo == "marcador" else 1.0)
    return anotacion


def agregar_dibujo(pagina, tipo, puntos, estilo):
    """Dibuja en la página. `puntos`: recorrido (lápiz y marcador) o [inicio, fin] (figuras)."""
    if tipo not in TIPOS:
        raise ValueError(f"Tipo de dibujo no válido: {tipo}")
    if len(puntos) < 2:
        raise ValueError("El dibujo es demasiado corto.")
    real = [tuple(fitz.Point(p) * pagina.derotation_matrix) for p in puntos]
    return _crear(pagina, tipo, real, estilo)


def _puntos_reales(anotacion, tipo):
    """Los puntos con los que se creó el dibujo (plano real del PDF)."""
    if tipo in ("rectangulo", "circulo", "triangulo"):
        texto = anotacion.info["subject"].split("|")[2]
        return [tuple(float(n) for n in par.split(",")) for par in texto.split(";")]
    if tipo in ("lapiz", "marcador"):
        return [tuple(p) for p in anotacion.vertices[0]]
    return [tuple(p) for p in anotacion.vertices]


def contorno(pagina, anotacion, tipo):
    """Líneas que forman el dibujo, en la página como se ve (sirve para atinar con el clic)."""
    puntos = [fitz.Point(p) * pagina.rotation_matrix for p in _puntos_reales(anotacion, tipo)]
    if tipo == "rectangulo":
        a, b = puntos
        puntos = [a, fitz.Point(b.x, a.y), b, fitz.Point(a.x, b.y), a]
    elif tipo == "circulo":
        a, b = puntos
        cx, cy = (a.x + b.x) / 2, (a.y + b.y) / 2
        rx, ry = abs(b.x - a.x) / 2, abs(b.y - a.y) / 2
        puntos = [
            fitz.Point(cx + rx * math.cos(angulo), cy + ry * math.sin(angulo))
            for angulo in (i * 2 * math.pi / 32 for i in range(33))
        ]
    elif tipo == "triangulo":
        a, b = puntos
        puntos = [
            fitz.Point((a.x + b.x) / 2, a.y),
            fitz.Point(b.x, b.y),
            fitz.Point(a.x, b.y),
            fitz.Point((a.x + b.x) / 2, a.y),
        ]
    return tuple((p.x, p.y) for p in puntos)


def distancia(punto, recorrido) -> float:
    """Distancia del punto a la línea quebrada `recorrido`."""
    px, py = punto
    menor = math.inf
    for (ax, ay), (bx, by) in zip(recorrido, recorrido[1:]):
        dx, dy = bx - ax, by - ay
        largo = dx * dx + dy * dy
        t = 0.0 if largo == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / largo))
        menor = min(menor, math.hypot(px - ax - t * dx, py - ay - t * dy))
    return menor


def mover_dibujo(pagina, anotacion, dx, dy):
    """Crea una copia del dibujo desplazada `dx`, `dy` (página como se ve). No borra el original."""
    tipo = tipo_de(anotacion)
    visibles = [fitz.Point(p) * pagina.rotation_matrix for p in _puntos_reales(anotacion, tipo)]

    # Que no se salga de la página.
    limite = pagina.rect
    dx = max(limite.x0 - min(p.x for p in visibles), min(dx, limite.x1 - max(p.x for p in visibles)))
    dy = max(limite.y0 - min(p.y for p in visibles), min(dy, limite.y1 - max(p.y for p in visibles)))

    estilo = EstiloTrazo(
        color=tuple(anotacion.colors["stroke"]),
        grosor=anotacion.border["width"],
    )
    return agregar_dibujo(pagina, tipo, [(p.x + dx, p.y + dy) for p in visibles], estilo)
