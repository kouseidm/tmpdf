"""Cuadrícula de páginas para la pantalla de dividir PDF.

Cada página es una tarjeta con su miniatura y su número. Según lo que pida la
vista, la tarjeta se ve de una de estas formas:

- Normal: sin cambios (todavía no hay nada elegido).
- De un archivo nuevo: borde de color y una insignia «Archivo 2». Las páginas
  que no entran en ningún archivo se ven apagadas con «No se incluye».
- Marcada: con un visto azul (modo «Elegir páginas»).

Solo se dibujan las páginas visibles, así aguanta PDF de cientos de páginas.
Este archivo solo dibuja y avisa los clics; la lógica vive en ui/dividir_pdf.py.
"""
import math
import tkinter as tk
from tkinter import font as tkfont

from PIL import Image, ImageTk

from core import dividir as nucleo
from ui import graficos, tema

# ---- medidas (en píxeles) ----
ANCHO = 148          # ancho de cada tarjeta
ALTO = 196           # alto de cada tarjeta
SEP_X = 16           # hueco horizontal entre tarjetas
SEP_Y = 16           # hueco vertical entre tarjetas
MARGEN = 20          # espacio alrededor de la cuadrícula
RADIO = 12           # esquinas redondeadas de la tarjeta
RADIO_INSIGNIA = 11  # círculo con el número de archivo o el visto
ARRIBA = 34          # espacio para la insignia, encima de la miniatura
MINI_ANCHO = ANCHO - 24
MINI_ALTO = 140
MAX_EN_MEMORIA = 300  # miniaturas guardadas; al pasarse se vacía y se vuelven a dibujar las visibles


