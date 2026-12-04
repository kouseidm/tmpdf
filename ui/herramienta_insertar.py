"""Herramienta para colocar una imagen arrastrando sobre la página.

Un clic la pone en tamaño normal; arrastrar define su tamaño.
"""
UMBRAL = 4  # píxeles: menos que esto es un clic


class HerramientaInsertar:
    def __init__(self, canvas, ubicar, origen, tamano, obtener_escala, al_soltar) -> None:
        """
        al_soltar: (indice, rect_en_puntos). Si fue un clic, el rect mide cero.
        El resto de funciones son las mismas que usan las otras herramientas.
        """
        self.canvas = canvas
        self._ubicar = ubicar
        self._origen = origen
        self._tamano = tamano
        self._escala = obtener_escala
        self._al_soltar_zona = al_soltar

        self.activa = False
        self._inicio = None
        self._fin = None
        self._indice = None

        canvas.bind("<ButtonPress-1>", self._al_presionar, add="+")
        canvas.bind("<B1-Motion>", self._al_arrastrar, add="+")
        canvas.bind("<ButtonRelease-1>", self._al_soltar, add="+")

    def activar(self) -> None:
        self.activa = True
        self.canvas.configure(cursor="crosshair")

    def desactivar(self) -> None:
        self.cancelar()
        self.activa = False
        self.canvas.configure(cursor="")

    def cancelar(self) -> None:
        self._inicio = None
        self.canvas.delete("borrador")

    def _al_presionar(self, evento) -> None:
        if not self.activa:
            return
        self.cancelar()
        x, y = self.canvas.canvasx(evento.x), self.canvas.canvasy(evento.y)
        ubicacion = self._ubicar(x, y)
        if ubicacion is None:  # clic fuera de las páginas
            return
        self._indice = ubicacion[0]
        self._inicio = self._fin = (x, y)

    def _punto(self, evento):
        """Posición del mouse sin salirse de la página donde empezó."""
        x, y = self.canvas.canvasx(evento.x), self.canvas.canvasy(evento.y)
        x0, y0 = self._origen(self._indice)
        ancho, alto = self._tamano(self._indice)
        return min(max(x, x0), x0 + ancho), min(max(y, y0), y0 + alto)

    def _al_arrastrar(self, evento) -> None:
        if not self.activa or self._inicio is None:
            return
        self._fin = self._punto(evento)
        self.canvas.delete("borrador")
        self.canvas.create_rectangle(
            *self._inicio, *self._fin, outline="#475569", dash=(4, 3), width=2, tags="borrador"
        )

    def _al_soltar(self, _evento) -> None:
        if not self.activa or self._inicio is None:
            return
        (ax, ay), (bx, by), indice = self._inicio, self._fin, self._indice
        self.cancelar()
        clic = abs(bx - ax) < UMBRAL or abs(by - ay) < UMBRAL
        if clic:
            bx, by = ax, ay
        k = self._escala()
        x0, y0 = self._origen(indice)
        rect = (
            (min(ax, bx) - x0) / k, (min(ay, by) - y0) / k,
            (max(ax, bx) - x0) / k, (max(ay, by) - y0) / k,
        )
        self._al_soltar_zona(indice, rect)
