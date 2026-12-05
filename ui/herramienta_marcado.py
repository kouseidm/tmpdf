"""Herramienta de marcado del visor: seleccionar texto con el mouse para resaltar, subrayar o tachar.

Funciona como un lector de PDF: el cursor se vuelve una "I" al pasar sobre el texto,
se arrastra desde una letra hasta otra y se ve en vivo qué quedará marcado.

No dibuja páginas ni maneja el zoom: el visor le pasa las funciones que necesita.
"""
from core.anotaciones import (
    COLORES, caracter_en, lineas_de_seleccion, posicion_cursor,
)

ETIQUETA_PREVIA = "previa_marcado"


def _hex(rgb) -> str:
    """(0.9, 0.1, 0.1) -> '#e61a1a' (los colores de core van de 0 a 1)."""
    return "#%02x%02x%02x" % tuple(int(round(c * 255)) for c in rgb)


class HerramientaMarcado:
    def __init__(self, canvas, ubicar, origen, obtener_escala, obtener_caracteres, al_marcar) -> None:
        """
        canvas:           el Canvas donde se ven las páginas.
        ubicar:           (x, y, indice=None) -> (indice, x_local, y_local) o None.
                          x, y en coordenadas del canvas; lo local son píxeles
                          dentro de la página dibujada.
        origen:           (indice) -> (x, y) de la esquina de la página en el canvas.
        obtener_escala:   () -> píxeles por punto con el zoom actual.
        obtener_caracteres: (indice) -> lista de letras de esa página
                          (x0, y0, x1, y1, línea, es_espacio) en puntos; [] si no hay texto.
        al_marcar:        (indice, tipo, desde, hasta, color) -> cantidad de
                          líneas marcadas (desde y hasta son números de letra,
                          ambos incluidos), o None si hubo un error ya avisado.
        """
        self.canvas = canvas
        self._ubicar = ubicar
        self._origen = origen
        self._escala = obtener_escala
        self._obtener_caracteres = obtener_caracteres
        self._al_marcar = al_marcar

        self.activa = False
        self.tipo = "resaltar"
        self.color = "amarillo"

        self._letras = {}        # página -> sus letras (se piden una sola vez)
        self._indice = None      # página donde empezó el arrastre
        self._desde = None       # posición del cursor de texto donde empezó el arrastre
        self._origen_px = None   # (x, y) del canvas donde se presionó
        self._rango = None       # (desde, hasta) de posiciones de la selección actual
        self._cursor = ""

        # add="+" para no quitarle sus eventos al visor
        canvas.bind("<ButtonPress-1>", self._al_presionar, add="+")
        canvas.bind("<B1-Motion>", self._al_arrastrar, add="+")
        canvas.bind("<ButtonRelease-1>", self._al_soltar, add="+")
        canvas.bind("<Motion>", self._al_pasar, add="+")

    # ---------------------------------------------------------- control

    def activar(self, tipo) -> None:
        self.tipo = tipo
        self.activa = True
        self.invalidar()
        self._poner_cursor("")

    def desactivar(self) -> None:
        self.activa = False
        self._cancelar()
        self._poner_cursor("")

    def invalidar(self) -> None:
        """Olvida las letras guardadas (el visor lo llama si cambian las páginas)."""
        self._letras.clear()

    # ------------------------------------------------------------ ayudas

    def _poner_cursor(self, cursor) -> None:
        if cursor != self._cursor:
            self._cursor = cursor
            self.canvas.configure(cursor=cursor)

    def _letras_de(self, indice):
        if indice not in self._letras:
            self._letras[indice] = self._obtener_caracteres(indice)
        return self._letras[indice]

    def _punto(self, evento):
        return self.canvas.canvasx(evento.x), self.canvas.canvasy(evento.y)

    def _a_puntos(self, indice, x, y):
        """Punto del canvas -> puntos de la página `indice` (aunque caiga fuera de ella)."""
        local = self._ubicar(x, y, indice)
        if local is None:
            return None
        k = self._escala()
        return local[1] / k, local[2] / k

    def _cancelar(self) -> None:
        self._indice = self._desde = self._origen_px = self._rango = None
        self.canvas.delete(ETIQUETA_PREVIA)

    # ------------------------------------------------------------ mouse

    def _al_pasar(self, evento) -> None:
        """Cursor "I" solo cuando el mouse está sobre el texto."""
        if not self.activa:
            return
        if self._indice is not None:  # arrastrando: se queda la "I"
            self._poner_cursor("xterm")
            return
        x, y = self._punto(evento)
        ubicacion = self._ubicar(x, y)
        if ubicacion is None:
            self._poner_cursor("")
            return
        indice, lx, ly = ubicacion
        k = self._escala()
        sobre_texto = caracter_en(self._letras_de(indice), lx / k, ly / k) is not None
        self._poner_cursor("xterm" if sobre_texto else "")

    def _al_presionar(self, evento) -> None:
        if not self.activa:
            return
        self._cancelar()
        x, y = self._punto(evento)
        ubicacion = self._ubicar(x, y)
        if ubicacion is None:  # clic fuera de las páginas
            return
        indice = ubicacion[0]
        letras = self._letras_de(indice)
        k = self._escala()
        desde = posicion_cursor(letras, ubicacion[1] / k, ubicacion[2] / k)
        if desde is None:  # la página no tiene texto seleccionable
            return
        self._indice, self._desde, self._origen_px = indice, desde, (x, y)

    def _al_arrastrar(self, evento) -> None:
        if not self.activa or self._indice is None:
            return
        x, y = self._punto(evento)
        punto = self._a_puntos(self._indice, x, y)
        if punto is None:
            return
        letras = self._letras_de(self._indice)
        hasta = posicion_cursor(letras, *punto)
        if hasta is None:
            return
        # Dos posiciones del cursor encierran las letras que hay entre ellas;
        # si son la misma posición no hay nada seleccionado.
        rango = (min(self._desde, hasta), max(self._desde, hasta) - 1)
        if rango == self._rango:  # nada cambió: no hace falta redibujar
            return
        self._rango = rango
        self.canvas.delete(ETIQUETA_PREVIA)
        if rango[0] <= rango[1]:
            self._dibujar_previa(letras, rango)

    def _al_soltar(self, evento) -> None:
        if not self.activa or self._indice is None:
            return
        x, y = self._punto(evento)
        indice, rango, (x0, y0) = self._indice, self._rango, self._origen_px
        self._cancelar()

        if abs(x - x0) < 4 and abs(y - y0) < 4:  # clic suelto, no un arrastre
            return
        if rango is None or rango[0] > rango[1]:  # no quedó ninguna letra seleccionada
            return
        self._al_marcar(indice, self.tipo, rango[0], rango[1], self.color)

    # ----------------------------------------------------- vista previa

    def _dibujar_previa(self, letras, rango) -> None:
        """Muestra en vivo cómo quedará el marcado (sin tocar el PDF)."""
        self.canvas.delete(ETIQUETA_PREVIA)
        k = self._escala()
        ox, oy = self._origen(self._indice)
        color = _hex(COLORES.get(self.color, COLORES["amarillo"]))
        for x0, y0, x1, y1 in lineas_de_seleccion(letras, *rango):
            ax, ay, bx, by = ox + x0 * k, oy + y0 * k, ox + x1 * k, oy + y1 * k
            if self.tipo == "resaltar":
                # tkinter no tiene transparencia: el punteado deja ver el texto
                self.canvas.create_rectangle(
                    ax, ay, bx, by, fill=color, outline="", stipple="gray50", tags=ETIQUETA_PREVIA,
                )
            else:
                # subrayar: línea al pie de la letra; tachar: línea por la mitad
                linea_y = by - (by - ay) * 0.12 if self.tipo == "subrayar" else (ay + by) / 2
                self.canvas.create_line(
                    ax, linea_y, bx, linea_y, fill=color, width=2, tags=ETIQUETA_PREVIA,
                )
