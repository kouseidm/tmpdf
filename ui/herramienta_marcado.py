"""Herramienta de marcado del visor: arrastrar el mouse para resaltar, subrayar o tachar.

No dibuja páginas ni maneja el zoom: el visor le pasa tres funciones.
"""
from tkinter import messagebox

# Color del recuadro punteado mientras se arrastra
COLOR_RECUADRO = {"resaltar": "#D4A900", "subrayar": "#CC2222", "tachar": "#2266CC"}


class HerramientaMarcado:
    def __init__(self, canvas, ubicar, obtener_escala, al_marcar) -> None:
        """
        canvas:         el Canvas donde se ven las páginas.
        ubicar:         (x, y, indice=None) -> (indice, x_local, y_local) o None.
                        x, y en coordenadas del canvas; lo local son píxeles
                        dentro de la página dibujada.
        obtener_escala: () -> píxeles por punto con el zoom actual.
        al_marcar:      (indice, tipo, rect_en_puntos, color) -> cantidad de
                        líneas marcadas, o None si hubo un error ya avisado.
        """
        self.canvas = canvas
        self._ubicar = ubicar
        self._escala = obtener_escala
        self._al_marcar = al_marcar

        self.activa = False
        self.tipo = "resaltar"
        self.color = "amarillo"

        self._inicio = None   # (x, y) del canvas donde empezó el arrastre
        self._indice = None   # página donde empezó
        self._recuadro = None

        # add="+" para no quitarle sus eventos al visor
        canvas.bind("<ButtonPress-1>", self._al_presionar, add="+")
        canvas.bind("<B1-Motion>", self._al_arrastrar, add="+")
        canvas.bind("<ButtonRelease-1>", self._al_soltar, add="+")

    # ---------------------------------------------------------- control

    def activar(self, tipo) -> None:
        self.tipo = tipo
        self.activa = True
        self.canvas.configure(cursor="xterm")

    def desactivar(self) -> None:
        self.activa = False
        self._inicio = None
        self._limpiar_recuadro()
        self.canvas.configure(cursor="")

    # ------------------------------------------------------------ mouse

    def _punto(self, evento):
        return self.canvas.canvasx(evento.x), self.canvas.canvasy(evento.y)

    def _al_presionar(self, evento) -> None:
        if not self.activa:
            return
        x, y = self._punto(evento)
        ubicacion = self._ubicar(x, y)
        if ubicacion is None:  # clic fuera de las páginas
            self._inicio = None
            return
        self._inicio, self._indice = (x, y), ubicacion[0]

    def _al_arrastrar(self, evento) -> None:
        if not self.activa or self._inicio is None:
            return
        x, y = self._punto(evento)
        self._limpiar_recuadro()
        self._recuadro = self.canvas.create_rectangle(
            self._inicio[0], self._inicio[1], x, y,
            outline=COLOR_RECUADRO.get(self.tipo, "#2266CC"), dash=(4, 3), width=2,
        )

    def _al_soltar(self, evento) -> None:
        if not self.activa or self._inicio is None:
            return
        x, y = self._punto(evento)
        (x0, y0), indice = self._inicio, self._indice
        self._inicio = None
        self._limpiar_recuadro()

        if abs(x - x0) < 4 and abs(y - y0) < 4:  # clic suelto, no un arrastre
            return

        # Los dos puntos se miden respecto a la página donde empezó el arrastre.
        a = self._ubicar(x0, y0, indice)
        b = self._ubicar(x, y, indice)
        if a is None or b is None:
            return

        # Píxeles -> puntos. Es la página tal como se ve, así que la rotación ya está incluida.
        k = self._escala()
        rect = (
            min(a[1], b[1]) / k, min(a[2], b[2]) / k,
            max(a[1], b[1]) / k, max(a[2], b[2]) / k,
        )
        cantidad = self._al_marcar(indice, self.tipo, rect, self.color)
        if cantidad == 0:
            messagebox.showinfo(
                "TMPDF",
                "No encontré texto en esa zona.\n"
                "Si el PDF es escaneado (una imagen), no se puede marcar.",
                parent=self.canvas.winfo_toplevel(),
            )

    def _limpiar_recuadro(self) -> None:
        if self._recuadro is not None:
            self.canvas.delete(self._recuadro)
            self._recuadro = None