class TableroPaginas(tk.Canvas):
    """Dibuja las páginas del PDF. No decide nada: avisa los clics a la vista."""

    def __init__(self, master, al_clic_pagina, al_vacio, al_cambiar_zoom=None) -> None:
        """
        al_clic_pagina: (indice, con_shift) el usuario hizo clic en una página.
        al_vacio:       () hizo clic en la zona vacía (para pedir un PDF).
        """
        super().__init__(
            master,
            bg=tema.FONDO_VISOR,
            highlightthickness=0,
            bd=0,
            yscrollincrement=40,
            takefocus=1,
        )
        self._al_clic_pagina = al_clic_pagina
        self._al_vacio = al_vacio
        self._al_cambiar_zoom = al_cambiar_zoom
        self._zoom = 1.0

        self._doc = None
        self._total = 0
        self._pil = {}        # indice -> miniatura (imagen de Pillow)
        self._fotos = {}      # (indice, apagada) -> foto de Tk (hay que guardarlas o Tk las borra)
        self._icono_vacio = None

        self._grupo_de = None   # {indice: número de archivo}; None = todavía no hay reparto
        self._marcadas = None   # conjunto de índices marcados; None = no se está eligiendo

        self._columnas = 1
        self._x0 = MARGEN
        self._region = None
        self._barra = None
        self._congelado = False
        self._id_dibujo = None
        self._cursor = ""

        self._fuente_numero = tkfont.Font(family="Segoe UI", size=10)
        self._fuente_insignia = tkfont.Font(family="Segoe UI", size=9, weight="bold")
        self._fuente_titulo = tkfont.Font(family="Segoe UI", size=13)
        self._fuente_detalle = tkfont.Font(family="Segoe UI", size=10)

        self.bind("<Configure>", lambda _evento: self._programar_dibujo())
        self.bind("<ButtonPress-1>", self._al_presionar)
        self.bind("<Motion>", self._al_mover_mouse)
        self.bind("<MouseWheel>", self._rueda)
        self.bind("<Button-4>", self._rueda)
        self.bind("<Button-5>", self._rueda)

    # ------------------------------------------------------------ conexión

    def conectar_barra(self, barra) -> None:
        self._barra = barra
        barra.configure(command=self.yview)
        self.configure(yscrollcommand=self._al_desplazar)

    def _al_desplazar(self, inicio, fin) -> None:
        if self._barra is not None:
            self._barra.set(inicio, fin)
        self._programar_dibujo()

    def establecer_documento(self, doc) -> None:
        """Cambia el PDF que se muestra (None = ninguno). La vista sigue siendo la dueña del documento."""
        self._doc = doc
        self._total = doc.page_count if doc is not None else 0
        self._pil.clear()
        self._fotos.clear()
        self._grupo_de = None
        self._marcadas = None
        self.yview_moveto(0)
        self._programar_dibujo()

    def mostrar(self, grupo_de, marcadas) -> None:
        """Cambia cómo se ven las tarjetas (ver el principio del archivo)."""
        self._grupo_de = grupo_de
        self._marcadas = marcadas
        self._programar_dibujo()

    def congelar(self, valor: bool) -> None:
        """Mientras está congelado no se leen más páginas del PDF (otro hilo lo está usando)."""
        self._congelado = valor
        if not valor:
            self._programar_dibujo()

    def _rueda(self, evento):
        if evento.state & 0x4:  # Ctrl + rueda: acercar o alejar
            if evento.num == 4:
                paso = 0.1
            elif evento.num == 5:
                paso = -0.1
            else:
                paso = 0.1 if evento.delta > 0 else -0.1
            self.cambiar_zoom(paso)
            return "break"

        if evento.num == 4:
            sentido = 1
        elif evento.num == 5:
            sentido = -1
        else:
            sentido = 1 if evento.delta > 0 else -1
        self.yview_scroll(-sentido * 3, "units")
        return "break"

    def cambiar_zoom(self, paso: float) -> None:
        """Ajusta el tamaño de las tarjetas y sus miniaturas."""
        nuevo = round(max(0.6, min(1.8, self._zoom + paso)), 1)
        if nuevo == self._zoom:
            return
        posicion = self.yview()[0]
        self._zoom = nuevo
        self._pil.clear()
        self._fotos.clear()
        self._icono_vacio = None
        self._region = None
        self._actualizar_fuentes()
        self.yview_moveto(posicion)
        self._programar_dibujo()
        if self._al_cambiar_zoom is not None:
            self._al_cambiar_zoom(self._zoom)

    def restablecer_zoom(self) -> None:
        """Vuelve al tamaño predeterminado (100 %)."""
        self.cambiar_zoom(1.0 - self._zoom)

    def _m(self, medida: int) -> int:
        return max(1, round(medida * self._zoom))

    def _actualizar_fuentes(self) -> None:
        self._fuente_numero.configure(size=self._m(10))
        self._fuente_insignia.configure(size=self._m(9))
        self._fuente_titulo.configure(size=self._m(13))
        self._fuente_detalle.configure(size=self._m(10))

    # ------------------------------------------------------------ medidas

    def _calcular(self) -> None:
        ancho = max(self.winfo_width(), 1)
        margen, sep_x = self._m(MARGEN), self._m(SEP_X)
        ancho_tarjeta, alto_tarjeta = self._m(ANCHO), self._m(ALTO)
        sep_y = self._m(SEP_Y)
        self._columnas = max(1, (ancho - 2 * margen + sep_x) // (ancho_tarjeta + sep_x))
        usado = self._columnas * ancho_tarjeta + (self._columnas - 1) * sep_x
        self._x0 = max(margen, (ancho - usado) // 2)  # centrada
        filas = max(1, math.ceil(self._total / self._columnas))
        alto = 2 * margen + filas * alto_tarjeta + (filas - 1) * sep_y
        region = (0, 0, ancho, max(alto, self.winfo_height()))
        if region != self._region:
            self._region = region
            self.configure(scrollregion=region)

    def _posicion(self, i: int):
        """Esquina superior izquierda de la tarjeta i."""
        fila, columna = divmod(i, self._columnas)
        return (
            self._x0 + columna * (self._m(ANCHO) + self._m(SEP_X)),
            self._m(MARGEN) + fila * (self._m(ALTO) + self._m(SEP_Y)),
        )

    def _indice_en(self, x: float, y: float):
        """Página que hay en el punto (x, y) del lienzo, o None."""
        ancho_tarjeta, alto_tarjeta = self._m(ANCHO), self._m(ALTO)
        sep_x, sep_y = self._m(SEP_X), self._m(SEP_Y)
        dx, dy = x - self._x0, y - self._m(MARGEN)
        if dx < 0 or dy < 0:
            return None
        columna, resto_x = divmod(dx, ancho_tarjeta + sep_x)
        fila, resto_y = divmod(dy, alto_tarjeta + sep_y)
        if resto_x > ancho_tarjeta or resto_y > alto_tarjeta or columna >= self._columnas:
            return None
        i = int(fila) * self._columnas + int(columna)
        return i if i < self._total else None

    def _visibles(self):
        arriba = self.canvasy(0)
        abajo = self.canvasy(self.winfo_height())
        fila_0 = max(0, int((arriba - self._m(MARGEN)) // (self._m(ALTO) + self._m(SEP_Y))))
        fila_1 = int((abajo - self._m(MARGEN)) // (self._m(ALTO) + self._m(SEP_Y)))
        return range(fila_0 * self._columnas, min(self._total, (fila_1 + 1) * self._columnas))

    # ------------------------------------------------------------ dibujo

    def _programar_dibujo(self) -> None:
        """Junta varios avisos seguidos (scroll, tamaño, cambios) en un solo dibujo."""
        if self._id_dibujo is None:
            self._id_dibujo = self.after_idle(self._dibujar)

    def _dibujar(self) -> None:
        self._id_dibujo = None
        if not self.winfo_exists():
            return
        self.delete("all")
        self._calcular()
        if self._doc is None or self._total == 0:
            self._dibujar_vacio()
            return
        if len(self._pil) > MAX_EN_MEMORIA:  # se vacía aquí, antes de dibujar, para no perder fotos en uso
            self._pil.clear()
            self._fotos.clear()
        for i in self._visibles():
            self._dibujar_tarjeta(i)

    def _dibujar_vacio(self) -> None:
        ancho, alto = max(self.winfo_width(), 1), max(self.winfo_height(), 1)
        if self._icono_vacio is None:
            imagen = graficos.imagen_icono("archivo_mas", 56, tema.ICONO_ZONA, grosor=1.6)
            lado = self._m(56)
            imagen = imagen.resize((lado, lado), Image.Resampling.LANCZOS)
            self._icono_vacio = ImageTk.PhotoImage(imagen)
        self.create_image(ancho / 2, alto / 2 - self._m(44), image=self._icono_vacio)
        self.create_text(
            ancho / 2, alto / 2 + self._m(6), text="Elige un PDF para dividirlo",
            font=self._fuente_titulo, fill=tema.TEXTO,
        )
        self.create_text(
            ancho / 2, alto / 2 + self._m(34), text="Haz clic aquí o usa el botón «Cambiar PDF»",
            font=self._fuente_detalle, fill=tema.TEXTO_SUAVE,
        )

    def _foto(self, i: int, apagada: bool):
        """Miniatura lista para el lienzo. Las páginas apagadas se ven más claras."""
        clave = (i, apagada)
        if clave not in self._fotos:
            if i not in self._pil:
                if self._congelado:
                    return None  # el PDF está en uso por otro hilo: se dibuja el cuadro vacío
                self._pil[i] = nucleo.miniatura(
                    self._doc, i, self._m(MINI_ANCHO), self._m(MINI_ALTO)
                )
            imagen = self._pil[i]
            if apagada:
                imagen = Image.blend(imagen, Image.new("RGB", imagen.size, tema.PAGINA_APAGADA), 0.6)
            self._fotos[clave] = ImageTk.PhotoImage(imagen)
        return self._fotos[clave]

    def _dibujar_tarjeta(self, i: int) -> None:
        x, y = self._posicion(i)
        ancho, alto = self._m(ANCHO), self._m(ALTO)
        arriba = self._m(ARRIBA)
        mini_ancho, mini_alto = self._m(MINI_ANCHO), self._m(MINI_ALTO)
        archivo = self._grupo_de.get(i) if self._grupo_de is not None else None
        fuera = self._grupo_de is not None and archivo is None
        marcada = self._marcadas is not None and i in self._marcadas

        if archivo is not None:
            borde, suave = tema.COLORES_ARCHIVO[(archivo - 1) % len(tema.COLORES_ARCHIVO)]
        elif marcada:
            borde, suave = tema.ACENTO, tema.ACENTO_SUAVE
        else:
            borde, suave = tema.TARJETA_BORDE, tema.TARJETA
        destacada = archivo is not None or marcada
        self._rect_redondeado(
            x, y, x + ancho, y + alto, self._m(RADIO),
            fill=tema.PAGINA_APAGADA if fuera else suave,
            outline=borde, width=self._m(2 if destacada else 1),
        )

        # Miniatura (o un cuadro gris mientras no se puede leer).
        foto = self._foto(i, fuera)
        centro_x, centro_y = x + ancho / 2, y + arriba + mini_alto / 2
        if foto is not None:
            self.create_image(centro_x, centro_y, image=foto)
            mitad_x, mitad_y = foto.width() / 2, foto.height() / 2
            self.create_rectangle(
                centro_x - mitad_x, centro_y - mitad_y, centro_x + mitad_x, centro_y + mitad_y,
                outline=tema.BORDE_PAGINA,
            )
        else:
            self.create_rectangle(
                centro_x - mini_ancho / 2, centro_y - mini_alto / 2,
                centro_x + mini_ancho / 2, centro_y + mini_alto / 2,
                fill=tema.FONDO_VISOR, outline=tema.BORDE_PAGINA,
            )

        # Insignia de arriba a la izquierda.
        if archivo is not None:
            self._insignia(x + self._m(18), y + self._m(18), borde, str(archivo))
            self.create_text(
                x + self._m(34), y + self._m(18), text=f"Archivo {archivo}", anchor="w",
                font=self._fuente_insignia, fill=borde,
            )
        elif fuera:
            self.create_text(
                x + self._m(14), y + self._m(18), text="No se incluye", anchor="w",
                font=self._fuente_detalle, fill=tema.TEXTO_DESACTIVADO,
            )
        elif self._marcadas is not None:
            self._casilla(x + self._m(18), y + self._m(18), marcada)

        # Número de página, abajo.
        self.create_text(
            x + ancho / 2, y + alto - self._m(14), text=str(i + 1), font=self._fuente_numero,
            fill=tema.TEXTO_DESACTIVADO if fuera else tema.TEXTO,
        )

    def _insignia(self, cx: float, cy: float, color: str, texto: str) -> None:
        radio = self._m(RADIO_INSIGNIA)
        self.create_oval(
            cx - radio, cy - radio, cx + radio, cy + radio,
            fill=color, outline=color,
        )
        self.create_text(cx, cy, text=texto, font=self._fuente_insignia, fill=tema.BLANCO)

    def _casilla(self, cx: float, cy: float, marcada: bool) -> None:
        """Círculo vacío o con visto (página sin marcar / marcada)."""
        color = tema.ACENTO if marcada else tema.BORDE_PUNTEADO
        radio = self._m(RADIO_INSIGNIA)
        self.create_oval(
            cx - radio, cy - radio, cx + radio, cy + radio,
            fill=tema.ACENTO if marcada else tema.BLANCO, outline=color, width=self._m(2),
        )
        if marcada:
            self.create_line(
                cx - self._m(5), cy, cx - self._m(1), cy + self._m(4),
                cx + self._m(6), cy - self._m(4),
                fill=tema.BLANCO, width=self._m(2), capstyle="round", joinstyle="round",
            )

    def _rect_redondeado(self, x0, y0, x1, y1, r, **opciones):
        puntos = [
            x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r,
            x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1,
            x0, y1, x0, y1 - r, x0, y0 + r, x0, y0,
        ]
        return self.create_polygon(puntos, smooth=True, **opciones)

    # ------------------------------------------------------------ mouse

    def _al_presionar(self, evento) -> None:
        self.focus_set()
        if self._doc is None:
            self._al_vacio()
            return
        i = self._indice_en(self.canvasx(evento.x), self.canvasy(evento.y))
        if i is not None:
            self._al_clic_pagina(i, bool(evento.state & 0x1))  # 0x1 = Shift

    def _al_mover_mouse(self, evento) -> None:
        if self._doc is None:
            cursor = "hand2"
        elif self._marcadas is not None and self._indice_en(self.canvasx(evento.x), self.canvasy(evento.y)) is not None:
            cursor = "hand2"
        else:
            cursor = ""
        if cursor != self._cursor:
            self._cursor = cursor
            self.configure(cursor=cursor)

    def destroy(self) -> None:
        if self._id_dibujo is not None:
            try:
                self.after_cancel(self._id_dibujo)
            except Exception:
                pass
            self._id_dibujo = None
        super().destroy()
