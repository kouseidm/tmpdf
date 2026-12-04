"""Tablero de tarjetas para la pantalla de unir PDF.

Cada PDF agregado es una tarjeta con la miniatura de su primera página,
su número de orden, su nombre y cuántas páginas tiene.

- Arrastrar una tarjeta: cambia el orden (una barra azul muestra dónde caerá).
- Pasar el mouse sobre una tarjeta: aparece la «x» para quitarla.
- Sin PDF agregados: se ve una zona vacía; al hacer clic se piden archivos.

Este archivo solo dibuja y avisa lo que el usuario quiere hacer. La lista real
de PDF vive en la vista (ui/unir_pdfs.py); aquí se recibe con `establecer`.
"""
import math
import os
import tkinter as tk
from tkinter import font as tkfont

from PIL import Image, ImageTk

from ui import graficos, tema

# ---- medidas (en píxeles) ----
ANCHO = 176          # ancho de cada tarjeta
ALTO = 216           # alto de cada tarjeta
RELLENO = 12         # espacio entre el borde de la tarjeta y la miniatura
SEP_X = 20           # hueco horizontal entre tarjetas
SEP_Y = 20           # hueco vertical entre tarjetas
MARGEN = 24          # espacio alrededor del tablero
RADIO = 12           # esquinas redondeadas de la tarjeta
RADIO_BOTON = 11     # radio del número y de la «x»
UMBRAL = 6           # píxeles para que cuente como arrastre
BORDE_SCROLL = 40    # cerca del borde, el tablero se desplaza solo al arrastrar

# Tamaño máximo de la miniatura de la primera página (la vista lo usa al leer cada PDF).
MINI_ANCHO = ANCHO - 2 * RELLENO
MINI_ALTO = 148


