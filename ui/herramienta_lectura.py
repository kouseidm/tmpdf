from core.anotaciones import caracter_en, lineas_de_seleccion, posicion_cursor
from core.enlaces import enlace_en

ETIQUETA = "seleccion_lectura"
COLOR = "#3390ff"
UMBRAL_ARRASTRE = 4


class HerramientaLectura:
    def __init__(
        self, canvas, ubicar, origen, obtener_escala, obtener_caracteres, obtener_texto, al_error,
        obtener_enlaces, abrir_enlace,
    ) -> None:
        self.canvas = canvas
        self._ubicar = ubicar
        self._origen = origen
        self._escala = obtener_escala
        self._obtener_caracteres = obtener_caracteres
        self._obtener_texto = obtener_texto
        self._al_error = al_error
        self._obtener_enlaces = obtener_enlaces
        self._abrir_enlace = abrir_enlace

        self.activa = False
        self._letras = {}
        self._enlaces = {}
        self._enlace_inicial = None
        self._cursor = ""
        self._indice = None
        self._desde = None
        self._inicio = None
        self._arrastrando = False
        self._rango = None
        self._seleccion = None

        canvas.bind("<ButtonPress-1>", self._al_presionar, add="+")
        canvas.bind("<B1-Motion>", self._al_arrastrar, add="+")
        canvas.bind("<ButtonRelease-1>", self._al_soltar, add="+")
        canvas.bind("<Motion>", self._al_pasar, add="+")
        canvas.bind("<Control-c>", self._al_copiar, add="+")
        canvas.bind("<Control-C>", self._al_copiar, add="+")

    def activar(self) -> None:
        self.activa = True

    def desactivar(self) -> None:
        self.activa = False
        self.limpiar()
        self._poner_cursor("")

    def invalidar(self) -> None:
        self._letras.clear()
        self._enlaces.clear()
        self.limpiar()

    def limpiar(self) -> None:
        self._indice = self._desde = self._inicio = self._rango = self._seleccion = None
        self._enlace_inicial = None
        self._arrastrando = False
        self.canvas.delete(ETIQUETA)

    def redibujar(self) -> None:
        if self._seleccion is None:
            return
        indice, rango = self._seleccion
        try:
            self._pintar(indice, rango)
        except IndexError:
            self.limpiar()

    def _poner_cursor(self, cursor) -> None:
        if cursor != self._cursor:
            self._cursor = cursor
            self.canvas.configure(cursor=cursor)

    def _letras_de(self, indice):
        if indice not in self._letras:
            self._letras[indice] = self._obtener_caracteres(indice)
        return self._letras[indice]

    def _enlaces_de(self, indice):
        if indice not in self._enlaces:
            self._enlaces[indice] = self._obtener_enlaces(indice)
        return self._enlaces[indice]

    def _enlace_bajo(self, indice, lx, ly):
        k = self._escala()
        return enlace_en(self._enlaces_de(indice), lx / k, ly / k)

    def _punto(self, evento):
        return self.canvas.canvasx(evento.x), self.canvas.canvasy(evento.y)

    def _a_puntos(self, indice, x, y):
        local = self._ubicar(x, y, indice)
        if local is None:
            return None
        k = self._escala()
        return local[1] / k, local[2] / k

    def _pintar(self, indice, rango) -> None:
        self.canvas.delete(ETIQUETA)
        if rango[0] > rango[1]:
            return
        k = self._escala()
        ox, oy = self._origen(indice)
        for x0, y0, x1, y1 in lineas_de_seleccion(self._letras_de(indice), *rango):
            self.canvas.create_rectangle(
                ox + x0 * k, oy + y0 * k, ox + x1 * k, oy + y1 * k,
                fill=COLOR, outline="", stipple="gray50", tags=ETIQUETA,
            )

    def _al_pasar(self, evento) -> None:
        if not self.activa:
            return
        if self._arrastrando:
            self._poner_cursor("xterm")
            return
        x, y = self._punto(evento)
        ubicacion = self._ubicar(x, y)
        if ubicacion is None:
            self._poner_cursor("")
            return
        indice, lx, ly = ubicacion
        if self._enlace_bajo(indice, lx, ly) is not None:
            self._poner_cursor("hand2")
            return
        k = self._escala()
        sobre_texto = caracter_en(self._letras_de(indice), lx / k, ly / k) is not None
        self._poner_cursor("xterm" if sobre_texto else "")

    def _al_presionar(self, evento) -> None:
        if not self.activa:
            return
        self.limpiar()
        x, y = self._punto(evento)
        ubicacion = self._ubicar(x, y)
        if ubicacion is None:
            return
        indice, lx, ly = ubicacion
        k = self._escala()
        self._indice = indice
        self._inicio = (x, y)
        self._desde = posicion_cursor(self._letras_de(indice), lx / k, ly / k)
        self._enlace_inicial = self._enlace_bajo(indice, lx, ly)

    def _al_arrastrar(self, evento) -> None:
        if not self.activa or self._inicio is None:
            return
        x, y = self._punto(evento)
        if not self._arrastrando:
            x0, y0 = self._inicio
            if abs(x - x0) < UMBRAL_ARRASTRE and abs(y - y0) < UMBRAL_ARRASTRE:
                return
            self._arrastrando = True
        if self._desde is None:
            return
        punto = self._a_puntos(self._indice, x, y)
        if punto is None:
            return
        hasta = posicion_cursor(self._letras_de(self._indice), *punto)
        if hasta is None:
            return
        rango = (min(self._desde, hasta), max(self._desde, hasta) - 1)
        if rango == self._rango:
            return
        self._rango = rango
        self._pintar(self._indice, rango)

    def _al_soltar(self, evento) -> None:
        if not self.activa or self._inicio is None:
            return
        indice, rango, arrastro = self._indice, self._rango, self._arrastrando
        enlace = self._enlace_inicial
        self._inicio = None
        self._arrastrando = False
        self._enlace_inicial = None
        if arrastro and rango is not None and rango[0] <= rango[1]:
            self._seleccion = (indice, rango)
            return
        self.limpiar()
        if enlace is None or arrastro:
            return
        x, y = self._punto(evento)
        ubicacion = self._ubicar(x, y, indice)
        if ubicacion is not None and self._enlace_bajo(indice, ubicacion[1], ubicacion[2]) == enlace:
            self._abrir_enlace(enlace)

    def _al_copiar(self, _evento=None):
        if not self.activa or self._seleccion is None:
            return None
        indice, (desde, hasta) = self._seleccion
        try:
            texto = self._obtener_texto(indice, desde, hasta)
            if texto:
                self.canvas.clipboard_clear()
                self.canvas.clipboard_append(texto)
        except Exception as error:
            self._al_error(error)
        return "break"
