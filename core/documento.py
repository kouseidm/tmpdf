"""Acceso a un PDF abierto: tamaños de página, renderizado y guardado (PyMuPDF).

No sabe nada de la interfaz: solo abre el archivo y entrega datos e imágenes.
El PDF se carga en memoria, así que el archivo original no queda bloqueado
y se puede guardar encima de él sin problemas en Windows.
"""
import os
import tempfile
import time

try:
    import pymupdf as fitz  # nombre nuevo (PyMuPDF >= 1.24.3)
except ImportError:  # pragma: no cover
    import fitz  # nombre clásico

from PIL import Image

from core import anotaciones, objetos
from core import texto as modulo_texto


class ErrorPDF(Exception):
    """El PDF no se pudo abrir, guardar o usar."""


class DocumentoPDF:
    """Un PDF abierto. Recuerda llamar a `cerrar()` cuando ya no se use."""

    def __init__(self, ruta: str) -> None:
        self.ruta = os.path.abspath(ruta)
        self.nombre = os.path.basename(self.ruta)
        self.modificado = False
        self.al_cambiar_estado = None  # función sin argumentos; la interfaz la usa para el título
        self._doc = None

        try:
            with open(self.ruta, "rb") as archivo:
                datos = archivo.read()
        except OSError as error:
            raise ErrorPDF("No se pudo leer el archivo. Revisa que exista y que puedas abrirlo.") from error

        try:
            doc = fitz.open(stream=datos, filetype="pdf")
        except Exception as error:
            raise ErrorPDF("No se pudo abrir el archivo. Puede estar dañado.") from error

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

    # ----------------------------------------------------------- lectura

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

    # ------------------------------------------------------------ cambios

    def marcar_modificado(self) -> None:
        """Las herramientas de edición llaman a esto cada vez que cambian el PDF."""
        if not self.modificado:
            self.modificado = True
            self._avisar_estado()

    def _avisar_estado(self) -> None:
        if self.al_cambiar_estado:
            self.al_cambiar_estado()

    def marcar_texto(self, indice: int, tipo: str, rect, color: str) -> int:
        """Resalta, subraya o tacha el texto dentro de `rect` (puntos, página como se ve).

        Devuelve cuántas líneas se marcaron (0 si ahí no hay texto).
        Solo cambia el PDF en memoria; el archivo original no se toca hasta guardar.
        """
        if self._doc is None:
            raise ErrorPDF("El documento ya está cerrado.")
        try:
            cantidad = anotaciones.aplicar_marcado(self._doc[indice], tipo, rect, color)
        except Exception as error:
            raise ErrorPDF("No se pudo aplicar el marcado en esa zona.") from error
        if cantidad:
            self.marcar_modificado()
        return cantidad

    def escribir_texto(self, indice: int, texto: str, x: float, y: float, estilo) -> int:
        """Escribe `texto` con su esquina superior izquierda en (x, y), en puntos de la página como se ve.

        Devuelve cuántos caracteres no eran compatibles y se cambiaron por «?».
        Solo cambia el PDF en memoria; el archivo original no se toca hasta guardar.
        """
        if self._doc is None:
            raise ErrorPDF("El documento ya está cerrado.")
        try:
            cambiados = modulo_texto.agregar_texto(self._doc[indice], texto, x, y, estilo)
        except Exception as error:
            raise ErrorPDF("No se pudo escribir el texto en la página.") from error
        self.marcar_modificado()
        return cambiados

    # ------------------------------------------------------------ objetos

    def _pagina(self, indice: int):
        if self._doc is None:
            raise ErrorPDF("El documento ya está cerrado.")
        return self._doc[indice]

    def objeto_en(self, indice: int, x: float, y: float):
        """El objeto (texto, resaltado...) que hay en el punto (x, y) en puntos, o None."""
        pagina = self._pagina(indice)
        try:
            return objetos.objeto_en(pagina, x, y)
        except Exception as error:
            raise ErrorPDF("No se pudo buscar el objeto en la página.") from error

    def leer_texto_objeto(self, indice: int, objeto):
        """(texto, estilo) de un objeto de texto."""
        pagina = self._pagina(indice)
        try:
            return objetos.leer_texto(pagina, objeto.xref)
        except ValueError as error:
            raise ErrorPDF(str(error)) from error
        except Exception as error:
            raise ErrorPDF("No se pudo leer el texto seleccionado.") from error

    def mover_objeto(self, indice: int, objeto, dx: float, dy: float):
        """Mueve un objeto de texto `dx`, `dy` puntos. Devuelve el objeto ya movido."""
        nuevo, _cambiados = self._cambiar_texto(indice, objeto, None, None, dx, dy, "mover")
        return nuevo

    def editar_texto_objeto(self, indice: int, objeto, texto=None, estilo=None):
        """Cambia el texto y/o el estilo (None = dejarlo igual). Devuelve (objeto, caracteres cambiados)."""
        return self._cambiar_texto(indice, objeto, texto, estilo, 0.0, 0.0, "editar")

    def _cambiar_texto(self, indice, objeto, texto, estilo, dx, dy, verbo):
        pagina = self._pagina(indice)
        try:
            resultado = objetos.reemplazar_texto(pagina, objeto.xref, texto, estilo, dx, dy)
        except ValueError as error:
            raise ErrorPDF(str(error)) from error
        except Exception as error:
            raise ErrorPDF(f"No se pudo {verbo} el texto.") from error
        self.marcar_modificado()
        return resultado

    def borrar_objeto(self, indice: int, objeto) -> None:
        """Quita un objeto de la página."""
        pagina = self._pagina(indice)
        try:
            objetos.borrar_objeto(pagina, objeto.xref)
        except ValueError as error:
            raise ErrorPDF(str(error)) from error
        except Exception as error:
            raise ErrorPDF("No se pudo borrar el objeto.") from error
        self.marcar_modificado()

    # ------------------------------------------------------------ guardado

    def guardar(self) -> None:
        """Guarda sobre el archivo actual."""
        self.guardar_como(self.ruta)

    def guardar_como(self, destino: str) -> None:
        """Guarda en `destino`; desde ahora el documento pasa a ser ese archivo.

        Es un guardado seguro: primero se escribe un archivo temporal completo
        y solo después reemplaza al destino. Si algo falla, el archivo anterior
        queda intacto.
        """
        if self._doc is None:
            raise ErrorPDF("El documento ya está cerrado.")
        destino = os.path.abspath(destino)

        try:
            datos = self._doc.tobytes(garbage=3, deflate=True)
        except Exception as error:
            raise ErrorPDF("No se pudo generar el PDF para guardarlo.") from error

        temporal = None
        try:
            descriptor, temporal = tempfile.mkstemp(
                prefix=".tmpdf_", suffix=".tmp", dir=os.path.dirname(destino)
            )
            with os.fdopen(descriptor, "wb") as archivo:
                archivo.write(datos)
                archivo.flush()
                os.fsync(archivo.fileno())
            self._reemplazar(temporal, destino)
            temporal = None
        except OSError as error:
            raise ErrorPDF(
                "No se pudo guardar el archivo. Revisa que tengas permiso en esa carpeta "
                "y que el PDF no esté abierto en otro programa."
            ) from error
        finally:
            if temporal and os.path.exists(temporal):
                try:
                    os.remove(temporal)
                except OSError:
                    pass

        self.ruta = destino
        self.nombre = os.path.basename(destino)
        self.modificado = False
        self._avisar_estado()

    @staticmethod
    def _reemplazar(origen: str, destino: str) -> None:
        """os.replace con reintentos: OneDrive o el antivirus a veces bloquean el archivo un instante."""
        for intento in range(5):
            try:
                os.replace(origen, destino)
                return
            except PermissionError:
                if intento == 4:
                    raise
                time.sleep(0.25)

    def cerrar(self) -> None:
        if self._doc is not None:
            self._doc.close()
            self._doc = None
