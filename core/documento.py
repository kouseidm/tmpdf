"""Acceso a un PDF abierto: tamaños de página y renderizado con PyMuPDF.

No sabe nada de la interfaz: solo abre el archivo y entrega datos e imágenes.
"""
import os

try:
    import pymupdf as fitz  # nombre nuevo (PyMuPDF >= 1.24.3)
except ImportError:  # pragma: no cover
    import fitz  # nombre clásico

from PIL import Image


class ErrorPDF(Exception):
    """El PDF no se pudo abrir o no se puede usar."""


class DocumentoPDF:
    """Un PDF abierto. Recuerda llamar a `cerrar()` cuando ya no se use."""

    def __init__(self, ruta: str) -> None:
        self.ruta = ruta
        self.nombre = os.path.basename(ruta)
        self._doc = None

        try:
            doc = fitz.open(ruta)
        except Exception as error:
            raise ErrorPDF(
                "No se pudo abrir el archivo. Puede estar dañado o en uso por otro programa."
            ) from error

        if doc.needs_pass:
            doc.close()
            raise ErrorPDF(
                "Este PDF está protegido con contraseña. "
                "La opción para abrirlo llegará en una próxima etapa."
            )
        if doc.page_count == 0:
            doc.close()
            raise ErrorPDF("El PDF no tiene páginas.")

        self._doc = doc
        # Tamaño de cada página en puntos (1 pt = 1/72 pulgada), ya con la rotación aplicada.
        self._tamanos = [(doc[i].rect.width, doc[i].rect.height) for i in range(doc.page_count)]

    @property
    def total_paginas(self) -> int:
        return len(self._tamanos)

    def tamano_pagina(self, indice: int) -> tuple[float, float]:
        """(ancho, alto) de la página en puntos. `indice` empieza en 0."""
        return self._tamanos[indice]

    def renderizar(self, indice: int, escala: float) -> Image.Image:
        """Dibuja la página como imagen. `escala` = píxeles por punto."""
        if self._doc is None:
            raise ErrorPDF("El documento ya está cerrado.")
        pagina = self._doc[indice]
        pix = pagina.get_pixmap(matrix=fitz.Matrix(escala, escala), alpha=False)
        return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

    def cerrar(self) -> None:
        if self._doc is not None:
            self._doc.close()
            self._doc = None
