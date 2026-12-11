"""Aviso «elige un PDF» con el mismo estilo en Unir, Dividir, Convertir y Comprimir.

Una caja centrada con borde punteado, el icono de archivo con «+», un título y
una línea de ayuda. Hay dos versiones con el mismo aspecto:
- `ZonaVacia`: widget de CustomTkinter (Convertir y Comprimir).
- `dibujar_en_lienzo`: dibuja la caja sobre un tkinter.Canvas (Unir y Dividir).
"""
from tkinter import font as tkfont

import customtkinter as ctk
from PIL import Image, ImageTk

from ui import graficos, tema
from ui.fuentes import FAMILIA

CAJA_ANCHO = 420
CAJA_ALTO = 240
RADIO = 16
Y_ICONO = 72
Y_TITULO = 140
Y_DETALLE = 170
Y_NOTA = 198


class ZonaVacia(ctk.CTkFrame):
    """Caja punteada que invita a elegir un archivo (todo ella responde al clic)."""

    def __init__(self, master, titulo: str, detalle: str, al_hacer_clic, nota: str = ""):
        super().__init__(
            master, width=CAJA_ANCHO, height=CAJA_ALTO, corner_radius=RADIO, fg_color=tema.ZONA
        )
        self.pack_propagate(False)

        borde = ctk.CTkLabel(
            self, text="",
            image=graficos.borde_punteado(CAJA_ANCHO, CAJA_ALTO, RADIO, tema.BORDE_PUNTEADO),
        )
        borde.place(x=0, y=0)
        icono = ctk.CTkLabel(
            self, text="",
            image=graficos.crear_icono("archivo_mas", 56, tema.ICONO_ZONA, grosor=1.6),
        )
        icono.place(relx=0.5, y=Y_ICONO, anchor="center")
        textos = [
            (titulo, 17, tema.TEXTO, Y_TITULO),
            (detalle, 13, tema.TEXTO_SUAVE, Y_DETALLE),
        ]
        if nota:
            textos.append((nota, 12, tema.TEXTO_SUAVE, Y_NOTA))
        elementos = [self, borde, icono]
        for texto, tamano, color, y in textos:
            etiqueta = ctk.CTkLabel(
                self, text=texto, font=ctk.CTkFont(size=tamano), text_color=color, wraplength=380
            )
            etiqueta.place(relx=0.5, y=y, anchor="center")
            elementos.append(etiqueta)

        for widget in elementos:
            widget.bind("<Button-1>", lambda _evento: al_hacer_clic())
            try:
                widget.configure(cursor="hand2")
            except Exception:
                pass  # el cursor es solo un detalle visual


def dibujar_en_lienzo(lienzo, titulo: str, detalle: str) -> None:
    """Dibuja la misma caja sobre `lienzo` (un Canvas con el método `_rect_redondeado`)."""
    ancho = max(lienzo.winfo_width(), 1)
    alto = max(lienzo.winfo_height(), 1)
    x0, y0 = (ancho - CAJA_ANCHO) / 2, (alto - CAJA_ALTO) / 2
    lienzo._rect_redondeado(
        x0, y0, x0 + CAJA_ANCHO, y0 + CAJA_ALTO, RADIO,
        fill=tema.ZONA, outline=tema.BORDE_PUNTEADO, width=2, dash=(6, 5),
    )
    # Las fuentes y la imagen se guardan en el lienzo (si no, Tk las borraría al dibujar)
    if getattr(lienzo, "_vacio_icono", None) is None:
        lienzo._vacio_icono = ImageTk.PhotoImage(
            graficos.imagen_icono("archivo_mas", 56, tema.ICONO_ZONA, grosor=1.6)
            .resize((56, 56), Image.Resampling.LANCZOS)
        )
        lienzo._vacio_fuentes = (
            tkfont.Font(family=FAMILIA, size=13),
            tkfont.Font(family=FAMILIA, size=10),
        )
    fuente_titulo, fuente_detalle = lienzo._vacio_fuentes
    centro = ancho / 2
    lienzo.create_image(centro, y0 + Y_ICONO, image=lienzo._vacio_icono)
    lienzo.create_text(centro, y0 + Y_TITULO, text=titulo, font=fuente_titulo, fill=tema.TEXTO)
    lienzo.create_text(
        centro, y0 + Y_DETALLE, text=detalle, font=fuente_detalle, fill=tema.TEXTO_SUAVE
    )
