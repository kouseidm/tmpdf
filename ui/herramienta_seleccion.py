"""Herramienta de selección del visor.

- Clic: selecciona un objeto (texto, resaltado, subrayado o tachado).
- Arrastrar un texto: lo mueve (al soltar se coloca en el PDF).
- Doble clic en un texto: lo edita.
- Supr o Retroceso: borra el objeto seleccionado.

No dibuja páginas ni habla con el PDF: el visor le pasa las funciones.
"""
from ui import tema

UMBRAL_ARRASTRE = 4  # píxeles que hay que mover el mouse para que cuente como arrastre
TIEMPO_DOBLE_CLIC = 400  # milisegundos entre dos clics para que cuenten como doble clic
RELLENO = 3          # píxeles de aire entre el objeto y su recuadro de selección


class HerramientaSeleccion:
    def __init__(self, canvas, ubicar, origen, obtener_escala, buscar, mover, borrar, editar, al_cambiar) -> None:
        """
        canvas:         el Canvas donde se ven las páginas.
        ubicar:         (x, y, indice=None) -> (indice, x_local, y_local) o None.
        origen:         (indice) -> (x, y) de la esquina de esa página en el canvas.
        obtener_escala: () -> píxeles por punto con el zoom actual.
        buscar:         (indice, x_pts, y_pts) -> ObjetoPDF o None.
        mover:          (indice, objeto, dx_pts, dy_pts) -> ObjetoPDF nuevo, o None si falló.
        borrar:         (indice, objeto) -> True si se borró.
        editar:         (indice, objeto) abre la edición del texto.
        al_cambiar:     () se llama cuando cambia la selección.
        """
        self.canvas = canvas
        self._ubicar = ubicar
        self._origen = origen
        self._escala = obtener_escala
        self._buscar = buscar
        self._mover = mover
        self._borrar = borrar
        self._editar = editar
        self._al_cambiar = al_cambiar

        self.activa = False
        self.indice = None   # página del objeto seleccionado
        self.objeto = None   # ObjetoPDF seleccionado (o None)

        self._inicio = None        # (x, y) del canvas donde empezó el arrastre
        self._previo = (0.0, 0.0)  # cuánto se ha movido ya el recuadro
        self._moviendo = False
        self._ultimo_clic = None   # (hora en ms, página, xref) del clic anterior

        # add="+" para no quitarle sus eventos al visor ni a las otras herramientas
        canvas.bind("<ButtonPress-1>", self._al_presionar, add="+")
        canvas.bind("<B1-Motion>", self._al_arrastrar, add="+")
        canvas.bind("<ButtonRelease-1>", self._al_soltar, add="+")
        canvas.bind("<Delete>", self._al_tecla_borrar, add="+")
        canvas.bind("<BackSpace>", self._al_tecla_borrar, add="+")

    # ---------------------------------------------------------- control

    def activar(self) -> None:
        self.activa = True
        self.canvas.configure(cursor="")

    def desactivar(self) -> None:
        self.activa = False
        self._inicio = None
        self._moviendo = False
        self._ultimo_clic = None
        self.deseleccionar()

    def seleccionar(self, indice, objeto) -> None:
        """Deja `objeto` (de la página `indice`) como el seleccionado y dibuja su recuadro."""
        if objeto is None:
            self.deseleccionar()
            return
        self.indice, self.objeto = indice, objeto
        self.redibujar()
        self._al_cambiar()

    def deseleccionar(self) -> None:
        habia = self.objeto is not None
        self.indice, self.objeto = None, None
        self.canvas.delete("seleccion")
        if habia:
            self._al_cambiar()

    def redibujar(self) -> None:
        """Vuelve a dibujar el recuadro (hay que llamarlo tras un zoom o un cambio de ancho)."""
        self.canvas.delete("seleccion")
        if self.objeto is None or self.indice is None:
            return
        k = self._escala()
        x0, y0 = self._origen(self.indice)
        a, b, c, d = self.objeto.rect
        self.canvas.create_rectangle(
            x0 + a * k - RELLENO, y0 + b * k - RELLENO,
            x0 + c * k + RELLENO, y0 + d * k + RELLENO,
            outline=tema.ACENTO, width=2, dash=(5, 3), tags="seleccion",
        )
        self.canvas.tag_raise("seleccion")

    # ------------------------------------------------------------ mouse

    def _punto(self, evento):
        return self.canvas.canvasx(evento.x), self.canvas.canvasy(evento.y)

    def _al_presionar(self, evento) -> None:
        if not self.activa:
            return
        x, y = self._punto(evento)
        self._inicio, self._previo, self._moviendo = None, (0.0, 0.0), False

        ubicacion = self._ubicar(x, y)
        if ubicacion is None:  # clic fuera de las páginas
            self.deseleccionar()
            return

        indice, x_local, y_local = ubicacion
        k = self._escala()
        objeto = self._buscar(indice, x_local / k, y_local / k)
        if objeto is None:  # clic en un espacio vacío
            self.deseleccionar()
            return

        # Doble clic (lo detectamos a mano: enlazar <Double-Button-1> haría que las
        # otras herramientas se pierdan el segundo clic).
        anterior, self._ultimo_clic = self._ultimo_clic, (evento.time, indice, objeto.xref)
        es_doble = (
            anterior is not None
            and evento.time - anterior[0] <= TIEMPO_DOBLE_CLIC
            and anterior[1:] == (indice, objeto.xref)
        )

        self.seleccionar(indice, objeto)
        if es_doble and objeto.editable:
            self._ultimo_clic = None
            self._editar(indice, objeto)
            return
        if objeto.movible:
            self._inicio = (x, y)

    def _al_arrastrar(self, evento) -> None:
        if not self.activa or self._inicio is None:
            return
        x, y = self._punto(evento)
        dx, dy = x - self._inicio[0], y - self._inicio[1]
        if not self._moviendo and abs(dx) < UMBRAL_ARRASTRE and abs(dy) < UMBRAL_ARRASTRE:
            return
        self._moviendo = True
        # Solo se mueve el recuadro; el texto cambia de lugar en el PDF al soltar.
        self.canvas.move("seleccion", dx - self._previo[0], dy - self._previo[1])
        self._previo = (dx, dy)

    def _al_soltar(self, _evento) -> None:
        if self._inicio is None:
            return
        movio, (dx, dy) = self._moviendo, self._previo
        self._inicio, self._previo, self._moviendo = None, (0.0, 0.0), False
        if not movio or self.objeto is None:
            return

        k = self._escala()
        nuevo = self._mover(self.indice, self.objeto, dx / k, dy / k)
        if nuevo is not None:
            self.objeto = nuevo
        self.redibujar()  # si falló, el recuadro vuelve a donde estaba el objeto

    # ------------------------------------------------------------ teclado

    def _al_tecla_borrar(self, _evento) -> None:
        if not self.activa or self.objeto is None:
            return
        if self._borrar(self.indice, self.objeto):
            self.deseleccionar()
