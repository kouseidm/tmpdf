"""Operaciones con páginas: rotar, eliminar, reordenar y extraer (PyMuPDF).

No importa nada de ui/. Los índices empiezan en 0. Las anotaciones (texto,
dibujos, imágenes) viajan junto con su página.
"""
try:
    import pymupdf as fitz  # nombre nuevo (PyMuPDF >= 1.24.3)
except ImportError:  # pragma: no cover
    import fitz  # nombre clásico


def _validos(doc, indices):
    """Los índices sin repetir y en orden; ValueError si alguno no existe."""
    lista = sorted(set(indices))
    if not lista or lista[0] < 0 or lista[-1] >= doc.page_count:
        raise ValueError("No hay páginas válidas seleccionadas.")
    return lista


def rotar(doc, indices, grados) -> None:
    """Gira las páginas `grados` (múltiplo de 90; positivo = a la derecha)."""
    for i in _validos(doc, indices):
        pagina = doc[i]
        pagina.set_rotation((pagina.rotation + grados) % 360)


def eliminar(doc, indices) -> None:
    quitar = set(_validos(doc, indices))
    quedan = [i for i in range(doc.page_count) if i not in quitar]
    if not quedan:
        raise ValueError("No puedes eliminar todas las páginas.")
    doc.select(quedan)


def orden_al_mover(total, indices, destino):
    """Nuevo orden si las páginas `indices` se colocan en el hueco `destino`.

    `destino` va de 0 (antes de la primera) a `total` (después de la última).
    """
    mover_ = sorted(set(indices))
    resto = [i for i in range(total) if i not in mover_]
    posicion = sum(1 for i in resto if i < destino)
    return resto[:posicion] + mover_ + resto[posicion:]


def reordenar(doc, orden) -> None:
    if sorted(orden) != list(range(doc.page_count)):
        raise ValueError("El orden de las páginas no es válido.")
    doc.select(orden)


def insertar_en_blanco(doc, hueco, ancho, alto) -> int:
    """Inserta una página en blanco en el hueco indicado (0 = antes de la primera,
    total = después de la última). Devuelve su índice."""
    if hueco < 0 or hueco > doc.page_count:
        raise ValueError("La posición de la página nueva no es válida.")
    doc.new_page(pno=hueco, width=ancho, height=alto)
    return hueco


def extraer(datos: bytes, indices) -> bytes:
    """Un PDF nuevo solo con esas páginas. `datos` es el PDF completo; no se modifica."""
    with fitz.open(stream=datos, filetype="pdf") as copia:
        copia.select(_validos(copia, indices))
        return copia.tobytes(garbage=3, deflate=True)
