"""Herramienta de escritura del visor: clic en la página, escribir y colocar el texto.

Al hacer clic aparece una cajita de texto sobre la página. El texto se coloca en el
PDF al pulsar Enter, al hacer clic en otro sitio o al salir de la cajita.
Shift + Enter hace una línea nueva y Esc cancela.

La misma cajita se usa para editar un texto que ya está en la página
(ver `editar`, la usa la herramienta de selección con el doble clic).
"""
import tkinter as tk
from tkinter import font as tkfont

from ui import tema

# Equivalentes de Windows para ver una vista previa parecida (el PDF usa las fuentes estándar)
TIPOGRAFIAS = {"Helvetica": "Arial", "Times": "Times New Roman", "Courier": "Courier New"}


def _hex(rgb) -> str:
    return "#%02X%02X%02X" % tuple(round(c * 255) for c in rgb)


class HerramientaTexto:
    def __init__(self, canvas, ubicar, obtener_escala, obtener_estilo, al_escribir, origen) -> None:
        """
        canvas:         el Canvas donde se ven las páginas.
        ubicar:         (x, y, indice=None) -> (indice, x_local, y_local) o None.
        obtener_escala: () -> píxeles por punto con el zoom actual.
        obtener_estilo: () -> EstiloTexto con lo elegido en la barra.
        al_escribir:    (indice, texto, x_pts, y_pts, estilo) que coloca el texto en el PDF.
        origen:         (indice) -> (x, y) de la esquina de esa página en el canvas.
        """
        self.canvas = canvas
        self._ubicar = ubicar
        self._escala = obtener_escala
        self._obtener_estilo = obtener_estilo
        self._al_escribir = al_escribir
        self._origen = origen

        self.activa = False
        self._editor = None
        self._ventana = None
        self._fuente = None  # hay que guardarla o Tk la borra
        self._indice = 0
        self._pos = (0.0, 0.0)  # esquina superior izquierda del texto, en puntos
        self._estilo = None
        self._destino = None    # si no es None, recibe el texto en vez de `al_escribir` (modo editar)

        canvas.bind("<ButtonPress-1>", self._al_presionar, add="+")

    # ---------------------------------------------------------- control

    def activar(self) -> None:
        self.activa = True
        self.canvas.configure(cursor="xterm")

    def desactivar(self) -> None:
        self.confirmar()
        self.activa = False
        self.canvas.configure(cursor="")

    def confirmar(self) -> None:
        """Coloca en el PDF el texto que se está escribiendo (si hay) y cierra la cajita."""
        if self._editor is None:
            return
        texto = self._editor.get("1.0", "end-1c")
        indice, pos, estilo, destino = self._indice, self._pos, self._estilo, self._destino
        self._cerrar()
        if not texto.strip():
            return
        if destino is not None:
            destino(texto.rstrip())
        else:
            self._al_escribir(indice, texto.rstrip(), pos[0], pos[1], estilo)

    def editar(self, indice, x_pts, y_pts, texto, estilo, al_confirmar) -> None:
        """Abre la cajita sobre un texto que ya existe. Al terminar llama a `al_confirmar(texto_nuevo)`."""
        self.confirmar()
        escala = self._escala()
        x0, y0 = self._origen(indice)
        self._abrir(x0 + x_pts * escala, y0 + y_pts * escala, indice, x_pts, y_pts, estilo, texto, al_confirmar)

    # ------------------------------------------------------------ cajita

    def _al_presionar(self, evento) -> None:
        if not self.activa:
            return
        x, y = self.canvas.canvasx(evento.x), self.canvas.canvasy(evento.y)
        self.confirmar()  # si había otro texto abierto, se coloca primero
        ubicacion = self._ubicar(x, y)
        if ubicacion is None:  # clic fuera de las páginas
            return
        indice, x_local, y_local = ubicacion
        escala = self._escala()
        self._abrir(x, y, indice, x_local / escala, y_local / escala, self._obtener_estilo())

    def _abrir(self, x, y, indice, x_pts, y_pts, estilo, texto="", destino=None) -> None:
        escala = self._escala()

        self._fuente = tkfont.Font(
            family=TIPOGRAFIAS.get(estilo.familia, "Arial"),
            size=-max(6, round(estilo.tamano * escala)),  # negativo = píxeles
            weight="bold" if estilo.negrita else "normal",
            slant="italic" if estilo.cursiva else "roman",
        )
        color = _hex(estilo.color)
        editor = tk.Text(
            self.canvas,
            font=self._fuente,
            fg=color,
            insertbackground=color,
            bg="white",
            bd=0,
            padx=0,
            pady=0,
            highlightthickness=1,
            highlightbackground=tema.ACENTO,
            highlightcolor=tema.ACENTO,
            wrap="none",
            width=10,
            height=1,
            undo=True,
        )
        self._editor = editor
        self._ventana = self.canvas.create_window(x, y, window=editor, anchor="nw")
        self._indice = indice
        self._pos = (x_pts, y_pts)
        self._estilo = estilo
        self._destino = destino

        if texto:
            editor.insert("1.0", texto)
            editor.mark_set("insert", "end-1c")
            self._ajustar_tamano()

        editor.bind("<Return>", lambda _e: self._al_enter())
        editor.bind("<Shift-Return>", self._salto_de_linea)
        editor.bind("<Escape>", lambda _e: self._cancelar())
        editor.bind("<FocusOut>", lambda _e: self.confirmar())
        editor.bind("<KeyRelease>", lambda _e: self._ajustar_tamano())
        editor.focus_set()

    def _al_enter(self) -> str:
        self.confirmar()
        return "break"

    def _salto_de_linea(self, _evento) -> str:
        self._editor.insert("insert", "\n")
        self._ajustar_tamano()
        return "break"

    def _cancelar(self) -> str:
        self._cerrar()
        return "break"

    def _ajustar_tamano(self) -> None:
        """La cajita crece mientras se escribe."""
        if self._editor is None:
            return
        lineas = self._editor.get("1.0", "end-1c").split("\n")
        self._editor.configure(width=max(10, max(len(l) for l in lineas) + 1), height=len(lineas))

    def _cerrar(self) -> None:
        editor, ventana = self._editor, self._ventana
        self._editor = self._ventana = None  # primero esto: evita que FocusOut vuelva a confirmar
        self._destino = None
        if ventana is not None:
            self.canvas.delete(ventana)
        if editor is not None:
            editor.destroy()
