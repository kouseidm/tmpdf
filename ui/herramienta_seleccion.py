"""Herramienta de selección del visor.

- Clic: selecciona un objeto (texto, resaltado, subrayado o tachado).
- Arrastrar un texto: lo mueve (al soltar se coloca en el PDF).
- Doble clic en un texto: lo edita.
- Imagen o recuadro blanco: arrastrar una esquina cambia su tamaño.
- Imagen: el botón redondo (o la tecla R) la gira 90°.
- Supr o Retroceso: borra el objeto seleccionado.

No dibuja páginas ni habla con el PDF: el visor le pasa las funciones.
"""
from ui import tema
from ui.fuentes import FAMILIA

UMBRAL_ARRASTRE = 4  # píxeles que hay que mover el mouse para que cuente como arrastre
TIEMPO_DOBLE_CLIC = 400  # milisegundos entre dos clics para que cuenten como doble clic
RELLENO = 3          # píxeles de aire entre el objeto y su recuadro de selección
TIRADOR = 5          # medio lado de los cuadraditos de las esquinas, en píxeles
RADIO_GIRO = 11      # radio del botón de rotar
LADO_MINIMO = 10     # puntos: no se puede achicar más


class HerramientaSeleccion:
    def __init__(self, canvas, ubicar, origen, obtener_escala, buscar, mover, borrar, editar, al_cambiar,
                 redimensionar, rotar, tamano) -> None:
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
        redimensionar:  (indice, objeto, rect_pts) -> ObjetoPDF nuevo, o None si falló.
        rotar:          (indice, objeto) -> ObjetoPDF nuevo, o None si falló.
        tamano:         (indice) -> (ancho, alto) de la página en píxeles.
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
        self._redimensionar = redimensionar
        self._rotar = rotar
        self._tamano = tamano
        self._esquina = None      # (x_fija, y_fija, sentido_x, sentido_y) en puntos al redimensionar
        self._rect_nuevo = None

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
        canvas.bind("<Motion>", self._al_pasar, add="+")
        canvas.bind("<Key-r>", self._al_girar, add="+")
        canvas.bind("<Key-R>", self._al_girar, add="+")

    # ---------------------------------------------------------- control

    def activar(self) -> None:
        self.activa = True
        self.canvas.configure(cursor="")

    def desactivar(self) -> None:
        self.activa = False
        self._inicio = None
        self._moviendo = False
        self._esquina = None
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
        self._dibujar_marco(self.objeto.rect)

    def _en_canvas(self, rect):
        """Rectángulo en puntos de la página -> coordenadas del canvas, con el relleno."""
        k = self._escala()
        x0, y0 = self._origen(self.indice)
        a, b, c, d = rect
        return (x0 + a * k - RELLENO, y0 + b * k - RELLENO,
                x0 + c * k + RELLENO, y0 + d * k + RELLENO)

    def _esquinas(self, rect):
        """[(x, y, sentido_x, sentido_y)] de las cuatro esquinas en el canvas."""
        x0, y0, x1, y1 = self._en_canvas(rect)
        return [(x0, y0, -1, -1), (x1, y0, 1, -1), (x0, y1, -1, 1), (x1, y1, 1, 1)]

    def _centro_giro(self, rect):
        x0, y0, x1, y1 = self._en_canvas(rect)
        y = y0 - RADIO_GIRO - 8
        if y - RADIO_GIRO < self.canvas.canvasy(0):  # arriba no hay sitio: va debajo
            y = y1 + RADIO_GIRO + 8
        return (x0 + x1) / 2, y

    def _dibujar_marco(self, rect) -> None:
        self.canvas.delete("seleccion")
        self.canvas.create_rectangle(
            *self._en_canvas(rect), outline=tema.ACENTO, width=2, dash=(5, 3), tags="seleccion",
        )
        if self.objeto.redimensionable:
            for x, y, _sx, _sy in self._esquinas(rect):
                self.canvas.create_rectangle(
                    x - TIRADOR, y - TIRADOR, x + TIRADOR, y + TIRADOR,
                    fill="white", outline=tema.ACENTO, width=2, tags="seleccion",
                )
        if self.objeto.tipo == "imagen":
            x, y = self._centro_giro(rect)
            self.canvas.create_oval(
                x - RADIO_GIRO, y - RADIO_GIRO, x + RADIO_GIRO, y + RADIO_GIRO,
                fill="white", outline=tema.ACENTO, width=2, tags="seleccion",
            )
            self.canvas.create_text(
                x, y, text="↻", fill=tema.ACENTO, font=(FAMILIA, -15, "bold"),
                tags="seleccion",
            )
        self.canvas.tag_raise("seleccion")

    # ------------------------------------------------- tamaño y rotación

    def _zona(self, x, y):
        """Qué control de la selección hay en (x, y): "giro", una esquina o None."""
        if self.objeto is None:
            return None
        if self.objeto.tipo == "imagen":
            cx, cy = self._centro_giro(self.objeto.rect)
            if (x - cx) ** 2 + (y - cy) ** 2 <= RADIO_GIRO ** 2:
                return "giro"
        if self.objeto.redimensionable:
            for ex, ey, sx, sy in self._esquinas(self.objeto.rect):
                if abs(x - ex) <= TIRADOR + 3 and abs(y - ey) <= TIRADOR + 3:
                    return sx, sy
        return None

    def _al_pasar(self, evento) -> None:
        """Cambia el cursor al pasar sobre los controles."""
        if not self.activa:
            return
        zona = self._zona(*self._punto(evento))
        self.canvas.configure(cursor="hand2" if zona == "giro" else "sizing" if zona else "")

    def _al_girar(self, _evento=None) -> None:
        if not self.activa or self.objeto is None or self.objeto.tipo != "imagen":
            return
        nuevo = self._rotar(self.indice, self.objeto)
        if nuevo is not None:
            self.objeto = nuevo
        self.redibujar()

    def _calcular_rect(self, x, y):
        """Rectángulo (puntos) al arrastrar la esquina hasta (x, y) del canvas."""
        k = self._escala()
        x0, y0 = self._origen(self.indice)
        px, py = (x - x0) / k, (y - y0) / k
        ancho_pag, alto_pag = (n / k for n in self._tamano(self.indice))
        fx, fy, sx, sy = self._esquina  # la esquina opuesta no se mueve
        max_ancho = ancho_pag - fx if sx > 0 else fx
        max_alto = alto_pag - fy if sy > 0 else fy
        ancho = max(LADO_MINIMO, (px - fx) * sx)
        alto = max(LADO_MINIMO, (py - fy) * sy)

        if self.objeto.tipo == "imagen":  # conserva la proporción para no deformarla
            a, b, c, d = self.objeto.rect
            factor = max(ancho / (c - a), alto / (d - b))
            factor = min(factor, max_ancho / (c - a), max_alto / (d - b))
            ancho, alto = (c - a) * factor, (d - b) * factor
        else:
            ancho, alto = min(ancho, max_ancho), min(alto, max_alto)

        otro_x, otro_y = fx + ancho * sx, fy + alto * sy
        return min(fx, otro_x), min(fy, otro_y), max(fx, otro_x), max(fy, otro_y)

    # ------------------------------------------------------------ mouse

    def _punto(self, evento):
        return self.canvas.canvasx(evento.x), self.canvas.canvasy(evento.y)

    def _al_presionar(self, evento) -> None:
        if not self.activa:
            return
        x, y = self._punto(evento)
        self._inicio, self._previo, self._moviendo = None, (0.0, 0.0), False
        self._esquina, self._rect_nuevo = None, None
        self.canvas.focus_set()

        # Primero los controles del objeto ya seleccionado (pueden salirse de la página).
        zona = self._zona(x, y)
        if zona == "giro":
            self._al_girar()
            return
        if zona is not None:
            sx, sy = zona
            a, b, c, d = self.objeto.rect
            self._esquina = (a if sx > 0 else c, b if sy > 0 else d, sx, sy)
            return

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
        if not self.activa:
            return
        if self._esquina is not None and self.objeto is not None:
            self._rect_nuevo = self._calcular_rect(*self._punto(evento))
            self._dibujar_marco(self._rect_nuevo)  # el PDF cambia al soltar
            return
        if self._inicio is None:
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
        if self._esquina is not None:
            rect, self._esquina, self._rect_nuevo = self._rect_nuevo, None, None
            if rect is not None and self.objeto is not None:
                nuevo = self._redimensionar(self.indice, self.objeto, rect)
                if nuevo is not None:
                    self.objeto = nuevo
                self.redibujar()
            return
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
