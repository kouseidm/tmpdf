"""Acceso a un PDF abierto: tamaños de página, renderizado, edición, historial y guardado (PyMuPDF).

No sabe nada de la interfaz: solo abre el archivo y entrega datos e imágenes.
El PDF se carga en memoria, así que el archivo original no queda bloqueado
y se puede guardar encima de él sin problemas en Windows.

Deshacer y rehacer: antes de cada cambio se guarda una copia completa del PDF
en memoria. Deshacer es volver a cargar esa copia. Es simple y sirve para
cualquier herramienta futura (dibujo, imágenes, rotar páginas...).
"""
import os
import tempfile
import time

try:
    import pymupdf as fitz  # nombre nuevo (PyMuPDF >= 1.24.3)
except ImportError:  # pragma: no cover
    import fitz  # nombre clásico

from PIL import Image

from core import anotaciones, dibujo, imagenes, objetos, paginas
from core import texto as modulo_texto

MAX_PASOS = 50                      # cuántos cambios se pueden deshacer como máximo
MAX_BYTES_HISTORIAL = 300 * 1024 * 1024  # memoria máxima del historial (en PDF grandes caben menos pasos)


class ErrorPDF(Exception):
    """El PDF no se pudo abrir, guardar o usar."""


class DocumentoPDF:
    """Un PDF abierto. Recuerda llamar a `cerrar()` cuando ya no se use."""

    def __init__(self, ruta: str) -> None:
        self.ruta = os.path.abspath(ruta)
        self.nombre = os.path.basename(self.ruta)
        self.modificado = False
        self.al_cambiar_estado = None  # función sin argumentos; la interfaz la usa para el título y los botones
        self._doc = None

        # Historial: copias del PDF (en bytes) antes de cada cambio.
        self._pila_deshacer = []
        self._pila_rehacer = []
        self._guardado = 0  # cuántos pasos había cuando se guardó (None = ese estado ya no existe)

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
        self._tamanos = self._leer_tamanos(doc)

    @staticmethod
    def _leer_tamanos(doc):
        # Tamaño de cada página en puntos (1 pt = 1/72 pulgada), ya con la rotación aplicada.
        return [(doc[i].rect.width, doc[i].rect.height) for i in range(doc.page_count)]

    def _abierto(self):
        if self._doc is None:
            raise ErrorPDF("El documento ya está cerrado.")
        return self._doc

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

    # ---------------------------------------------------------- historial

    @property
    def puede_deshacer(self) -> bool:
        return bool(self._pila_deshacer)

    @property
    def puede_rehacer(self) -> bool:
        return bool(self._pila_rehacer)

    def _instantanea(self) -> bytes:
        """Copia del PDF tal como está ahora. Se toma ANTES de cada cambio."""
        doc = self._abierto()
        try:
            return doc.tobytes()
        except Exception as error:
            raise ErrorPDF("No se pudo preparar el cambio en el documento.") from error

    def _cargar(self, datos: bytes) -> None:
        """Reemplaza el PDF en memoria por la copia `datos`. Si falla, no se cambia nada."""
        nuevo = fitz.open(stream=datos, filetype="pdf")
        viejo, self._doc = self._doc, nuevo
        self._tamanos = self._leer_tamanos(nuevo)
        if viejo is not None:
            viejo.close()

    def _restaurar_tras_error(self, antes: bytes) -> None:
        """Si un cambio falló a medias, el PDF vuelve a como estaba (sin dejar restos)."""
        try:
            self._cargar(antes)
        except Exception:
            pass

    def _registrar_cambio(self, antes: bytes) -> None:
        """Las herramientas de edición llaman a esto cuando un cambio salió bien."""
        pasos = len(self._pila_deshacer)
        if self._guardado is not None and self._guardado > pasos:
            self._guardado = None  # el estado guardado estaba en lo que ya no se puede rehacer
        self._pila_rehacer.clear()
        self._pila_deshacer.append(antes)
        self._recortar_historial()
        self._actualizar_modificado()

    def _recortar_historial(self) -> None:
        """Descarta los pasos más viejos si hay demasiados o si ocupan demasiada memoria."""
        def total() -> int:
            return sum(len(x) for x in self._pila_deshacer) + sum(len(x) for x in self._pila_rehacer)

        while len(self._pila_deshacer) > MAX_PASOS or (
            len(self._pila_deshacer) > 1 and total() > MAX_BYTES_HISTORIAL
        ):
            self._pila_deshacer.pop(0)
            if self._guardado is not None:
                self._guardado -= 1
                if self._guardado < 0:
                    self._guardado = None

    def _actualizar_modificado(self) -> None:
        """Hay cambios sin guardar solo si el estado actual no es el que se guardó."""
        self.modificado = self._guardado != len(self._pila_deshacer)
        self._avisar_estado()

    def _avisar_estado(self) -> None:
        if self.al_cambiar_estado:
            self.al_cambiar_estado()

    def deshacer(self) -> bool:
        """Vuelve al estado anterior. Devuelve False si no había nada que deshacer."""
        return self._recorrer_historial(self._pila_deshacer, self._pila_rehacer, "deshacer")

    def rehacer(self) -> bool:
        """Repite el cambio deshecho. Devuelve False si no había nada que rehacer."""
        return self._recorrer_historial(self._pila_rehacer, self._pila_deshacer, "rehacer")

    def _recorrer_historial(self, origen: list, destino: list, verbo: str) -> bool:
        if not origen:
            return False
        actual = self._instantanea()
        try:
            self._cargar(origen[-1])
        except Exception as error:
            raise ErrorPDF(f"No se pudo {verbo} el cambio.") from error
        origen.pop()
        destino.append(actual)
        self._actualizar_modificado()
        return True

    # ------------------------------------------------------------ cambios

    def marcar_texto(self, indice: int, tipo: str, rect, color: str) -> int:
        """Resalta, subraya o tacha el texto dentro de `rect` (puntos, página como se ve).

        Devuelve cuántas líneas se marcaron (0 si ahí no hay texto).
        Solo cambia el PDF en memoria; el archivo original no se toca hasta guardar.
        """
        antes = self._instantanea()
        try:
            cantidad = anotaciones.aplicar_marcado(self._doc[indice], tipo, rect, color)
        except Exception as error:
            self._restaurar_tras_error(antes)
            raise ErrorPDF("No se pudo aplicar el marcado en esa zona.") from error
        if cantidad:
            self._registrar_cambio(antes)
        return cantidad

    def escribir_texto(self, indice: int, texto: str, x: float, y: float, estilo) -> int:
        """Escribe `texto` con su esquina superior izquierda en (x, y), en puntos de la página como se ve.

        Devuelve cuántos caracteres no eran compatibles y se cambiaron por «?».
        Solo cambia el PDF en memoria; el archivo original no se toca hasta guardar.
        """
        antes = self._instantanea()
        try:
            cambiados = modulo_texto.agregar_texto(self._doc[indice], texto, x, y, estilo)
        except Exception as error:
            self._restaurar_tras_error(antes)
            raise ErrorPDF("No se pudo escribir el texto en la página.") from error
        self._registrar_cambio(antes)
        return cambiados

    def dibujar(self, indice: int, tipo: str, puntos, estilo) -> None:
        """Agrega un trazo o figura. `puntos` en puntos de la página como se ve."""
        antes = self._instantanea()
        try:
            dibujo.agregar_dibujo(self._doc[indice], tipo, puntos, estilo)
        except Exception as error:
            self._restaurar_tras_error(antes)
            raise ErrorPDF("No se pudo dibujar en la página.") from error
        self._registrar_cambio(antes)

    def insertar_imagen(self, indice: int, imagen, rect):
        """Coloca una imagen (de `imagenes.cargar_imagen`). Devuelve el objeto creado."""
        antes = self._instantanea()
        try:
            pagina = self._doc[indice]
            xref = imagenes.insertar_imagen(pagina, imagen, rect).xref
            objeto = objetos.objeto_por_xref(pagina, xref)
        except Exception as error:
            self._restaurar_tras_error(antes)
            raise ErrorPDF("No se pudo insertar la imagen.") from error
        self._registrar_cambio(antes)
        return objeto

    def tapar_area(self, indice: int, rect) -> None:
        """Pone un recuadro blanco sobre `rect`."""
        antes = self._instantanea()
        try:
            imagenes.tapar_area(self._doc[indice], rect)
        except Exception as error:
            self._restaurar_tras_error(antes)
            raise ErrorPDF("No se pudo tapar esa zona.") from error
        self._registrar_cambio(antes)

    def redimensionar_objeto(self, indice: int, objeto, rect):
        """Cambia el tamaño de una imagen o recuadro. Devuelve el objeto actualizado."""
        return self._modificar(
            lambda: objetos.redimensionar(self._doc[indice], objeto.xref, rect),
            "No se pudo cambiar el tamaño.",
        )

    def rotar_imagen(self, indice: int, objeto):
        """Gira una imagen 90° a la derecha. Devuelve el objeto nuevo."""
        return self._modificar(
            lambda: objetos.rotar_imagen(self._doc[indice], objeto.xref),
            "No se pudo rotar la imagen.",
        )

    def _modificar(self, accion, mensaje):
        """Ejecuta un cambio con su copia para deshacer; si falla, restaura el PDF."""
        antes = self._instantanea()
        try:
            resultado = accion()
        except Exception as error:
            self._restaurar_tras_error(antes)
            raise ErrorPDF(mensaje) from error
        self._registrar_cambio(antes)
        return resultado

    # ------------------------------------------------------------ objetos

    def _pagina(self, indice: int):
        return self._abierto()[indice]

    def objeto_en(self, indice: int, x: float, y: float):
        """El objeto (texto, resaltado...) que hay en el punto (x, y) en puntos, o None."""
        pagina = self._pagina(indice)
        try:
            return objetos.objeto_en(pagina, x, y)
        except Exception as error:
            raise ErrorPDF("No se pudo buscar el objeto en la página.") from error

    def dibujos_en(self, indice: int, x: float, y: float, radio: float = 0.0):
        """Dibujos de TmPDF tocados por el radio indicado, en puntos visibles."""
        pagina = self._pagina(indice)
        try:
            return objetos.dibujos_en(pagina, x, y, radio)
        except Exception as error:
            raise ErrorPDF("No se pudieron buscar dibujos en la página.") from error

    def borrar_dibujos(self, dibujos) -> None:
        """Borra varios dibujos (pares índice/xref) como una sola acción deshacible."""
        unicos = list(dict.fromkeys(dibujos))
        if not unicos:
            return
        antes = self._instantanea()
        try:
            for indice, xref in unicos:
                objetos.borrar_objeto(self._doc[indice], xref)
        except Exception as error:
            self._restaurar_tras_error(antes)
            raise ErrorPDF("No se pudieron borrar los dibujos.") from error
        self._registrar_cambio(antes)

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
        """Mueve un texto, dibujo, imagen o recuadro `dx`, `dy` puntos. Devuelve el objeto ya movido."""
        if objeto.tipo in ("imagen", "blanco"):
            antes = self._instantanea()
            try:
                nuevo = objetos.mover_imagen(self._doc[indice], objeto.xref, dx, dy)
            except Exception as error:
                self._restaurar_tras_error(antes)
                raise ErrorPDF("No se pudo mover el objeto.") from error
            self._registrar_cambio(antes)
            return nuevo
        if objeto.tipo in dibujo.TIPOS:
            antes = self._instantanea()
            try:
                nuevo = objetos.mover_dibujo(self._doc[indice], objeto.xref, dx, dy)
            except Exception as error:
                self._restaurar_tras_error(antes)
                raise ErrorPDF("No se pudo mover el dibujo.") from error
            self._registrar_cambio(antes)
            return nuevo
        nuevo, _cambiados = self._cambiar_texto(indice, objeto, None, None, dx, dy, "mover")
        return nuevo

    def editar_texto_objeto(self, indice: int, objeto, texto=None, estilo=None):
        """Cambia el texto y/o el estilo (None = dejarlo igual). Devuelve (objeto, caracteres cambiados)."""
        return self._cambiar_texto(indice, objeto, texto, estilo, 0.0, 0.0, "editar")

    def _cambiar_texto(self, indice, objeto, texto, estilo, dx, dy, verbo):
        antes = self._instantanea()
        try:
            resultado = objetos.reemplazar_texto(self._doc[indice], objeto.xref, texto, estilo, dx, dy)
        except ValueError as error:
            self._restaurar_tras_error(antes)
            raise ErrorPDF(str(error)) from error
        except Exception as error:
            self._restaurar_tras_error(antes)
            raise ErrorPDF(f"No se pudo {verbo} el texto.") from error
        self._registrar_cambio(antes)
        return resultado

    def borrar_objeto(self, indice: int, objeto) -> None:
        """Quita un objeto de la página."""
        antes = self._instantanea()
        try:
            objetos.borrar_objeto(self._doc[indice], objeto.xref)
        except ValueError as error:
            self._restaurar_tras_error(antes)
            raise ErrorPDF(str(error)) from error
        except Exception as error:
            self._restaurar_tras_error(antes)
            raise ErrorPDF("No se pudo borrar el objeto.") from error
        self._registrar_cambio(antes)

    # ------------------------------------------------------------ páginas

    def rotar_paginas(self, indices, grados: int) -> None:
        self._cambiar_paginas(lambda: paginas.rotar(self._doc, indices, grados), "rotar las páginas")

    def eliminar_paginas(self, indices) -> None:
        self._cambiar_paginas(lambda: paginas.eliminar(self._doc, indices), "eliminar las páginas")

    def mover_paginas(self, indices, hueco: int):
        """Mueve las páginas al hueco indicado. Devuelve sus nuevas posiciones ([] si nada cambió)."""
        orden = paginas.orden_al_mover(self.total_paginas, indices, hueco)
        if orden == list(range(self.total_paginas)):
            return []
        self._cambiar_paginas(lambda: paginas.reordenar(self._doc, orden), "reordenar las páginas")
        movidas = set(indices)
        return [nueva for nueva, vieja in enumerate(orden) if vieja in movidas]

    def agregar_pagina_en_blanco(self, hueco: int) -> int:
        """Agrega una página en blanco en el hueco (0 a total). Devuelve su índice.

        Tiene el mismo tamaño que la página vecina (la anterior; si es la primera, la siguiente).
        """
        vecina = hueco - 1 if hueco > 0 else 0
        ancho, alto = self.tamano_pagina(min(max(vecina, 0), self.total_paginas - 1))
        resultado = []
        self._cambiar_paginas(
            lambda: resultado.append(paginas.insertar_en_blanco(self._doc, hueco, ancho, alto)),
            "agregar la página en blanco",
        )
        return resultado[0]

    def _cambiar_paginas(self, accion, que: str) -> None:
        antes = self._instantanea()
        try:
            accion()
            self._tamanos = self._leer_tamanos(self._doc)
        except Exception as error:
            self._restaurar_tras_error(antes)
            raise ErrorPDF(f"No se pudo {que}.") from error
        self._registrar_cambio(antes)

    def extraer_paginas(self, indices, destino: str) -> None:
        """Guarda esas páginas en un PDF nuevo. El documento abierto no cambia."""
        destino = os.path.abspath(destino)
        if os.path.normcase(destino) == os.path.normcase(self.ruta):
            raise ErrorPDF("Elige otro nombre: no se puede reemplazar el PDF que está abierto.")
        try:
            datos = paginas.extraer(self._abierto().tobytes(), indices)
        except Exception as error:
            raise ErrorPDF("No se pudieron extraer las páginas.") from error
        self._escribir_seguro(datos, destino)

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
            # Se comprime una copia: "garbage" renumera los objetos y, hecho sobre el
            # documento abierto, el objeto seleccionado dejaría de encontrarse.
            with fitz.open(stream=self._doc.tobytes(), filetype="pdf") as copia:
                datos = copia.tobytes(garbage=3, deflate=True)
        except Exception as error:
            raise ErrorPDF("No se pudo generar el PDF para guardarlo.") from error

        self._escribir_seguro(datos, destino)

        self.ruta = destino
        self.nombre = os.path.basename(destino)
        self._guardado = len(self._pila_deshacer)  # este es el estado guardado
        self._actualizar_modificado()

    def _escribir_seguro(self, datos: bytes, destino: str) -> None:
        """Escribe un temporal completo y solo después reemplaza a `destino`."""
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
        self._pila_deshacer.clear()
        self._pila_rehacer.clear()
        if self._doc is not None:
            self._doc.close()
            self._doc = None
