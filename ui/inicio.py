import customtkinter as ctk
from PIL import Image

from ui import graficos, tema
from ui.recursos import ruta_recurso


class ZonaInicio(ctk.CTkFrame):
    """Caja central de la pantalla de inicio (cuando aún no hay un PDF abierto)."""

    ANCHO = 400
    ALTO = 270
    RADIO = 16

    def __init__(self, master, al_hacer_clic):
        super().__init__(
            master,
            width=self.ANCHO,
            height=self.ALTO,
            corner_radius=self.RADIO,
            fg_color=tema.ZONA,
        )
        self._al_hacer_clic = al_hacer_clic

        self._borde = ctk.CTkLabel(
            self,
            text="",
            image=graficos.borde_punteado(
                self.ANCHO, self.ALTO, self.RADIO, tema.BORDE_PUNTEADO
            ),
        )
        self._borde.place(x=0, y=0)

        self._icono = ctk.CTkLabel(self, text="", image=self._cargar_logo())
        self._icono.place(relx=0.5, rely=0.32, anchor="center")

        self._titulo = ctk.CTkLabel(
            self,
            text="Abre un PDF para empezar",
            font=ctk.CTkFont(size=18),
            text_color=tema.TEXTO,
        )
        self._titulo.place(relx=0.5, rely=0.58, anchor="center")

        self._detalle = ctk.CTkLabel(
            self,
            text="Haz clic aquí o usa el botón Abrir PDF",
            font=ctk.CTkFont(size=13),
            text_color=tema.TEXTO_SUAVE,
            wraplength=340,
        )
        self._detalle.place(relx=0.5, rely=0.70, anchor="center")

        for widget in (self, self._borde, self._icono, self._titulo, self._detalle):
            widget.bind("<Button-1>", lambda _evento: self._al_hacer_clic())
            try:
                widget.configure(cursor="hand2")
            except Exception:
                pass  # el cursor es solo un detalle visual

    @staticmethod
    def _cargar_logo():
        """Carga el logotipo de assets/logo.png; si falla, usa el icono dibujado."""
        try:
            nombre = "logo_oscuro.png" if tema.MODO == "dark" else "logo.png"  # blanco en modo oscuro
            logo = Image.open(ruta_recurso("assets", nombre)).convert("RGBA")
            return ctk.CTkImage(light_image=logo, dark_image=logo, size=(84, 84))
        except Exception:
            return graficos.crear_icono("archivo_mas", 56, tema.ICONO_ZONA, grosor=1.6)
