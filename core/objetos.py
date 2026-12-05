"""Objetos de una página: seleccionar, mover, editar y borrar (PyMuPDF).

Un "objeto" es una anotación creada por TmPDF: texto escrito, resaltado,
subrayado, tachado o un dibujo. No importa nada de ui/. Los rectángulos que entrega son
de la página tal como se ve (con la rotación aplicada), en puntos.

- Texto: se puede mover, editar y borrar.
- Dibujos (lápiz, marcador y figuras): se pueden mover y borrar.
- Imágenes y recuadros blancos: se pueden mover, cambiar de tamaño y borrar.
- Imágenes: además se pueden rotar.
- Resaltado, subrayado y tachado: van pegados al texto del PDF, así que solo
  se pueden seleccionar y borrar (moverlos no tendría sentido).
"""
from dataclasses import dataclass

try:
    import pymupdf as fitz  # nombre nuevo (PyMuPDF >= 1.24.3)
except ImportError:  # pragma: no cover
    import fitz  # nombre clásico

from core import dibujo, geometria, imagenes
from core import texto as modulo_texto

# Tipo de anotación de PyMuPDF -> nombre que usa TmPDF
TIPOS = {
    "FreeText": "texto",
    "Highlight": "resaltar",
    "Underline": "subrayar",
    "StrikeOut": "tachar",
}

TOLERANCIA = 2.0  # puntos de margen extra al hacer clic (para atinar a líneas finas)


@dataclass(frozen=True)
class ObjetoPDF:
    """Describe un objeto. `xref` es su número dentro del PDF (sirve para encontrarlo)."""

    xref: int
    tipo: str     # "texto", "resaltar", "subrayar", "tachar" o uno de dibujo.TIPOS
    rect: tuple   # (x0, y0, x1, y1) en puntos, página como se ve
    contorno: tuple = ()  # solo dibujos: sus líneas, para atinar con el clic
    grosor: float = 0.0   # solo dibujos

    @property
    def movible(self) -> bool:
        return self.tipo in ("texto", "imagen", "blanco") or self.tipo in dibujo.TIPOS

    @property
    def redimensionable(self) -> bool:
        return self.tipo in ("imagen", "blanco")

    @property
    def editable(self) -> bool:
        return self.tipo == "texto"


# ------------------------------------------------------------------ ayudas

def _a_objeto(pagina, anotacion):
    """Convierte una anotación en ObjetoPDF (None si no es de un tipo que manejamos)."""
    tipo = imagenes.tipo_de(anotacion) or TIPOS.get(anotacion.type[1])
    trazo = dibujo.tipo_de(anotacion) if tipo is None else None
    if tipo is None and trazo is None:
        return None
    r = geometria.a_visible(pagina, anotacion.rect)
    rect = (r.x0, r.y0, r.x1, r.y1)
    if trazo is None:
        return ObjetoPDF(anotacion.xref, tipo, rect)
    return ObjetoPDF(
        anotacion.xref, trazo, rect,
        dibujo.contorno(pagina, anotacion, trazo), anotacion.border["width"],
    )


def _buscar(pagina, xref):
    """La anotación con ese número; ValueError si ya no existe."""
    for anotacion in pagina.annots():
        if anotacion.xref == xref:
            return anotacion
    raise ValueError("El objeto ya no existe en la página.")


def _buscar_texto(pagina, xref):
    anotacion = _buscar(pagina, xref)
    if TIPOS.get(anotacion.type[1]) != "texto":
        raise ValueError("Esta acción solo funciona con objetos de texto.")
    return anotacion


def _leer(pagina, anotacion):
    """(texto, estilo) de una anotación de texto."""
    contenido = anotacion.info.get("content", "")
    try:
        da = pagina.parent.xref_get_key(anotacion.xref, "DA")[1]
    except Exception:
        da = ""
    return contenido, modulo_texto.estilo_desde_da(da)


# ---------------------------------------------------------------- operaciones

def objeto_en(pagina, x, y):
    """El objeto que está en el punto (x, y), o None.

    Si hay varios, gana el texto, luego los dibujos y al final el marcado; entre iguales, el más reciente.
    """
    mejor, mejor_clave = None, None
    for orden, anotacion in enumerate(pagina.annots()):
        objeto = _a_objeto(pagina, anotacion)
        if objeto is None:
            continue
        x0, y0, x1, y1 = objeto.rect
        if x0 - TOLERANCIA <= x <= x1 + TOLERANCIA and y0 - TOLERANCIA <= y <= y1 + TOLERANCIA:
            if objeto.contorno:  # en un dibujo hay que tocar la línea, no solo su recuadro
                if dibujo.distancia((x, y), objeto.contorno) > objeto.grosor / 2 + TOLERANCIA * 2:
                    continue
            if objeto.tipo == "texto":
                prioridad = 2
            else:  # dibujos, imágenes y recuadros van por encima del marcado
                prioridad = 1 if objeto.contorno or objeto.tipo in ("imagen", "blanco") else 0
            clave = (prioridad, orden)
            if mejor_clave is None or clave > mejor_clave:
                mejor, mejor_clave = objeto, clave
    return mejor


def dibujos_de_pagina(pagina):
    """Todos los dibujos de TmPDF de la página, ya convertidos a ObjetoPDF (página como se ve)."""
    lista = []
    for anotacion in pagina.annots():
        if dibujo.tipo_de(anotacion) is None:
            continue
        objeto = _a_objeto(pagina, anotacion)
        if objeto is not None:
            lista.append(objeto)
    return lista


