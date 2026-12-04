"""Selección y arrastre de páginas en la columna de miniaturas.

- Clic: selecciona una página y salta a ella.
- Ctrl + clic: agrega o quita. Shift + clic: selecciona un rango.
- Arrastrar: cambia el orden. Clic derecho: menú de acciones.
- Ctrl + A: todas. Supr: eliminar. R: rotar a la derecha.
"""
import tkinter as tk

UMBRAL = 6        # píxeles para que cuente como arrastre
BORDE_SCROLL = 30  # píxeles: cerca del borde, la columna se desplaza sola


class SeleccionPaginas:
    def __init__(self, canvas, ir_a, rotar, eliminar, mover, extraer) -> None:
        """
        canvas:   la columna de miniaturas.
        ir_a:     (indice) muestra esa página.
        rotar:    (indices, grados)
        eliminar: (indices)
        mover:    (indices, hueco) con hueco de 0 a total.
        extraer:  (indices)
        """
        self.canvas = canvas
        self._ir_a = ir_a
        self._rotar = rotar
        self._eliminar = eliminar
        self._mover = mover
        self._extraer = extraer

        self._ancla = 0        # desde dónde se cuenta el rango con Shift
        self._pulsada = None   # (indice, y) donde se presionó
        self._arrastrando = False
        self._hueco = None

        canvas.bind("<ButtonPress-1>", self._al_presionar, add="+")
        canvas.bind("<B1-Motion>", self._al_arrastrar, add="+")
        canvas.bind("<ButtonRelease-1>", self._al_soltar, add="+")
        canvas.bind("<Button-3>", self._menu_contextual, add="+")
        canvas.bind("<Delete>", lambda _e: self._accion(self._eliminar))
        canvas.bind("<Key-r>", lambda _e: self._accion(self._rotar, 90))
        canvas.bind("<Key-R>", lambda _e: self._accion(self._rotar, 90))
        canvas.bind("<Control-a>", lambda _e: self.canvas.seleccionar(range(self.canvas.total())))

    def seleccionadas(self):
        return sorted(self.canvas.seleccion)

    def _accion(self, funcion, *extra) -> None:
        if self.canvas.seleccion:
            funcion(self.seleccionadas(), *extra)

    # ------------------------------------------------------------ mouse

    def _al_presionar(self, evento) -> None:
        self._pulsada, self._arrastrando, self._hueco = None, False, None
        i = self.canvas.indice_en(self.canvas.canvasy(evento.y))
        if i is None:
            return
        elegidas = set(self.canvas.seleccion)
        if evento.state & 0x4:  # Ctrl
            elegidas ^= {i}
            self._ancla = i
            self.canvas.seleccionar(elegidas)
            return
        if evento.state & 0x1:  # Shift
            desde = min(self._ancla, self.canvas.total() - 1)
            self.canvas.seleccionar(range(min(desde, i), max(desde, i) + 1))
            return
        self._ancla = i
        if i not in elegidas:  # si ya estaba elegida, se mantiene el grupo para arrastrarlo
            self.canvas.seleccionar([i])
        self._pulsada = (i, evento.y)

    def _al_arrastrar(self, evento) -> None:
        if self._pulsada is None:
            return
        if not self._arrastrando and abs(evento.y - self._pulsada[1]) < UMBRAL:
            return
        self._arrastrando = True
        if evento.y < BORDE_SCROLL:
            self.canvas.yview_scroll(-1, "units")
        elif evento.y > self.canvas.winfo_height() - BORDE_SCROLL:
            self.canvas.yview_scroll(1, "units")
        self._hueco = self.canvas.hueco_en(self.canvas.canvasy(evento.y))
        self.canvas.mostrar_hueco(self._hueco)

    def _al_soltar(self, _evento) -> None:
        if self._pulsada is None:
            return
        i, arrastro, hueco = self._pulsada[0], self._arrastrando, self._hueco
        self._pulsada, self._arrastrando, self._hueco = None, False, None
        self.canvas.mostrar_hueco(None)
        if arrastro:
            self._accion(self._mover, hueco)
        else:  # clic simple: queda solo esa página
            self.canvas.seleccionar([i])
            self._ir_a(i)

    def _menu_contextual(self, evento) -> None:
        self.canvas.focus_set()
        i = self.canvas.indice_en(self.canvas.canvasy(evento.y))
        if i is None:
            return
        if i not in self.canvas.seleccion:
            self._ancla = i
            self.canvas.seleccionar([i])

        elegidas = self.seleccionadas()
        cuantas = "página" if len(elegidas) == 1 else f"{len(elegidas)} páginas"
        total = self.canvas.total()
        menu = tk.Menu(self.canvas, tearoff=False)
        menu.add_command(label="Rotar a la derecha", command=lambda: self._rotar(elegidas, 90))
        menu.add_command(label="Rotar a la izquierda", command=lambda: self._rotar(elegidas, -90))
        menu.add_separator()
        menu.add_command(
            label="Subir",
            command=lambda: self._mover(elegidas, elegidas[0] - 1),
            state="normal" if elegidas[0] > 0 else "disabled",
        )
        menu.add_command(
            label="Bajar",
            command=lambda: self._mover(elegidas, elegidas[-1] + 2),
            state="normal" if elegidas[-1] < total - 1 else "disabled",
        )
        menu.add_separator()
        menu.add_command(label=f"Extraer {cuantas}…", command=lambda: self._extraer(elegidas))
        menu.add_command(
            label=f"Eliminar {cuantas}",
            command=lambda: self._eliminar(elegidas),
            state="normal" if len(elegidas) < total else "disabled",
        )
        try:
            menu.tk_popup(evento.x_root, evento.y_root)
        finally:
            menu.grab_release()
