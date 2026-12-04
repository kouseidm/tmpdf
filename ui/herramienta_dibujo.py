"""Herramienta de dibujo del visor: arrastrar el mouse para trazar o crear una figura.

Mientras se arrastra se ve un borrador sobre el canvas; al soltar se coloca en el PDF.
Esc cancela el trazo. No dibuja páginas ni habla con el PDF: el visor le pasa las funciones.
"""
import math

MINIMO = 4        # píxeles: menos que esto es un clic suelto y no dibuja nada
PASO_MINIMO = 2   # píxeles entre dos puntos guardados de un trazo a mano


def _hex(rgb) -> str:
    return "#%02X%02X%02X" % tuple(round(c * 255) for c in rgb)


class HerramientaDibujo:
    def __init__(self, canvas, ubicar, origen, tamano, obtener_escala, obtener_estilo, al_dibujar) -> None:
        """
        canvas:         el Canvas donde se ven las páginas.
        ubicar:         (x, y, indice=None) -> (indice, x_local, y_local) o None.
        origen:         (indice) -> (x, y) de la esquina de esa página en el canvas.
        tamano:         (indice) -> (ancho, alto) de esa página en píxeles.
        obtener_escala: () -> píxeles por punto con el zoom actual.
        obtener_estilo: () -> EstiloTrazo del tipo elegido.
        al_dibujar:     (indice, tipo, puntos_en_pt, estilo) que coloca el dibujo en el PDF.
        """
        self.canvas = canvas
        self._ubicar = ubicar
        self._origen = origen
        self._tamano = tamano
        self._escala = obtener_escala
        self._obtener_estilo = obtener_estilo
        self._al_dibujar = al_dibujar

        self.activa = False
        self.tipo = "lapiz"
        self._puntos = []     # puntos del canvas del trazo en curso
        self._indice = None   # página donde empezó
        self._limites = None  # (x0, y0, x1, y1) de esa página en el canvas
        self._estilo = None

        # add="+" para no quitarle sus eventos al visor ni a las otras herramientas
        canvas.bind("<ButtonPress-1>", self._al_presionar, add="+")
        canvas.bind("<B1-Motion>", self._al_arrastrar, add="+")
        canvas.bind("<ButtonRelease-1>", self._al_soltar, add="+")

    # ---------------------------------------------------------- control

    def activar(self) -> None:
        self.activa = True
        self.canvas.configure(cursor="crosshair")

    def desactivar(self) -> None:
        self.cancelar()
        self.activa = False
        self.canvas.configure(cursor="")

    def cancelar(self) -> None:
        """Descarta el trazo en curso."""
        self._puntos = []
        self.canvas.delete("borrador")

    # ------------------------------------------------------------ mouse

    def _punto(self, evento):
        """Posición del mouse en el canvas, sin salirse de la página donde empezó."""
        x, y = self.canvas.canvasx(evento.x), self.canvas.canvasy(evento.y)
        x0, y0, x1, y1 = self._limites
        return min(max(x, x0), x1), min(max(y, y0), y1)

    def _al_presionar(self, evento) -> None:
        if not self.activa:
            return
        self.cancelar()
        x, y = self.canvas.canvasx(evento.x), self.canvas.canvasy(evento.y)
        ubicacion = self._ubicar(x, y)
        if ubicacion is None:  # clic fuera de las páginas
            return
        self._indice = ubicacion[0]
        x0, y0 = self._origen(self._indice)
        ancho, alto = self._tamano(self._indice)
        self._limites = (x0, y0, x0 + ancho, y0 + alto)
        self._estilo = self._obtener_estilo()
        self._puntos = [(x, y)]

    def _al_arrastrar(self, evento) -> None:
        if not self.activa or not self._puntos:
            return
        x, y = self._punto(evento)
        if self.tipo in ("lapiz", "marcador"):
            ax, ay = self._puntos[-1]
            if math.hypot(x - ax, y - ay) < PASO_MINIMO:
                return
            self._puntos.append((x, y))
        else:
            self._puntos = [self._puntos[0], (x, y)]
        self._dibujar_borrador()

    def _dibujar_borrador(self) -> None:
        self.canvas.delete("borrador")
        color = _hex(self._estilo.color)
        grosor = max(1, round(self._estilo.grosor * self._escala()))
        plano = [n for punto in self._puntos for n in punto]
        if self.tipo == "rectangulo":
            self.canvas.create_rectangle(*plano, outline=color, width=grosor, tags="borrador")
            return
        if self.tipo == "circulo":
            self.canvas.create_oval(*plano, outline=color, width=grosor, tags="borrador")
            return
        if self.tipo == "triangulo":
            x0, y0 = self._puntos[0]
            x1, y1 = self._puntos[1]
            # El vértice superior se mantiene centrado sobre el área arrastrada.
            puntos = (round((x0 + x1) / 2), y0, x1, y1, x0, y1)
            self.canvas.create_polygon(
                *puntos, outline=color, width=grosor, fill="", joinstyle="round",
                tags="borrador",
            )
            return
        extra = {}
        if self.tipo == "flecha":
            extra = dict(arrow="last", arrowshape=(grosor * 4, grosor * 5, grosor * 2))
        elif self.tipo == "marcador":
            extra = dict(stipple="gray50")  # imita la transparencia
        self.canvas.create_line(
            *plano, fill=color, width=grosor, capstyle="round", joinstyle="round",
            tags="borrador", **extra,
        )

    def _al_soltar(self, _evento) -> None:
        if not self.activa or not self._puntos:
            return
        puntos, indice = self._puntos, self._indice
        self.cancelar()
        ax, ay = puntos[0]
        if max(math.hypot(x - ax, y - ay) for x, y in puntos) < MINIMO:
            return

        k = self._escala()
        x0, y0 = self._origen(indice)
        en_puntos = [((x - x0) / k, (y - y0) / k) for x, y in puntos]
        self._al_dibujar(indice, self.tipo, en_puntos, self._estilo)
