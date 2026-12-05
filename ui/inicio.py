"""Pantalla de inicio: archivos recientes en tarjetas (o el aviso «Abre un PDF» si no hay)."""
import os
import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk
from PIL import Image

from core import ajustes
from core.archivos import mostrar_en_explorador, texto_tiempo
from ui import graficos, tema
from ui.recursos import ruta_recurso

TITULO = "TMPDF"  # igual que el título de la ventana
PRINCIPALES = 5  # tarjetas que se ven en la pantalla principal (el resto, en «Ver todo»)


def _recortar_px(texto: str, fuente, ancho_max: int, por_el_final: bool = False) -> str:
    """Recorta `texto` con «...» para que quepa en `ancho_max` píxeles.

    Con `por_el_final` se corta el comienzo (en las rutas importa más el final).
    """
    if ancho_max <= 0:
        return "..."
    if fuente.measure(texto) <= ancho_max:
        return texto
    bajo, alto = 0, len(texto)  # búsqueda binaria: cuántas letras caben
    while bajo < alto:
        medio = (bajo + alto + 1) // 2
        trozo = "..." + texto[-medio:] if por_el_final else texto[:medio] + "..."
        if fuente.measure(trozo) <= ancho_max:
            bajo = medio
        else:
            alto = medio - 1
    if bajo == 0:
        return "..."
    return "..." + texto[-bajo:] if por_el_final else texto[:bajo] + "..."


