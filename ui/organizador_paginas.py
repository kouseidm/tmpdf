"""Organizador de páginas: todas las páginas del PDF en una cuadrícula.

Desde aquí se puede:
- Arrastrar una página para cambiarla de lugar.
- Pasar el mouse sobre una página para ver sus 3 botones: ampliar (lupa),
  girar y eliminar.
- Pasar el mouse entre dos páginas para ver el botón «+» y agregar una
  página en blanco justo ahí.

Este archivo solo dibuja y avisa lo que el usuario quiere hacer. Los cambios
reales los hace el documento (core/), a través de las funciones que recibe.
Solo se dibujan las miniaturas visibles, así que aguanta PDF grandes.
"""
import math
import tkinter as tk
from collections import OrderedDict

import customtkinter as ctk
from PIL import Image, ImageTk

from ui import graficos, tema
from ui.fuentes import FAMILIA

# ---- medidas (en píxeles) ----
ANCHO = 190          # ancho de cada tarjeta
ALTO = 252           # alto de cada tarjeta (miniatura + número)
RELLENO = 14         # espacio entre el borde de la tarjeta y la miniatura
ALTO_NUMERO = 26     # franja de abajo donde va el número de página
SEP_X = 44           # hueco entre tarjetas (aquí aparece el botón «+»)
SEP_Y = 28           # espacio entre filas
MARGEN = 44          # espacio alrededor de la cuadrícula
BOTON = 30           # diámetro de los botones redondos de la tarjeta
BOTON_MAS = 38       # diámetro del botón «+»
UMBRAL = 6           # píxeles para que cuente como arrastre
BORDE_SCROLL = 40    # cerca del borde, la cuadrícula se desplaza sola al arrastrar
RESERVA_MAX = 160    # miniaturas que se guardan en memoria

TOPE_AMPLIAR = 3.0   # zoom máximo de la ventana de ampliar

# (clave, icono, ayuda) en el orden en que se ven, de izquierda a derecha
BOTONES = (
    ("ampliar", "lupa", "Ampliar"),
    ("girar", "rotar", "Girar a la derecha"),
    ("eliminar", "papelera", "Eliminar página"),
)


