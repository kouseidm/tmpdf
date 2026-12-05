import os
from datetime import date, datetime, timedelta
from tkinter import messagebox

import customtkinter as ctk
from PIL import Image

from core import ajustes
from ui import graficos, tema
from ui.recursos import ruta_recurso

MESES = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")


def texto_fecha(fecha_iso: str) -> str:
    """Convierte una fecha ISO en "Hoy", "Ayer" o "12 nov 2026" ("" si no es válida)."""
    try:
        dia = datetime.fromisoformat(fecha_iso).date()
    except (ValueError, TypeError):
        return ""
    hoy = date.today()
    if dia == hoy:
        return "Hoy"
    if dia == hoy - timedelta(days=1):
        return "Ayer"
    return f"{dia.day} {MESES[dia.month - 1]} {dia.year}"


def _recortar(texto: str, maximo: int, por_el_final: bool = False) -> str:
    """Recorta `texto` con "..." si pasa de `maximo` letras.

    Con `por_el_final` se recorta el comienzo (sirve para carpetas: se ve el final de la ruta).
    """
    if len(texto) <= maximo:
        return texto
    if por_el_final:
        return "..." + texto[-(maximo - 3):]
    return texto[: maximo - 3] + "..."


class ZonaInicio(ctk.CTkFrame):
    """Caja central de la pantalla de inicio (cuando aún no hay un PDF abierto).

    Sin archivos recientes muestra el recuadro punteado "Abre un PDF para empezar".
    Con recientes muestra la lista para abrirlos con un clic.
    """

    ANCHO = 400
    ALTO = 270
    RADIO = 16

    # Tamaños de la vista con lista de recientes
    ANCHO_LISTA = 560
    ALTO_CABECERA = 56
    ALTO_PIE = 96
    ALTO_FILA = 70
    ALTO_MINIMO_LISTA = 330
    MARGEN_VERTICAL = 30  # aire entre la caja y el borde del panel

    def __init__(self, master, al_hacer_clic, al_abrir_reciente, al_quitar_reciente):
        """
        al_hacer_clic:      () abre el diálogo "Abrir PDF".
        al_abrir_reciente:  (ruta) abre ese PDF (debe usar App._abrir_ruta).
        al_quitar_reciente: (ruta) quita ese PDF de la lista de recientes.
        """
        super().__init__(
            master,
            width=self.ANCHO,
            height=self.ALTO,
            corner_radius=self.RADIO,
            fg_color=tema.ZONA,
        )
        self._al_hacer_clic = al_hacer_clic
        self._al_abrir_reciente = al_abrir_reciente
        self._al_quitar_reciente = al_quitar_reciente
        self._recientes = []
        self._en_modo_lista = False

        # Con tamaño fijo: el alto se calcula a mano (ver _calcular_alto)
        self.pack_propagate(False)
        self.grid_propagate(False)

        # Si cambia el tamaño de la ventana, se vuelve a ajustar el alto de la lista
        master.bind("<Configure>", self._al_cambiar_tamano, add="+")

        self.refrescar()

    # ------------------------------------------------------------ refrescar

    def refrescar(self) -> None:
        """Vuelve a leer la lista de recientes y redibuja la caja."""
        if not self.winfo_exists():
            return
        for hijo in self.winfo_children():
            hijo.destroy()

        self._recientes = ajustes.leer_recientes()
        self._en_modo_lista = bool(self._recientes)
        if self._en_modo_lista:
            self._construir_lista()
            # Cuando la ventana ya está dibujada, se ajusta el alto al panel real
            self.after(60, self._al_cambiar_tamano)
        else:
            self._construir_vacio()

    def _refrescar_diferido(self) -> None:
        """Refresca un instante después: así no se destruye un botón en medio de su clic."""
        self.after(150, self.refrescar)

    def _al_cambiar_tamano(self, _evento=None) -> None:
        if not self._en_modo_lista or not self.winfo_exists():
            return
        alto = self._calcular_alto()
        if int(self.cget("height")) != alto:
            self.configure(height=alto)

    def _calcular_alto(self) -> int:
        """Alto de la caja con lista: lo que ocupa el contenido, sin pasar del panel."""
        natural = (
            self.ALTO_CABECERA + self.ALTO_PIE + len(self._recientes) * self.ALTO_FILA + 12
        )
        disponible = self.master.winfo_height() - 2 * self.MARGEN_VERTICAL
        if disponible <= 1:  # la ventana todavía no se dibujó
            disponible = 560
        return int(max(self.ALTO_MINIMO_LISTA, min(natural, disponible)))

    # ------------------------------------------------------ vista sin recientes

    def _construir_vacio(self) -> None:
        self.configure(width=self.ANCHO, height=self.ALTO, border_width=0)

        borde = ctk.CTkLabel(
            self,
            text="",
            image=graficos.borde_punteado(
                self.ANCHO, self.ALTO, self.RADIO, tema.BORDE_PUNTEADO
            ),
        )
        borde.place(x=0, y=0)

        icono = ctk.CTkLabel(self, text="", image=self._cargar_logo())
        icono.place(relx=0.5, rely=0.32, anchor="center")

        titulo = ctk.CTkLabel(
            self,
            text="Abre un PDF para empezar",
            font=ctk.CTkFont(size=18),
            text_color=tema.TEXTO,
        )
        titulo.place(relx=0.5, rely=0.58, anchor="center")

        detalle = ctk.CTkLabel(
            self,
            text="Haz clic aquí o usa el botón Abrir PDF",
            font=ctk.CTkFont(size=13),
            text_color=tema.TEXTO_SUAVE,
            wraplength=340,
        )
        detalle.place(relx=0.5, rely=0.70, anchor="center")

        for widget in (self, borde, icono, titulo, detalle):
            widget.bind("<Button-1>", lambda _evento: self._al_hacer_clic())
            try:
                widget.configure(cursor="hand2")
            except Exception:
                pass  # el cursor es solo un detalle visual

    # ------------------------------------------------------ vista con recientes

    def _construir_lista(self) -> None:
        self.configure(
            width=self.ANCHO_LISTA,
            height=self._calcular_alto(),
            border_width=1,
            border_color=tema.TARJETA_BORDE,
        )

        # Cabecera
        cabecera = ctk.CTkFrame(self, fg_color="transparent", height=self.ALTO_CABECERA)
        cabecera.pack(side="top", fill="x", padx=22, pady=(14, 0))
        ctk.CTkLabel(
            cabecera,
            text="Archivos recientes",
            font=ctk.CTkFont(size=18, weight="bold"),
            text_color=tema.TEXTO,
            anchor="w",
        ).pack(side="left", pady=(6, 0))

        # Pie (se coloca antes de la lista para que nunca quede tapado)
        pie = ctk.CTkFrame(self, fg_color="transparent")
        pie.pack(side="bottom", fill="x", padx=22, pady=(6, 14))
        ctk.CTkButton(
            pie,
            text="Abrir otro PDF...",
            height=36,
            corner_radius=8,
            font=ctk.CTkFont(size=13),
            fg_color=tema.ACENTO,
            hover_color=tema.ACENTO_FUERTE,
            text_color=tema.BLANCO,
            command=self._al_hacer_clic,
        ).pack(side="top", fill="x")
        ctk.CTkButton(
            pie,
            text="Borrar historial",
            height=24,
            width=110,
            corner_radius=6,
            font=ctk.CTkFont(size=12, underline=True),
            fg_color="transparent",
            hover_color=tema.BOTON_HOVER,
            text_color=tema.TEXTO_SUAVE,
            command=self._borrar_historial,
        ).pack(side="top", pady=(8, 0))

        # Lista con scroll
        lista = ctk.CTkScrollableFrame(
            self,
            fg_color="transparent",
            scrollbar_button_color=tema.BOTON_BORDE,
            scrollbar_button_hover_color=tema.TEXTO_DESACTIVADO,
        )
        lista.pack(side="top", fill="both", expand=True, padx=(16, 10), pady=(4, 0))
        for registro in self._recientes:
            self._crear_fila(lista, registro)

    def _crear_fila(self, padre, registro: dict) -> None:
        ruta = registro["ruta"]
        existe = os.path.exists(ruta)  # solo se comprueba que exista (no se abre el PDF)
        color_nombre = tema.TEXTO if existe else tema.TEXTO_DESACTIVADO
        color_detalle = tema.TEXTO_SUAVE if existe else tema.TEXTO_DESACTIVADO

        fila = ctk.CTkFrame(
            padre,
            fg_color=tema.TARJETA,
            border_width=1,
            border_color=tema.TARJETA_BORDE,
            corner_radius=10,
            height=self.ALTO_FILA - 8,
        )
        fila.pack(fill="x", padx=(0, 4), pady=3)
        fila.grid_columnconfigure(0, weight=1)

        nombre = ctk.CTkLabel(
            fila,
            text=_recortar(os.path.basename(ruta) or ruta, 38),
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=color_nombre,
            anchor="w",
        )
        nombre.grid(row=0, column=0, sticky="w", padx=(14, 6), pady=(10, 0))

        carpeta = ctk.CTkLabel(
            fila,
            text=_recortar(os.path.dirname(ruta) or ruta, 46, por_el_final=True),
            font=ctk.CTkFont(size=11),
            text_color=color_detalle,
            anchor="w",
        )
        carpeta.grid(row=1, column=0, sticky="w", padx=(14, 6), pady=(0, 10))

        textos = [nombre, carpeta]
        fecha = texto_fecha(registro["fecha"])
        if existe:
            etiqueta_fecha = ctk.CTkLabel(
                fila, text=fecha, font=ctk.CTkFont(size=12), text_color=color_detalle
            )
            etiqueta_fecha.grid(row=0, column=1, rowspan=2, sticky="e", padx=(6, 4))
            textos.append(etiqueta_fecha)
        else:
            etiqueta_fecha = ctk.CTkLabel(
                fila, text=fecha, font=ctk.CTkFont(size=12), text_color=color_detalle
            )
            etiqueta_fecha.grid(row=0, column=1, sticky="e", padx=(6, 4), pady=(10, 0))
            nota = ctk.CTkLabel(
                fila,
                text="No encontrado",
                font=ctk.CTkFont(size=11),
                text_color=tema.PELIGRO,
            )
            nota.grid(row=1, column=1, sticky="e", padx=(6, 4), pady=(0, 10))
            textos += [etiqueta_fecha, nota]

        quitar = ctk.CTkButton(
            fila,
            text="\u00d7",  # el signo ×
            width=26,
            height=26,
            corner_radius=13,
            font=ctk.CTkFont(size=16),
            fg_color="transparent",
            hover_color=tema.BOTON_HOVER,
            text_color=tema.TEXTO_SUAVE,
            command=lambda r=ruta: self._quitar(r),
        )
        quitar.grid(row=0, column=2, rowspan=2, sticky="e", padx=(2, 10))

        # Clic y resalte al pasar el mouse (la "x" tiene su propio clic)
        for widget in (fila, *textos):
            widget.bind("<Button-1>", lambda _evento, r=ruta, e=existe: self._clic_fila(r, e))
            widget.bind("<Enter>", lambda _evento, f=fila: f.configure(fg_color=tema.BOTON_HOVER))
            widget.bind("<Leave>", lambda _evento, f=fila: self._salir_de_fila(f))
            try:
                widget.configure(cursor="hand2")
            except Exception:
                pass  # el cursor es solo un detalle visual

    @staticmethod
    def _salir_de_fila(fila) -> None:
        """Quita el resalte solo si el mouse salió de verdad de la fila (no si pasó a un hijo)."""
        try:
            debajo = fila.winfo_containing(fila.winfo_pointerx(), fila.winfo_pointery())
            if debajo is not None and str(debajo).startswith(str(fila)):
                return
            fila.configure(fg_color=tema.TARJETA)
        except Exception:
            pass  # la fila pudo haberse destruido

    # --------------------------------------------------------------- acciones

    def _clic_fila(self, ruta: str, existe: bool) -> None:
        """Abre el reciente; si el archivo ya no existe, avisa y ofrece quitarlo."""
        if existe and os.path.exists(ruta):
            self._al_abrir_reciente(ruta)
            return
        quitar = messagebox.askyesno(
            "TmPDF",
            f"No se encontró el archivo:\n\n{ruta}\n\n"
            "Puede que lo hayan movido o borrado.\n¿Quieres quitarlo de la lista?",
            parent=self,
        )
        if quitar:
            self._quitar(ruta)

    def _quitar(self, ruta: str) -> None:
        self._al_quitar_reciente(ruta)
        self._refrescar_diferido()

    def _borrar_historial(self) -> None:
        confirmar = messagebox.askyesno(
            "TmPDF",
            "¿Borrar la lista de archivos recientes?\n\n"
            "Los PDF no se borran, solo se quitan de esta lista.",
            parent=self,
        )
        if confirmar:
            ajustes.borrar_recientes()
            self._refrescar_diferido()

    @staticmethod
    def _cargar_logo():
        """Carga el logotipo de assets/logo.png; si falla, usa el icono dibujado."""
        try:
            nombre = "logo_oscuro.png" if tema.MODO == "dark" else "logo.png"  # blanco en modo oscuro
            logo = Image.open(ruta_recurso("assets", nombre)).convert("RGBA")
            return ctk.CTkImage(light_image=logo, dark_image=logo, size=(84, 84))
        except Exception:
            return graficos.crear_icono("archivo_mas", 56, tema.ICONO_ZONA, grosor=1.6)