class ZonaInicio(ctk.CTkFrame):
    """Pantalla de inicio (cuando aún no hay un PDF abierto).

    Con archivos recientes muestra una tarjeta por archivo; sin ellos, el aviso
    «Abre un PDF para empezar». Ocupa todo el panel central.
    """

    # Medidas del aviso sin recientes
    ANCHO_VACIO = 400
    ALTO_VACIO = 270
    RADIO = 16

    # Medidas de las tarjetas
    ALTO_TARJETA = 76
    SEPARACION = 8
    MARGEN = 44  # aire a los lados del contenido
    RESERVA_FIJA = 18 + 44 + 16 + 14 + 44  # icono PDF, huecos y botón «⋯» de la tarjeta

    def __init__(self, master, al_hacer_clic, al_abrir_reciente, al_quitar_reciente):
        """
        al_hacer_clic:      () abre el diálogo "Abrir PDF" (aviso sin recientes).
        al_abrir_reciente:  (ruta) abre ese PDF (debe usar App._abrir_ruta).
        al_quitar_reciente: (ruta) quita ese PDF de la lista de recientes.
        """
        super().__init__(master, corner_radius=0, fg_color=tema.INICIO_FONDO)
        self._al_hacer_clic = al_hacer_clic
        self._al_abrir_reciente = al_abrir_reciente
        self._al_quitar_reciente = al_quitar_reciente
        self._recientes = []
        self._ver_todo = False

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

    # ------------------------------------------------------------ refrescar

    def refrescar(self) -> None:
        """Vuelve a leer la lista de recientes y redibuja (siempre en la vista principal)."""
        self._ver_todo = False
        self._redibujar()

    def _redibujar(self) -> None:
        if not self.winfo_exists():
            return
        for hijo in self.winfo_children():
            hijo.destroy()

        self._recientes = ajustes.leer_recientes()
        if not self._recientes:
            self._ver_todo = False
            self._construir_vacio()
        else:
            self._construir_lista()

    def _redibujar_diferido(self) -> None:
        """Redibuja un instante después: así no se destruye un botón en medio de su clic."""
        self.after(150, self._redibujar)

    # ------------------------------------------------------ vista sin recientes

    def _construir_vacio(self) -> None:
        caja = ctk.CTkFrame(
            self,
            width=self.ANCHO_VACIO,
            height=self.ALTO_VACIO,
            corner_radius=self.RADIO,
            fg_color=tema.TARJETA_INICIO,
        )
        caja.pack_propagate(False)
        caja.place(relx=0.5, rely=0.5, anchor="center")

        borde = ctk.CTkLabel(
            caja,
            text="",
            image=graficos.borde_punteado(
                self.ANCHO_VACIO, self.ALTO_VACIO, self.RADIO, tema.BORDE_PUNTEADO
            ),
        )
        borde.place(x=0, y=0)

        icono = ctk.CTkLabel(caja, text="", image=self._cargar_logo())
        icono.place(relx=0.5, rely=0.32, anchor="center")

        titulo = ctk.CTkLabel(
            caja,
            text="Abre un PDF para empezar",
            font=ctk.CTkFont(size=18),
            text_color=tema.TEXTO,
        )
        titulo.place(relx=0.5, rely=0.58, anchor="center")

        detalle = ctk.CTkLabel(
            caja,
            text="Haz clic aquí o usa el botón Abrir PDF",
            font=ctk.CTkFont(size=13),
            text_color=tema.TEXTO_SUAVE,
            wraplength=340,
        )
        detalle.place(relx=0.5, rely=0.70, anchor="center")

        for widget in (caja, borde, icono, titulo, detalle):
            widget.bind("<Button-1>", lambda _evento: self._al_hacer_clic())
            try:
                widget.configure(cursor="hand2")
            except Exception:
                pass  # el cursor es solo un detalle visual

    # ------------------------------------------------------ vista con recientes

    def _construir_lista(self) -> None:
        self._crear_encabezado()

        if self._ver_todo:
            cuerpo = ctk.CTkScrollableFrame(
                self,
                fg_color="transparent",
                corner_radius=0,
                scrollbar_button_color=tema.BOTON_BORDE,
                scrollbar_button_hover_color=tema.TEXTO_DESACTIVADO,
            )
            mostrados = self._recientes
        else:
            cuerpo = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
            mostrados = self._recientes[:PRINCIPALES]
        cuerpo.grid(row=1, column=0, sticky="nsew", padx=(self.MARGEN, self.MARGEN - 8), pady=(6, 0))

        icono_pdf = graficos.crear_icono_pdf(
            44, tema.TEXTO, tema.TARJETA_INICIO
        )
        icono_pdf_apagado = graficos.crear_icono_pdf(
            44, tema.TEXTO_DESACTIVADO, tema.TARJETA_INICIO
        )
        for registro in mostrados:
            self._crear_tarjeta(cuerpo, registro, icono_pdf, icono_pdf_apagado)

        # Pie: borrar historial
        pie = ctk.CTkFrame(self, fg_color="transparent", height=44)
        pie.grid(row=2, column=0, sticky="ew", padx=self.MARGEN - 6, pady=(4, 12))
        ctk.CTkButton(
            pie,
            text="Borrar historial",
            image=graficos.crear_icono("papelera", 15, tema.TEXTO_SUAVE),
            compound="left",
            height=30,
            corner_radius=8,
            font=ctk.CTkFont(size=13),
            fg_color="transparent",
            hover_color=tema.BOTON_HOVER,
            text_color=tema.TEXTO_SUAVE,
            command=self._borrar_historial,
        ).pack(side="left")

    def _crear_encabezado(self) -> None:
        encabezado = ctk.CTkFrame(self, fg_color="transparent")
        encabezado.grid(row=0, column=0, sticky="ew", padx=self.MARGEN, pady=(34, 12))

        ctk.CTkLabel(
            encabezado, text="", image=graficos.crear_icono("reloj", 30, tema.TEXTO, grosor=1.8)
        ).pack(side="left", padx=(0, 12))
        ctk.CTkLabel(
            encabezado,
            text="Todos los archivos recientes" if self._ver_todo else "Archivos recientes",
            font=ctk.CTkFont(size=26, weight="bold"),
            text_color=tema.TEXTO,
        ).pack(side="left")

        # Enlace de la derecha: «Ver todo →» o «← Volver»
        if self._ver_todo:
            enlace = ("Volver", "flecha_izquierda", "left", self._volver)
        elif len(self._recientes) > PRINCIPALES:
            enlace = ("Ver todo", "flecha_derecha", "right", self._ver_todos)
        else:
            return
        texto, icono, lado, comando = enlace
        ctk.CTkButton(
            encabezado,
            text=texto,
            image=graficos.crear_icono(icono, 18, tema.TEXTO_SUAVE),
            compound=lado,
            height=34,
            corner_radius=8,
            font=ctk.CTkFont(size=15),
            fg_color="transparent",
            hover_color=tema.BOTON_HOVER,
            text_color=tema.TEXTO_SUAVE,
            command=comando,
        ).pack(side="right")

    def _crear_tarjeta(self, padre, registro: dict, icono_pdf, icono_pdf_apagado) -> None:
        ruta = registro["ruta"]
        existe = os.path.exists(ruta)  # solo se comprueba que exista (no se abre el PDF)
        color_nombre = tema.TEXTO if existe else tema.TEXTO_DESACTIVADO
        color_detalle = tema.TEXTO_SUAVE if existe else tema.TEXTO_DESACTIVADO

        tarjeta = ctk.CTkFrame(
            padre,
            height=self.ALTO_TARJETA,
            corner_radius=12,
            fg_color=tema.TARJETA_INICIO,
            border_width=1,
            border_color=tema.TARJETA_INICIO_BORDE,
        )
        tarjeta.pack(fill="x", pady=(0, self.SEPARACION), padx=(0, 8))
        tarjeta.grid_propagate(False)  # alto fijo
        tarjeta.grid_rowconfigure(0, weight=1)
        tarjeta.grid_columnconfigure(1, weight=1)

        # 1. Icono PDF
        icono = ctk.CTkLabel(
            tarjeta, text="", image=icono_pdf if existe else icono_pdf_apagado
        )
        icono.grid(row=0, column=0, padx=(18, 16))

        # 2. Nombre y carpeta
        bloque_texto = ctk.CTkFrame(tarjeta, fg_color="transparent")
        bloque_texto.grid(row=0, column=1, sticky="w")
        nombre = ctk.CTkLabel(
            bloque_texto,
            text=os.path.basename(ruta) or ruta,
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=color_nombre,
            anchor="w",
        )
        nombre.pack(anchor="w")
        fila_ruta = ctk.CTkFrame(bloque_texto, fg_color="transparent")
        fila_ruta.pack(anchor="w", pady=(2, 0))
        icono_carpeta = ctk.CTkLabel(
            fila_ruta, text="", image=graficos.crear_icono("carpeta", 15, color_detalle, grosor=2.2)
        )
        icono_carpeta.pack(side="left", padx=(0, 6))
        carpeta = ctk.CTkLabel(
            fila_ruta,
            text=os.path.dirname(ruta) or ruta,
            font=ctk.CTkFont(size=13),
            text_color=color_detalle,
            anchor="w",
        )
        carpeta.pack(side="left")

        # 3. Tiempo desde la última apertura (y aviso si ya no existe)
        bloque_tiempo = ctk.CTkFrame(tarjeta, fg_color="transparent")
        bloque_tiempo.grid(row=0, column=2, padx=(14, 6), sticky="e")
        tiempo = ctk.CTkLabel(
            bloque_tiempo,
            text=texto_tiempo(registro["fecha"]),
            image=graficos.crear_icono("reloj", 16, color_detalle, grosor=2.0),
            compound="left",
            font=ctk.CTkFont(size=14),
            text_color=color_detalle,
        )
        tiempo.pack(anchor="e")
        elementos = [tarjeta, icono, bloque_texto, nombre, fila_ruta, icono_carpeta, carpeta,
                     bloque_tiempo, tiempo]
        if not existe:
            nota = ctk.CTkLabel(
                bloque_tiempo,
                text="No encontrado",
                font=ctk.CTkFont(size=12),
                text_color=tema.PELIGRO,
            )
            nota.pack(anchor="e")
            elementos.append(nota)

        # 4. Menú «⋯»
        boton = ctk.CTkButton(
            tarjeta,
            text="",
            image=graficos.crear_icono("puntos", 22, tema.TEXTO_SUAVE),
            width=38,
            height=38,
            corner_radius=19,
            fg_color="transparent",
            hover_color=tema.BOTON_HOVER,
            command=lambda: self._mostrar_menu(boton, ruta, existe),
        )
        boton.grid(row=0, column=3, padx=(0, 14))

        # Clic y resalte al pasar el mouse (el botón «⋯» tiene su propio clic)
        for widget in elementos:
            widget.bind("<Button-1>", lambda _evento: self._clic_tarjeta(ruta, existe))
            widget.bind("<Enter>", lambda _evento: tarjeta.configure(fg_color=tema.TARJETA_INICIO_HOVER))
            widget.bind("<Leave>", lambda _evento: self._salir_de_tarjeta(tarjeta))
            try:
                widget.configure(cursor="hand2")
            except Exception:
                pass  # el cursor es solo un detalle visual

        # Los textos se recortan según el ancho real de la tarjeta (y al cambiar el tamaño)
        datos = (tarjeta, bloque_tiempo, nombre, carpeta, os.path.basename(ruta) or ruta,
                 os.path.dirname(ruta) or ruta)
        tarjeta.bind("<Configure>", lambda _evento: self._ajustar_textos(datos), add="+")

    def _ajustar_textos(self, datos) -> None:
        """Recorta nombre y carpeta con «...» para que nunca tapen la hora ni el botón «⋯»."""
        tarjeta, bloque_tiempo, nombre, carpeta, texto_nombre, texto_carpeta = datos
        try:
            ancho = tarjeta.winfo_width()
            if ancho <= 1:
                return
            disponible = ancho - self.RESERVA_FIJA - bloque_tiempo.winfo_reqwidth() - 20
            fuente_nombre = nombre.cget("font")
            fuente_carpeta = carpeta.cget("font")
            nombre.configure(text=_recortar_px(texto_nombre, fuente_nombre, disponible))
            carpeta.configure(
                text=_recortar_px(texto_carpeta, fuente_carpeta, disponible - 24, por_el_final=True)
            )
        except tk.TclError:
            pass  # la tarjeta pudo haberse destruido

    @staticmethod
    def _salir_de_tarjeta(tarjeta) -> None:
        """Quita el resalte solo si el mouse salió de verdad (no si pasó a un elemento interno)."""
        try:
            debajo = tarjeta.winfo_containing(tarjeta.winfo_pointerx(), tarjeta.winfo_pointery())
            if debajo is not None and str(debajo).startswith(str(tarjeta)):
                return
            tarjeta.configure(fg_color=tema.TARJETA_INICIO)
        except Exception:
            pass  # la tarjeta pudo haberse destruido

    # --------------------------------------------------------------- acciones

    def _ver_todos(self) -> None:
        self._ver_todo = True
        self._redibujar_diferido()

    def _volver(self) -> None:
        self._ver_todo = False
        self._redibujar_diferido()

    def _clic_tarjeta(self, ruta: str, existe: bool) -> None:
        """Abre el reciente; si el archivo ya no existe, avisa y ofrece quitarlo."""
        if existe and os.path.exists(ruta):
            self._al_abrir_reciente(ruta)
            return
        quitar = messagebox.askyesno(
            TITULO,
            f"No se encontró el archivo:\n\n{ruta}\n\n"
            "Puede que lo hayan movido o borrado.\n¿Quieres quitarlo de la lista de recientes?",
            parent=self,
        )
        if quitar:
            self._quitar(ruta)

    def _mostrar_menu(self, boton, ruta: str, existe: bool) -> None:
        """Menú del botón «⋯»: abrir, mostrar en el explorador o quitar de recientes."""
        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="Abrir archivo", command=lambda: self._clic_tarjeta(ruta, existe))
        menu.add_command(
            label="Mostrar en el explorador de archivos",
            command=lambda: self._mostrar_en_explorador(ruta),
        )
        menu.add_separator()
        menu.add_command(label="Quitar de recientes", command=lambda: self._quitar(ruta))
        try:
            menu.tk_popup(boton.winfo_rootx(), boton.winfo_rooty() + boton.winfo_height())
        finally:
            menu.grab_release()

    def _mostrar_en_explorador(self, ruta: str) -> None:
        try:
            mostrar_en_explorador(ruta)
        except OSError as error:
            messagebox.showerror(
                TITULO, f"No se pudo abrir el explorador de archivos.\n\n{error}", parent=self
            )

    def _quitar(self, ruta: str) -> None:
        """Quita el PDF de la lista de recientes (el archivo NO se borra del disco)."""
        self._al_quitar_reciente(ruta)
        self._redibujar_diferido()

    def _borrar_historial(self) -> None:
        confirmar = messagebox.askyesno(
            TITULO,
            "¿Borrar la lista de archivos recientes?\n\n"
            "Los PDF no se borran, solo se quitan de esta lista.",
            parent=self,
        )
        if confirmar:
            ajustes.borrar_recientes()
            self._ver_todo = False
            self._redibujar_diferido()

    @staticmethod
    def _cargar_logo():
        """Carga el logotipo de assets/logo.png; si falla, usa el icono dibujado."""
        try:
            nombre = "logo_oscuro.png" if tema.MODO == "dark" else "logo.png"  # blanco en modo oscuro
            logo = Image.open(ruta_recurso("assets", nombre)).convert("RGBA")
            return ctk.CTkImage(light_image=logo, dark_image=logo, size=(84, 84))
        except Exception:
            return graficos.crear_icono("archivo_mas", 56, tema.ICONO_ZONA, grosor=1.6)