class CuadriculaPaginas(tk.Canvas):
    """La cuadrícula de tarjetas. No modifica el PDF: solo llama a `acciones`."""

    def __init__(self, master, documento, acciones) -> None:
        """
        documento: DocumentoPDF abierto (se usa para leer tamaños y dibujar miniaturas).
        acciones:  diccionario de funciones:
            ampliar(i), girar(i), eliminar(i), mover(i, hueco), agregar(hueco), volver()
        """
        super().__init__(
            master,
            bg=tema.FONDO_VISOR,
            highlightthickness=0,
            bd=0,
            yscrollincrement=40,
            takefocus=1,
        )
        self.documento = documento
        self._acciones = acciones

        self.seleccion = None      # índice de la página resaltada (o None)
        self._pos = []             # esquina superior izquierda de cada tarjeta
        self._mini = []            # (ancho, alto, escala) de cada miniatura
        self._columnas = 1
        self._filas = 1
        self._alto_total = 1
        self._cache = OrderedDict()   # índice -> foto (hay que guardarlas o Tk las borra)
        self._foto_item = {}          # índice -> id de la imagen en el lienzo
        self._iconos = {}

        self._estado = (None, None, None, False)  # (tarjeta, botón, hueco, sobre el «+»)
        self._pulsado = None
        self._origen = (0, 0)
        self._arrastrando = False
        self._arrastrada = None
        self._ultimo_y = 0
        self._ultimo_x = 0
        self._hueco_destino = None

        self._trabajos = {}

        self.bind("<Configure>", self._al_configurar)
        self.bind("<Motion>", self._al_mover_mouse)
        self.bind("<Leave>", self._al_salir_mouse)
        self.bind("<ButtonPress-1>", self._al_presionar)
        self.bind("<B1-Motion>", self._al_arrastrar)
        self.bind("<ButtonRelease-1>", self._al_soltar)
        self.bind("<Double-Button-1>", self._al_doble_clic)
        self.bind("<MouseWheel>", self._rueda)
        self.bind("<Button-4>", self._rueda)
        self.bind("<Button-5>", self._rueda)
        self.bind("<Escape>", lambda _e: self._acciones["volver"]())
        self.bind("<Delete>", self._tecla_suprimir)

    # ------------------------------------------------------------ conexión

    def conectar_barra(self, barra) -> None:
        barra.configure(command=self.yview)
        self.configure(yscrollcommand=lambda a, b: (barra.set(a, b), self._programar_render()))

    def _rueda(self, evento):
        if evento.num == 4:
            delta = 120
        elif evento.num == 5:
            delta = -120
        else:
            delta = evento.delta
        self._acum_rueda = getattr(self, "_acum_rueda", 0) + delta
        pasos = int(self._acum_rueda / 40)
        if pasos:
            self._acum_rueda -= pasos * 40
            self.yview_scroll(-pasos, "units")
        return "break"

    def _tecla_suprimir(self, _evento=None) -> None:
        if self.seleccion is not None and self.documento.total_paginas > 1:
            self._acciones["eliminar"](self.seleccion)

    def _programar(self, clave, ms, funcion) -> None:
        """Ejecuta `funcion` dentro de `ms` milisegundos; si ya había una pendiente, la reemplaza."""
        previo = self._trabajos.pop(clave, None)
        if previo is not None:
            try:
                self.after_cancel(previo)
            except tk.TclError:
                pass
        self._trabajos[clave] = self.after(ms, funcion)

    # --------------------------------------------------------------- diseño

    def _al_configurar(self, _evento) -> None:
        self._programar("distribuir", 60, self._redistribuir)

    def _redistribuir(self) -> None:
        self._trabajos.pop("distribuir", None)
        fraccion = self.yview()[0]
        self.distribuir()
        self.yview_moveto(fraccion)

    def total(self) -> int:
        return self.documento.total_paginas

    def distribuir(self) -> None:
        """Calcula dónde va cada tarjeta y las dibuja (las miniaturas llegan después)."""
        ancho = self.winfo_width()
        if ancho < 120:
            return  # la ventana aún no tiene tamaño
        n = self.total()
        columnas = max(1, (ancho - 2 * MARGEN + SEP_X) // (ANCHO + SEP_X))
        self._columnas = columnas
        self._filas = max(1, -(-n // columnas))
        self._alto_total = 2 * MARGEN + self._filas * ALTO + (self._filas - 1) * SEP_Y

        self.delete("all")
        self._foto_item.clear()
        self._pos = []
        self._mini = []
        self._estado = (None, None, None, False)

        caja_ancho = ANCHO - 2 * RELLENO
        caja_alto = ALTO - ALTO_NUMERO - 2 * RELLENO
        for i in range(n):
            fila, col = divmod(i, columnas)
            en_fila = min(columnas, n - fila * columnas)
            ancho_fila = en_fila * ANCHO + (en_fila - 1) * SEP_X
            x0 = max(MARGEN, (ancho - ancho_fila) // 2)  # cada fila queda centrada
            x = x0 + col * (ANCHO + SEP_X)
            y = MARGEN + fila * (ALTO + SEP_Y)
            self._pos.append((x, y))

            w, h = self.documento.tamano_pagina(i)
            escala = min(caja_ancho / w, caja_alto / h)
            tw, th = max(1, round(w * escala)), max(1, round(h * escala))
            self._mini.append((tw, th, escala))

            self._rect_redondeado(
                x, y, x + ANCHO, y + ALTO, 12, tags=("tarjeta", f"tarjeta{i}"),
            )
            cx = x + ANCHO / 2
            cy = y + RELLENO + caja_alto / 2
            self.create_rectangle(
                cx - tw / 2, cy - th / 2, cx + tw / 2, cy + th / 2,
                fill="#FFFFFF", outline=tema.BORDE_PAGINA, tags=("hueco_foto", f"marco{i}"),
            )
            self.create_text(
                cx, y + ALTO - ALTO_NUMERO / 2 - 2, text=str(i + 1),
                fill=tema.TEXTO_SUAVE, font=(FAMILIA, 10), tags=(f"numero{i}",),
            )
            if i in self._cache:
                self._crear_item_foto(i)
            self._pintar_borde(i)

        self.configure(scrollregion=(0, 0, ancho, self._alto_total))
        self._programar_render()

    def _rect_redondeado(self, x0, y0, x1, y1, r, **extra) -> int:
        puntos = [
            x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1,
            x1 - r, y1, x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0,
        ]
        return self.create_polygon(puntos, smooth=True, **extra)

    def _pintar_borde(self, i) -> None:
        """Color del borde y del fondo de la tarjeta según esté normal, bajo el mouse o resaltada."""
        if i >= len(self._pos):
            return
        if i == self.seleccion:
            fondo, borde, grosor = tema.ACENTO_SUAVE, tema.ACENTO, 3
        elif i == self._estado[0] or i == self._arrastrada:
            fondo, borde, grosor = "#FFFFFF", tema.ACENTO, 2
        else:
            fondo, borde, grosor = "#FFFFFF", tema.BORDE_PAGINA, 1
        self.itemconfigure(f"tarjeta{i}", fill=fondo, outline=borde, width=grosor)

    # ------------------------------------------------------- selección / scroll

    def seleccionar(self, indice) -> None:
        anterior = self.seleccion
        self.seleccion = indice
        for i in (anterior, indice):
            if i is not None:
                self._pintar_borde(i)

    def asegurar_visible(self, i) -> None:
        if not 0 <= i < len(self._pos):
            return
        y = self._pos[i][1]
        arriba = self.canvasy(0)
        alto = self.winfo_height()
        if y - SEP_Y < arriba:
            self.yview_moveto(max(0, (y - MARGEN) / self._alto_total))
        elif y + ALTO + SEP_Y > arriba + alto:
            self.yview_moveto(max(0, (y + ALTO + MARGEN - alto) / self._alto_total))
        self._programar_render()

    def recargar(self, destacar=None) -> None:
        """El documento cambió (páginas nuevas, otro orden, giradas...): se dibuja todo otra vez."""
        self._cancelar_arrastre()
        self._cache.clear()
        self.seleccion = destacar if destacar is not None and destacar < self.total() else None
        fraccion = self.yview()[0]
        self.distribuir()
        self.yview_moveto(fraccion)
        if self.seleccion is not None:
            self.asegurar_visible(self.seleccion)

    # ----------------------------------------------------------- miniaturas

    def _programar_render(self) -> None:
        if "render" not in self._trabajos:
            self._trabajos["render"] = self.after(5, self._dibujar_siguiente)

    def _visibles(self):
        """Índices de las páginas a la vista (más una fila de margen), de arriba hacia abajo."""
        if not self._pos:
            return []
        paso = ALTO + SEP_Y
        arriba = self.canvasy(0)
        abajo = arriba + self.winfo_height()
        fila0 = max(0, int((arriba - MARGEN) // paso))
        fila1 = min(self._filas - 1, int((abajo - MARGEN) // paso) + 1)
        return list(range(fila0 * self._columnas, min(len(self._pos), (fila1 + 1) * self._columnas)))

    def _dibujar_siguiente(self) -> None:
        """Dibuja una miniatura pendiente y se vuelve a programar: así la ventana no se congela."""
        self._trabajos.pop("render", None)
        for i in self._visibles():
            if i not in self._cache:
                self._hacer_foto(i)
                self._programar_render()
                return

    def _hacer_foto(self, i) -> None:
        tw, th, escala = self._mini[i]
        try:
            imagen = self.documento.renderizar(i, escala)
        except Exception:
            imagen = Image.new("RGB", (tw, th), "white")  # página ilegible: en blanco
        if imagen.size != (tw, th):
            imagen = imagen.resize((tw, th))
        self._cache[i] = ImageTk.PhotoImage(imagen)
        self._crear_item_foto(i)

        visibles = set(self._visibles())
        for viejo in list(self._cache):
            if len(self._cache) <= RESERVA_MAX:
                break
            if viejo not in visibles:
                self._cache.pop(viejo)
                self.delete(f"foto{viejo}")
                self._foto_item.pop(viejo, None)

    def _crear_item_foto(self, i) -> None:
        x, y = self._pos[i]
        cx = x + ANCHO / 2
        cy = y + RELLENO + (ALTO - ALTO_NUMERO - 2 * RELLENO) / 2
        self._foto_item[i] = self.create_image(
            cx, cy, image=self._cache[i], tags=("foto", f"foto{i}")
        )
        self.tag_raise("fantasma")
        self.tag_raise("overlay")

    # ------------------------------------------------------------ geometría

    def _botones_de(self, i):
        """(clave, centro x, centro y) de los 3 botones de la tarjeta i."""
        x, y = self._pos[i]
        cy = y + 10 + BOTON / 2
        lista = []
        for k, (clave, _icono, _ayuda) in enumerate(BOTONES):
            cx = x + ANCHO - 10 - BOTON / 2 - (len(BOTONES) - 1 - k) * (BOTON + 6)
            lista.append((clave, cx, cy))
        return lista

    def _centro_hueco(self, hueco, fila):
        """Centro (x, y) del botón «+» del hueco `hueco`, dibujado en la fila `fila`."""
        ini = fila * self._columnas
        fin = min(len(self._pos), ini + self._columnas)
        y = self._pos[ini][1] + ALTO / 2
        if hueco >= fin:  # al final de la fila
            return self._pos[fin - 1][0] + ANCHO + SEP_X / 2, y
        return self._pos[hueco][0] - SEP_X / 2, y

    def _en(self, x, y):
        """Qué hay en el punto (x, y) del lienzo.

        ("boton", clave, i) | ("hueco", h, fila) | ("zona", h, fila) | ("tarjeta", i) | None.
        «hueco» es el círculo del «+»; «zona» es el resto del espacio entre páginas.
        Se incluye la fila porque el hueco del final de una fila y el del principio
        de la siguiente son la misma posición, pero se dibujan en sitios distintos.
        """
        if not self._pos:
            return None
        fila = int((y - MARGEN) // (ALTO + SEP_Y))
        if y < MARGEN or fila < 0 or fila >= self._filas:
            return None
        ini = fila * self._columnas
        fin = min(len(self._pos), ini + self._columnas)
        arriba = self._pos[ini][1]
        if not arriba <= y <= arriba + ALTO:
            return None

        for i in range(ini, fin):
            px = self._pos[i][0]
            zonas = [(i, px - SEP_X / 2)]
            if i == fin - 1:
                zonas.append((i + 1, px + ANCHO + SEP_X / 2))
            for hueco, cx in zonas:
                if abs(x - cx) <= SEP_X / 2:
                    cy = arriba + ALTO / 2
                    if math.hypot(x - cx, y - cy) <= BOTON_MAS / 2:
                        return ("hueco", hueco, fila)
                    return ("zona", hueco, fila)
            if px <= x <= px + ANCHO:
                for clave, bx, by in self._botones_de(i):
                    if math.hypot(x - bx, y - by) <= BOTON / 2:
                        return ("boton", clave, i)
                return ("tarjeta", i)
        return None

    def _hueco_en(self, x, y):
        """(hueco, fila) donde caería una página soltada en (x, y). El hueco va de 0 a total."""
        fila = min(max(int((y - MARGEN) // (ALTO + SEP_Y)), 0), self._filas - 1)
        ini = fila * self._columnas
        fin = min(len(self._pos), ini + self._columnas)
        hueco = ini
        for i in range(ini, fin):
            if x > self._pos[i][0] + ANCHO / 2:
                hueco = i + 1
        return hueco, fila

    # ------------------------------------------------------------ iconos

    def _icono(self, nombre, tam, color):
        clave = (nombre, tam, color)
        if clave not in self._iconos:
            imagen = graficos.imagen_icono(nombre, tam, color).resize((tam, tam), Image.LANCZOS)
            self._iconos[clave] = ImageTk.PhotoImage(imagen)
        return self._iconos[clave]

    # ------------------------------------------------------- mouse: pasar encima

    def _al_mover_mouse(self, evento) -> None:
        if self._arrastrando:
            return
        objetivo = self._en(self.canvasx(evento.x), self.canvasy(evento.y))
        tarjeta = boton = hueco = None  # hueco = (número de hueco, fila)
        sobre_mas = False
        if objetivo:
            if objetivo[0] == "tarjeta":
                tarjeta = objetivo[1]
            elif objetivo[0] == "boton":
                boton, tarjeta = objetivo[1], objetivo[2]
            else:
                hueco, sobre_mas = (objetivo[1], objetivo[2]), objetivo[0] == "hueco"
        self._cambiar_estado((tarjeta, boton, hueco, sobre_mas))

    def _al_salir_mouse(self, _evento) -> None:
        if not self._arrastrando:
            self._cambiar_estado((None, None, None, False))

    def _cambiar_estado(self, nuevo) -> None:
        if nuevo == self._estado:
            return
        anterior = self._estado
        self._estado = nuevo
        for i in (anterior[0], nuevo[0]):
            if i is not None:
                self._pintar_borde(i)
        self._dibujar_overlay()
        con_mano = nuevo[1] is not None or nuevo[3]
        self.configure(cursor="hand2" if con_mano else "")

    def _dibujar_overlay(self) -> None:
        """Botones y ayudas que aparecen al pasar el mouse (se dibujan encima de todo)."""
        self.delete("overlay")
        if self._arrastrando:
            return
        tarjeta, boton_activo, hueco, sobre_mas = self._estado
        ayuda = None

        if tarjeta is not None and tarjeta < len(self._pos):
            solo_una = self.total() <= 1
            for clave, cx, cy in self._botones_de(tarjeta):
                icono = next(ic for k, ic, _a in BOTONES if k == clave)
                texto = next(a for k, _ic, a in BOTONES if k == clave)
                apagado = clave == "eliminar" and solo_una
                encima = clave == boton_activo and not apagado
                if apagado:
                    fondo, color = tema.BOTON_APAGADO, graficos.COLOR_ICONO_DESACTIVADO
                elif encima and clave == "eliminar":
                    fondo, color = tema.PELIGRO_SUAVE, tema.PELIGRO
                elif encima:
                    fondo, color = tema.ACENTO_SUAVE, tema.ICONO_ACTIVO
                else:
                    fondo, color = tema.BOTON, graficos.COLOR_ICONO
                r = BOTON / 2
                self.create_oval(
                    cx - r, cy - r, cx + r, cy + r, fill=fondo,
                    outline=tema.BOTON_BORDE, tags="overlay",
                )
                self.create_image(cx, cy, image=self._icono(icono, 16, color), tags="overlay")
                if encima:
                    ayuda = (texto, cx, cy - r - 6)

        if hueco is not None and self._pos:
            cx, cy = self._centro_hueco(*hueco)
            r = BOTON_MAS / 2
            self.create_oval(
                cx - r, cy - r, cx + r, cy + r,
                fill=tema.ACENTO_SUAVE if sobre_mas else tema.BOTON,
                outline=tema.ACENTO if sobre_mas else tema.BOTON_BORDE,
                width=2 if sobre_mas else 1, tags="overlay",
            )
            color = tema.ICONO_ACTIVO if sobre_mas else graficos.COLOR_ICONO
            self.create_image(cx, cy, image=self._icono("pagina_mas", 20, color), tags="overlay")
            if sobre_mas:
                ayuda = ("Añadir página en blanco", cx, cy - r - 6)

        if ayuda:
            self._dibujar_ayuda(*ayuda)
        self.tag_raise("overlay")

    def _dibujar_ayuda(self, texto, cx, y_base) -> None:
        """Globo oscuro con el nombre del botón, centrado en cx y apoyado sobre y_base."""
        t = self.create_text(
            cx, y_base - 12, text=texto, fill=tema.AYUDA_TEXTO,
            font=(FAMILIA, 10, "bold"), tags="overlay",
        )
        x0, y0, x1, y1 = self.bbox(t)
        ancho_visible = self.winfo_width()
        desplazo = 0
        izquierda = self.canvasx(0)
        if x0 - 10 < izquierda + 4:
            desplazo = izquierda + 4 - (x0 - 10)
        elif x1 + 10 > izquierda + ancho_visible - 4:
            desplazo = (izquierda + ancho_visible - 4) - (x1 + 10)
        if desplazo:
            self.move(t, desplazo, 0)
            x0, y0, x1, y1 = self.bbox(t)
        fondo = self._rect_redondeado(
            x0 - 10, y0 - 6, x1 + 10, y1 + 6, 6, fill=tema.AYUDA_FONDO, outline="", tags="overlay"
        )
        self.tag_lower(fondo, t)

    # ------------------------------------------------------- mouse: clic y arrastre

    def _al_presionar(self, evento) -> None:
        self.focus_set()
        self._ultimo_x, self._ultimo_y = evento.x, evento.y
        self._cancelar_arrastre()
        self._pulsado = self._en(self.canvasx(evento.x), self.canvasy(evento.y))
        self._origen = (evento.x, evento.y)

    def _al_arrastrar(self, evento) -> None:
        self._ultimo_x, self._ultimo_y = evento.x, evento.y
        if self._pulsado is None or self._pulsado[0] != "tarjeta":
            return
        if not self._arrastrando:
            lejos = math.hypot(evento.x - self._origen[0], evento.y - self._origen[1])
            if lejos < UMBRAL:
                return
            self._empezar_arrastre(self._pulsado[1])
        self._actualizar_arrastre()

    def _empezar_arrastre(self, i) -> None:
        self._arrastrando = True
        self._arrastrada = i
        self._cambiar_estado((None, None, None, False))
        self._dibujar_overlay()
        self._pintar_borde(i)
        self.configure(cursor="fleur")
        self._programar("auto_scroll", 40, self._auto_scroll)

    def _actualizar_arrastre(self) -> None:
        """Mueve el «fantasma» de la página y marca con una línea dónde caería."""
        i = self._arrastrada
        if i is None:
            return
        x, y = self.canvasx(self._ultimo_x), self.canvasy(self._ultimo_y)
        self.delete("fantasma")
        self.delete("indicador")

        foto = self._cache.get(i)
        if foto is not None:
            self.create_image(x, y, image=foto, tags=("fantasma",))
        else:
            self.create_rectangle(x - 40, y - 55, x + 40, y + 55, fill="#FFFFFF",
                                  outline=tema.ACENTO, tags=("fantasma",))
        marco = self.bbox("fantasma")
        if marco:
            self.create_rectangle(*marco, outline=tema.ACENTO, width=2, tags=("fantasma",))

        hueco, fila = self._hueco_en(x, y)
        self._hueco_destino = hueco
        cx, cy = self._centro_hueco(hueco, fila)
        self.create_line(
            cx, cy - ALTO / 2, cx, cy + ALTO / 2,
            fill=tema.ACENTO, width=5, capstyle="round", tags=("indicador",),
        )
        self.tag_raise("indicador")
        self.tag_raise("fantasma")

    def _auto_scroll(self) -> None:
        """Si se arrastra cerca del borde de arriba o abajo, la cuadrícula se desplaza sola."""
        self._trabajos.pop("auto_scroll", None)
        if not self._arrastrando:
            return
        if self._ultimo_y < BORDE_SCROLL:
            self.yview_scroll(-1, "units")
        elif self._ultimo_y > self.winfo_height() - BORDE_SCROLL:
            self.yview_scroll(1, "units")
        else:
            self._programar("auto_scroll", 40, self._auto_scroll)
            return
        self._actualizar_arrastre()
        self._programar("auto_scroll", 40, self._auto_scroll)

    def _cancelar_arrastre(self) -> None:
        previa = self._arrastrada
        self._arrastrando = False
        self._arrastrada = None
        self._hueco_destino = None
        self.delete("fantasma")
        self.delete("indicador")
        previo = self._trabajos.pop("auto_scroll", None)
        if previo is not None:
            try:
                self.after_cancel(previo)
            except tk.TclError:
                pass
        if previa is not None:
            self._pintar_borde(previa)
        self.configure(cursor="")

    def _al_soltar(self, evento) -> None:
        pulsado, self._pulsado = self._pulsado, None
        if self._arrastrando:
            i, hueco = self._arrastrada, self._hueco_destino
            self._cancelar_arrastre()
            if i is not None and hueco is not None and hueco not in (i, i + 1):
                self._acciones["mover"](i, hueco)
            return
        if pulsado is None:
            return
        # Un clic cuenta solo si se suelta sobre lo mismo que se presionó.
        ahora = self._en(self.canvasx(evento.x), self.canvasy(evento.y))
        if ahora != pulsado:
            return
        tipo = pulsado[0]
        if tipo == "boton":
            _t, clave, i = pulsado
            if clave == "eliminar" and self.total() <= 1:
                return
            self._acciones[clave](i)
        elif tipo == "hueco":
            self._acciones["agregar"](pulsado[1])  # pulsado = ("hueco", número, fila)
        elif tipo == "tarjeta":
            self.seleccionar(pulsado[1])

    def _al_doble_clic(self, evento) -> None:
        objetivo = self._en(self.canvasx(evento.x), self.canvasy(evento.y))
        if objetivo and objetivo[0] == "tarjeta":
            self._acciones["ampliar"](objetivo[1])

    # --------------------------------------------------------------- cierre

    def cerrar(self) -> None:
        for trabajo in self._trabajos.values():
            try:
                self.after_cancel(trabajo)
            except tk.TclError:
                pass
        self._trabajos.clear()
        try:
            if getattr(self, "_visor", None) is not None:
                self._visor.destroy()
                self._visor = None
        except tk.TclError:
            pass


class OrganizadorPaginas(ctk.CTkFrame):
    """La pestaña completa: barra de arriba + cuadrícula con su barra de desplazamiento."""

    def __init__(self, master, documento, al_volver, rotar, eliminar, mover, agregar) -> None:
        """
        al_volver: () vuelve al visor normal.
        rotar:     (indices, grados)
        eliminar:  (indices)
        mover:     (indices, hueco)
        agregar:   (hueco) agrega una página en blanco.
        """
        super().__init__(master, fg_color="transparent")
        self.documento = documento
        self._visor = None  # ventana de «Ampliar»
        self._foto_visor = None
        self._indice_visor = 0

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # ---- barra de arriba ----
        barra = ctk.CTkFrame(self, height=44, corner_radius=8, fg_color=tema.BARRA)
        barra.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        barra.pack_propagate(False)

        ctk.CTkButton(
            barra, text="← Volver al visor", command=al_volver, width=130, height=30,
            corner_radius=8, border_width=1, border_color=tema.BOTON_BORDE, fg_color=tema.BOTON,
            hover_color=tema.BOTON_HOVER, text_color=tema.TEXTO, font=ctk.CTkFont(size=13),
        ).pack(side="left", padx=(10, 12), pady=7)
        ctk.CTkLabel(
            barra, text="Organizar páginas", text_color=tema.TEXTO,
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(side="left")
        self._etiqueta_total = ctk.CTkLabel(
            barra, text="", text_color=tema.TEXTO_SUAVE, font=ctk.CTkFont(size=13)
        )
        self._etiqueta_total.pack(side="right", padx=14)
        ctk.CTkLabel(
            barra, text="Arrastra una página para moverla", text_color=tema.TEXTO_SUAVE,
            font=ctk.CTkFont(size=12),
        ).pack(side="right", padx=(0, 6))

        # ---- cuerpo ----
        cuerpo = ctk.CTkFrame(self, corner_radius=8, fg_color=tema.FONDO_VISOR)
        cuerpo.grid(row=1, column=0, sticky="nsew")
        cuerpo.grid_columnconfigure(0, weight=1)
        cuerpo.grid_rowconfigure(0, weight=1)

        acciones = {
            "ampliar": self._ampliar,
            "girar": lambda i: rotar([i], 90),
            "eliminar": lambda i: eliminar([i]),
            "mover": lambda i, hueco: mover([i], hueco),
            "agregar": agregar,
            "volver": al_volver,
        }
        self.cuadricula = CuadriculaPaginas(cuerpo, documento, acciones)
        self.cuadricula.grid(row=0, column=0, sticky="nsew", padx=(4, 0), pady=4)
        barra_v = ctk.CTkScrollbar(cuerpo)
        barra_v.grid(row=0, column=1, sticky="ns", pady=4, padx=(0, 3))
        self.cuadricula.conectar_barra(barra_v)

        self._actualizar_total()

    # ------------------------------------------------------------ uso desde el visor

    def recargar(self, destacar=None) -> None:
        """Vuelve a dibujar todo. `destacar` es la página que queda resaltada."""
        self._cerrar_visor()
        self._actualizar_total()
        self.cuadricula.recargar(destacar)

    def seleccionada(self):
        """Índice de la página resaltada, o None."""
        return self.cuadricula.seleccion

    def enfocar(self) -> None:
        self.cuadricula.focus_set()

    def _actualizar_total(self) -> None:
        n = self.documento.total_paginas
        self._etiqueta_total.configure(text=f"{n} página" + ("" if n == 1 else "s"))

    # ------------------------------------------------------------ ampliar

    def _ampliar(self, indice) -> None:
        """Ventana con la página en grande. Flechas ← → cambian de página; Esc cierra."""
        self._cerrar_visor()
        raiz = self.winfo_toplevel()
        ventana = tk.Toplevel(raiz)
        ventana.transient(raiz)
        ventana.configure(bg=tema.FONDO_VISOR)
        ventana.resizable(False, False)
        self._visor = ventana
        self._indice_visor = indice

        imagen = tk.Label(ventana, bg=tema.FONDO_VISOR, bd=0, cursor="hand2")
        imagen.pack(padx=14, pady=(14, 6))
        pie = tk.Label(
            ventana, bg=tema.FONDO_VISOR, fg=tema.TEXTO_SUAVE, font=(FAMILIA, 9),
            text="← → cambian de página · Esc o clic para cerrar",
        )
        pie.pack(pady=(0, 10))

        ventana.bind("<Escape>", lambda _e: self._cerrar_visor())
        ventana.bind("<Left>", lambda _e: self._mover_visor(-1, imagen))
        ventana.bind("<Right>", lambda _e: self._mover_visor(+1, imagen))
        imagen.bind("<Button-1>", lambda _e: self._cerrar_visor())
        self._mostrar_en_visor(imagen)
        ventana.focus_force()

    def _mover_visor(self, paso, imagen) -> None:
        nuevo = self._indice_visor + paso
        if 0 <= nuevo < self.documento.total_paginas:
            self._indice_visor = nuevo
            self._mostrar_en_visor(imagen)

    def _mostrar_en_visor(self, imagen) -> None:
        ventana = self._visor
        if ventana is None:
            return
        i = self._indice_visor
        ancho_pt, alto_pt = self.documento.tamano_pagina(i)
        # Que entre en pantalla: como mucho 70 % del ancho y 78 % del alto.
        escala = min(
            ventana.winfo_screenwidth() * 0.70 / ancho_pt,
            ventana.winfo_screenheight() * 0.78 / alto_pt,
            TOPE_AMPLIAR,
        )
        try:
            pil = self.documento.renderizar(i, escala)
        except Exception:
            pil = Image.new("RGB", (round(ancho_pt * escala), round(alto_pt * escala)), "white")
        self._foto_visor = ImageTk.PhotoImage(pil)
        imagen.configure(image=self._foto_visor)
        ventana.title(f"Página {i + 1} de {self.documento.total_paginas}")

        ventana.update_idletasks()
        raiz = self.winfo_toplevel()
        ancho, alto = ventana.winfo_reqwidth(), ventana.winfo_reqheight()
        x = raiz.winfo_rootx() + (raiz.winfo_width() - ancho) // 2
        y = raiz.winfo_rooty() + (raiz.winfo_height() - alto) // 2
        ventana.geometry(f"+{max(0, x)}+{max(0, y)}")

    def _cerrar_visor(self) -> None:
        if self._visor is not None:
            try:
                self._visor.destroy()
            except tk.TclError:
                pass
            self._visor = None
            self._foto_visor = None

    # --------------------------------------------------------------- cierre

    def destroy(self) -> None:
        self._cerrar_visor()
        self.cuadricula.cerrar()
        super().destroy()