class TableroPDF(tk.Canvas):
    """Dibuja las tarjetas. No cambia la lista: solo llama a las funciones que recibe."""

    def __init__(self, master, al_quitar, al_mover, al_vacio) -> None:
        """
        al_quitar: (indice) el usuario pulsó la «x» de una tarjeta.
        al_mover:  (indice, hueco) soltó la tarjeta en un hueco de 0 a total.
        al_vacio:  () hizo clic en la zona vacía (para pedir archivos).
        """
        super().__init__(
            master,
            bg=tema.FONDO_VISOR,
            highlightthickness=0,
            bd=0,
            yscrollincrement=40,
            takefocus=1,
        )
        self._al_quitar = al_quitar
        self._al_mover = al_mover
        self._al_vacio = al_vacio

        self._entradas = []      # InfoPDF de cada tarjeta, en orden
        self._fotos = {}         # id(entrada) -> foto (hay que guardarlas o Tk las borra)
        self._icono_vacio = None
        self._columnas = 1
        self._ancho_previo = 0

        self._fuente_nombre = tkfont.Font(family="Segoe UI", size=10, weight="bold")
        self._fuente_detalle = tkfont.Font(family="Segoe UI", size=9)
        self._fuente_numero = tkfont.Font(family="Segoe UI", size=9, weight="bold")
        self._fuente_titulo = tkfont.Font(family="Segoe UI", size=13)

        self._sobre = (None, False)   # (tarjeta bajo el mouse, mouse sobre su «x»)
        self._pulsada = None          # (indice, x, y) de la tarjeta y del punto donde se presionó
        self._arrastrando = False
        self._hueco = None            # (fila, columna) del hueco destino mientras se arrastra

        self.bind("<Configure>", self._al_configurar)
        self.bind("<Motion>", self._al_mover_mouse)
        self.bind("<Leave>", self._al_salir_mouse)
        self.bind("<ButtonPress-1>", self._al_presionar)
        self.bind("<B1-Motion>", self._al_arrastrar)
        self.bind("<ButtonRelease-1>", self._al_soltar)
        self.bind("<Escape>", self._cancelar_arrastre)
        self.bind("<MouseWheel>", self._rueda)
        self.bind("<Button-4>", self._rueda)
        self.bind("<Button-5>", self._rueda)

    # ------------------------------------------------------------ conexión

    def conectar_barra(self, barra) -> None:
        barra.configure(command=self.yview)
        self.configure(yscrollcommand=barra.set)

    def establecer(self, entradas) -> None:
        """Cambia las tarjetas que se muestran (la vista llama a esto cada vez que cambia la lista)."""
        self._entradas = list(entradas)
        vigentes = {id(e) for e in self._entradas}
        self._fotos = {clave: foto for clave, foto in self._fotos.items() if clave in vigentes}
        self._sobre = (None, False)
        self._cancelar_arrastre()
        self._redibujar()

    def _rueda(self, evento):
        if evento.num == 4:
            sentido = 1
        elif evento.num == 5:
            sentido = -1
        else:
            sentido = 1 if evento.delta > 0 else -1
        self.yview_scroll(-sentido * 3, "units")
        return "break"

    # ------------------------------------------------------------ medidas

    def _total(self) -> int:
        return len(self._entradas)

    def _filas(self) -> int:
        return max(1, math.ceil(self._total() / self._columnas))

    def _calcular(self) -> None:
        ancho = max(self.winfo_width(), 1)
        self._columnas = max(1, (ancho - 2 * MARGEN + SEP_X) // (ANCHO + SEP_X))
        alto_contenido = 2 * MARGEN + self._filas() * ALTO + (self._filas() - 1) * SEP_Y
        self.configure(scrollregion=(0, 0, ancho, max(alto_contenido, self.winfo_height())))

    def _posicion(self, i: int):
        """Esquina superior izquierda de la tarjeta i."""
        fila, columna = divmod(i, self._columnas)
        return MARGEN + columna * (ANCHO + SEP_X), MARGEN + fila * (ALTO + SEP_Y)

    def _indice_en(self, x: float, y: float):
        """Tarjeta que hay en el punto (x, y) del lienzo, o None."""
        dx, dy = x - MARGEN, y - MARGEN
        if dx < 0 or dy < 0:
            return None
        columna, resto_x = divmod(dx, ANCHO + SEP_X)
        fila, resto_y = divmod(dy, ALTO + SEP_Y)
        if resto_x > ANCHO or resto_y > ALTO or columna >= self._columnas:
            return None
        i = int(fila) * self._columnas + int(columna)
        return i if i < self._total() else None

    def _sobre_quitar(self, i: int, x: float, y: float) -> bool:
        px, py = self._posicion(i)
        cx, cy = px + ANCHO - RELLENO - 2, py + RELLENO + 2
        return math.hypot(x - cx, y - cy) <= RADIO_BOTON + 2

    def _hueco_en(self, x: float, y: float):
        """(fila, columna) del hueco más cercano al punto. La columna va de 0 a las tarjetas de esa fila."""
        fila = int((y - MARGEN) // (ALTO + SEP_Y))
        fila = min(max(fila, 0), self._filas() - 1)
        en_fila = min(self._columnas, self._total() - fila * self._columnas)
        columna = int(math.floor((x - MARGEN) / (ANCHO + SEP_X) + 0.5))
        return fila, min(max(columna, 0), en_fila)

    def _indice_de_hueco(self, hueco) -> int:
        fila, columna = hueco
        return min(fila * self._columnas + columna, self._total())

    # ------------------------------------------------------------ dibujo

    def _al_configurar(self, _evento) -> None:
        # Solo se redibuja si cambió el ancho (cambia cuántas tarjetas caben por fila).
        if self.winfo_width() != self._ancho_previo:
            self._ancho_previo = self.winfo_width()
            self._redibujar()

    def _redibujar(self) -> None:
        self.delete("all")
        self._calcular()
        if not self._entradas:
            self._dibujar_vacio()
            return
        for i in range(self._total()):
            self._dibujar_tarjeta(i)
        self._dibujar_arrastre()

    def _rect_redondeado(self, x0, y0, x1, y1, r, **opciones):
        puntos = [
            x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r,
            x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1,
            x0, y1, x0, y1 - r, x0, y0 + r, x0, y0,
        ]
        return self.create_polygon(puntos, smooth=True, **opciones)

    def _foto(self, entrada):
        clave = id(entrada)
        if clave not in self._fotos:
            self._fotos[clave] = ImageTk.PhotoImage(entrada.miniatura)
        return self._fotos[clave]

    def _recortar(self, texto: str, fuente, ancho: int) -> str:
        """Acorta el nombre con «…» conservando el final (por ejemplo «.pdf»)."""
        if fuente.measure(texto) <= ancho:
            return texto
        base, extension = os.path.splitext(texto)
        while base and fuente.measure(base + "…" + extension) > ancho:
            base = base[:-1]
        return base + "…" + extension

    def _dibujar_tarjeta(self, i: int) -> None:
        entrada = self._entradas[i]
        x, y = self._posicion(i)
        arrastrada = self._arrastrando and self._pulsada is not None and self._pulsada[0] == i
        sobre_tarjeta = self._sobre[0] == i

        self._rect_redondeado(
            x, y, x + ANCHO, y + ALTO, RADIO,
            fill=tema.ACENTO_SUAVE if arrastrada else tema.TARJETA,
            outline=tema.ACENTO if (arrastrada or sobre_tarjeta) else tema.TARJETA_BORDE,
            width=2 if (arrastrada or sobre_tarjeta) else 1,
        )

        # Miniatura centrada en su caja, con un borde fino de página.
        foto = self._foto(entrada)
        caja_x, caja_y = x + RELLENO, y + RELLENO
        cx, cy = caja_x + MINI_ANCHO / 2, caja_y + MINI_ALTO / 2
        mw, mh = entrada.miniatura.size
        self.create_rectangle(
            cx - mw / 2 - 1, cy - mh / 2 - 1, cx + mw / 2, cy + mh / 2,
            fill=tema.BLANCO, outline=tema.BORDE_PAGINA,
        )
        self.create_image(cx, cy, image=foto)

        # Nombre y cantidad de páginas.
        texto_x = x + RELLENO
        ancho_texto = ANCHO - 2 * RELLENO
        self.create_text(
            texto_x, y + RELLENO + MINI_ALTO + 14,
            text=self._recortar(entrada.nombre, self._fuente_nombre, ancho_texto),
            anchor="w", font=self._fuente_nombre, fill=tema.TEXTO,
        )
        cantidad = "1 página" if entrada.paginas == 1 else f"{entrada.paginas} páginas"
        self.create_text(
            texto_x, y + RELLENO + MINI_ALTO + 34,
            text=cantidad, anchor="w", font=self._fuente_detalle, fill=tema.TEXTO_SUAVE,
        )

        # Número de orden (arriba a la izquierda).
        nx, ny = x + RELLENO + 2, y + RELLENO + 2
        self.create_oval(
            nx - RADIO_BOTON, ny - RADIO_BOTON, nx + RADIO_BOTON, ny + RADIO_BOTON,
            fill=tema.ACENTO, outline=tema.BLANCO, width=2,
        )
        self.create_text(nx, ny, text=str(i + 1), font=self._fuente_numero, fill=tema.BLANCO)

        # «x» para quitar (arriba a la derecha), solo con el mouse encima.
        if sobre_tarjeta and not self._arrastrando:
            qx, qy = x + ANCHO - RELLENO - 2, y + RELLENO + 2
            encima = self._sobre[1]
            self.create_oval(
                qx - RADIO_BOTON, qy - RADIO_BOTON, qx + RADIO_BOTON, qy + RADIO_BOTON,
                fill=tema.PELIGRO if encima else tema.PELIGRO_SUAVE,
                outline=tema.BLANCO, width=2,
            )
            aspa = 4
            color = tema.BLANCO if encima else tema.PELIGRO
            self.create_line(qx - aspa, qy - aspa, qx + aspa, qy + aspa, fill=color, width=2, capstyle="round")
            self.create_line(qx - aspa, qy + aspa, qx + aspa, qy - aspa, fill=color, width=2, capstyle="round")

    def _dibujar_vacio(self) -> None:
        ancho = max(self.winfo_width(), 1)
        alto = max(self.winfo_height(), 1)
        caja_w, caja_h = 420, 240
        x0, y0 = (ancho - caja_w) / 2, (alto - caja_h) / 2
        self._rect_redondeado(
            x0, y0, x0 + caja_w, y0 + caja_h, 16,
            fill=tema.ZONA, outline=tema.BORDE_PUNTEADO, width=2, dash=(6, 5),
        )
        if self._icono_vacio is None:
            self._icono_vacio = ImageTk.PhotoImage(
                graficos.imagen_icono("archivo_mas", 56, tema.ICONO_ZONA, grosor=1.6)
                .resize((56, 56), Image.Resampling.LANCZOS)
            )
        centro = ancho / 2
        self.create_image(centro, y0 + 72, image=self._icono_vacio)
        self.create_text(
            centro, y0 + 140, text="Agrega los PDF que quieres unir",
            font=self._fuente_titulo, fill=tema.TEXTO,
        )
        self.create_text(
            centro, y0 + 170, text="Haz clic aquí o usa el botón Agregar PDF",
            font=self._fuente_detalle, fill=tema.TEXTO_SUAVE,
        )

    def _dibujar_arrastre(self) -> None:
        """Barra azul en el hueco destino. Se borra y se vuelve a dibujar en cada movimiento."""
        self.delete("arrastre")
        if not (self._arrastrando and self._hueco is not None):
            return
        fila, columna = self._hueco
        x = MARGEN + columna * (ANCHO + SEP_X) - SEP_X / 2
        y = MARGEN + fila * (ALTO + SEP_Y)
        self.create_rectangle(x - 2, y, x + 2, y + ALTO, fill=tema.ACENTO, outline="", tags="arrastre")

    def _dibujar_fantasma(self, x: float, y: float) -> None:
        """La miniatura de la tarjeta que se arrastra, siguiendo al mouse."""
        self.delete("fantasma")
        if self._pulsada is None:
            return
        entrada = self._entradas[self._pulsada[0]]
        mw, mh = entrada.miniatura.size
        self.create_rectangle(
            x - mw / 2 - 2, y - mh / 2 - 2, x + mw / 2 + 2, y + mh / 2 + 2,
            fill=tema.BLANCO, outline=tema.ACENTO, width=2, tags="fantasma",
        )
        self.create_image(x, y, image=self._foto(entrada), tags="fantasma")

    # ------------------------------------------------------------ mouse

    def _punto(self, evento):
        """Coordenadas del evento dentro del lienzo (tiene en cuenta el scroll)."""
        return self.canvasx(evento.x), self.canvasy(evento.y)

    def _al_mover_mouse(self, evento) -> None:
        if self._arrastrando:
            return
        if not self._entradas:
            self.configure(cursor="hand2")
            return
        x, y = self._punto(evento)
        i = self._indice_en(x, y)
        nuevo = (i, i is not None and self._sobre_quitar(i, x, y))
        self.configure(cursor="hand2" if i is not None else "arrow")
        if nuevo != self._sobre:
            self._sobre = nuevo
            self._redibujar()

    def _al_salir_mouse(self, _evento) -> None:
        if self._arrastrando or self._sobre == (None, False):
            return
        self._sobre = (None, False)
        self._redibujar()

    def _al_presionar(self, evento) -> None:
        self.focus_set()
        self._pulsada, self._arrastrando, self._hueco = None, False, None
        if not self._entradas:
            self._al_vacio()
            return
        x, y = self._punto(evento)
        i = self._indice_en(x, y)
        if i is None:
            return
        if self._sobre_quitar(i, x, y):
            self._al_quitar(i)
            return
        self._pulsada = (i, evento.x, evento.y)

    def _al_arrastrar(self, evento) -> None:
        if self._pulsada is None:
            return
        if not self._arrastrando and math.hypot(
            evento.x - self._pulsada[1], evento.y - self._pulsada[2]
        ) < UMBRAL:
            return  # aún puede ser un clic; se espera a que el mouse se mueva lo suficiente
        if not self._arrastrando:
            self._arrastrando = True
            self.configure(cursor="fleur")
            self._redibujar()  # la tarjeta de origen se ve resaltada
        if evento.y < BORDE_SCROLL:
            self.yview_scroll(-1, "units")
        elif evento.y > self.winfo_height() - BORDE_SCROLL:
            self.yview_scroll(1, "units")
        x, y = self._punto(evento)
        self._hueco = self._hueco_en(x, y)
        self._dibujar_arrastre()
        self._dibujar_fantasma(x, y)

    def _al_soltar(self, _evento) -> None:
        if self._pulsada is None:
            return
        i, arrastro, hueco = self._pulsada[0], self._arrastrando, self._hueco
        self._cancelar_arrastre()
        if arrastro and hueco is not None:
            destino = self._indice_de_hueco(hueco)
            if destino not in (i, i + 1):  # soltarla donde ya estaba no cambia nada
                self._al_mover(i, destino)

    def _cancelar_arrastre(self, _evento=None) -> None:
        estaba = self._arrastrando
        self._pulsada, self._arrastrando, self._hueco = None, False, None
        self.delete("fantasma")
        self.delete("arrastre")
        if estaba:
            self.configure(cursor="arrow")
            self._redibujar()