def dibujos_tocados(lista, x, y, radio=0.0):
    """De una lista de `dibujos_de_pagina`, los que toca un círculo centrado en (x, y).

    Solo hace cuentas con números: no lee el PDF, así que sirve para llamarla muchas veces.
    """
    encontrados = []
    for objeto in lista:
        x0, y0, x1, y1 = objeto.rect
        if x < x0 - radio or x > x1 + radio or y < y0 - radio or y > y1 + radio:
            continue
        margen = radio + objeto.grosor / 2 + TOLERANCIA
        if dibujo.distancia((x, y), objeto.contorno) <= margen:
            encontrados.append(objeto)
    return encontrados


def dibujos_en(pagina, x, y, radio=0.0):
    """Dibujos de TmPDF que toca un círculo centrado en (x, y), en puntos visibles."""
    return dibujos_tocados(dibujos_de_pagina(pagina), x, y, radio)


def leer_texto(pagina, xref):
    """(texto, estilo) del objeto de texto."""
    return _leer(pagina, _buscar_texto(pagina, xref))


def reemplazar_texto(pagina, xref, texto=None, estilo=None, dx=0.0, dy=0.0):
    """Cambia el texto, su estilo y/o su posición. Lo que sea None se deja igual.

    `dx`, `dy` son cuánto se mueve, en puntos de la página como se ve.
    Se crea el texto nuevo primero y solo después se borra el viejo, así que si
    algo falla no se pierde nada. Devuelve (objeto nuevo, caracteres cambiados por «?»).
    """
    anotacion = _buscar_texto(pagina, xref)
    texto_actual, estilo_actual = _leer(pagina, anotacion)
    texto = texto_actual if texto is None else texto
    estilo = estilo_actual if estilo is None else estilo

    visible = geometria.a_visible(pagina, anotacion.rect)
    ancho, alto = modulo_texto.medir_caja(texto, estilo)

    # La esquina superior izquierda nueva, sin salirse de la página.
    limite = pagina.rect
    x = max(limite.x0, min(visible.x0 + dx, limite.x1 - ancho))
    y = max(limite.y0, min(visible.y0 + dy, limite.y1 - alto))

    nueva, cambiados = modulo_texto.crear_anotacion_texto(pagina, texto, x, y, estilo)
    if nueva is None:
        raise ValueError("El texto no puede quedar vacío. Para quitarlo, bórralo.")
    objeto = _a_objeto(pagina, nueva)
    xref_nuevo = nueva.xref

    # Se busca el texto viejo otra vez por su número en vez de reutilizar la variable
    # `anotacion`: después de crear una anotación, esa referencia puede apuntar a otra
    # y se terminaría borrando el texto nuevo.
    pagina.delete_annot(_buscar(pagina, xref))

    # Comprobación: el texto nuevo tiene que seguir en la página.
    try:
        _buscar(pagina, xref_nuevo)
    except ValueError:
        nueva, _ = modulo_texto.crear_anotacion_texto(pagina, texto, x, y, estilo)
        objeto = _a_objeto(pagina, nueva)
    return objeto, cambiados


def mover_dibujo(pagina, xref, dx, dy):
    """Mueve un dibujo y devuelve el objeto nuevo. Crea la copia antes de borrar el original."""
    anotacion = _buscar(pagina, xref)
    if dibujo.tipo_de(anotacion) is None:
        raise ValueError("Esta acción solo funciona con dibujos.")
    nueva = dibujo.mover_dibujo(pagina, anotacion, dx, dy)
    objeto = _a_objeto(pagina, nueva)
    # Se busca otra vez: la referencia anterior puede dejar de ser válida al crear otra anotación.
    pagina.delete_annot(_buscar(pagina, xref))
    return objeto


def mover_imagen(pagina, xref, dx, dy):
    """Mueve una imagen o un recuadro blanco y devuelve el objeto actualizado."""
    anotacion = _buscar(pagina, xref)
    imagenes.mover(pagina, anotacion, dx, dy)
    return _a_objeto(pagina, _buscar(pagina, xref))


def redimensionar(pagina, xref, rect):
    """Cambia el tamaño de una imagen o recuadro blanco."""
    imagenes.redimensionar(pagina, _buscar(pagina, xref), rect)
    return _a_objeto(pagina, _buscar(pagina, xref))


def rotar_imagen(pagina, xref):
    """Gira una imagen 90° y devuelve el objeto nuevo."""
    nueva = imagenes.rotar(pagina, _buscar(pagina, xref))
    nuevo = nueva.xref
    pagina.delete_annot(_buscar(pagina, xref))
    return _a_objeto(pagina, _buscar(pagina, nuevo))


def objeto_por_xref(pagina, xref):
    return _a_objeto(pagina, _buscar(pagina, xref))


def borrar_objeto(pagina, xref):
    """Quita el objeto de la página."""
    pagina.delete_annot(_buscar(pagina, xref))


def borrar_varios(pagina, xrefs):
    """Quita varios objetos de la página en una sola pasada. Devuelve cuántos borró.

    Buscar cada uno por separado recorría todas las anotaciones una vez por objeto
    (lentísimo con muchos trazos). Los que ya no existen se ignoran.
    """
    pendientes = set(xrefs)
    borrados = 0
    anotacion = pagina.first_annot
    while anotacion and pendientes:
        if anotacion.xref in pendientes:
            pendientes.discard(anotacion.xref)
            borrados += 1
            anotacion = pagina.delete_annot(anotacion)  # devuelve la siguiente anotación
        else:
            anotacion = anotacion.next
    return borrados
