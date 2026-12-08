import os
import tkinter as tk
import traceback
from tkinter import filedialog, messagebox

import customtkinter as ctk
from PIL import Image

from core import ajustes
from core import imprimir as impresion
from core.documento import DocumentoPDF, ErrorPDF
from ui import graficos, tema
from ui.comprimir_pdf import VistaComprimir
from ui.convertir_pdf import VistaConvertir
from ui.dividir_pdf import VistaDividir
from ui.imprimir_dialogo import DialogoImprimir
from ui.inicio import ZonaInicio
from ui.recursos import ruta_recurso
from ui.unir_pdfs import VistaUnir
from ui.vista_documento import VistaDocumento, _Tooltip

# (clave, texto, icono)
BOTONES = (
    ("abrir", "Abrir PDF", "carpeta"),
    ("unir", "Unir", "unir"),
    ("dividir", "Dividir", "dividir"),
    ("convertir", "Convertir", "convertir"),
    ("comprimir", "Comprimir", "comprimir"),
    ("organizar", "Organizar", "organizar"),
    ("guardar", "Guardar", "guardar"),
    ("guardar_como", "Guardar como", "guardar_como"),
    ("imprimir", "Imprimir", "imprimir"),
)

# Botones que solo tienen sentido con un PDF abierto.
NECESITAN_PDF = {"organizar", "guardar", "guardar_como", "imprimir"}

TITULO = "TMPDF"
ANCHO_BARRA = 220
ANCHO_COMPACTO = 64


class _AyudaCompacta(_Tooltip):
    def __init__(self, widget, texto, activa) -> None:
        super().__init__(widget, texto)
        self._activa = activa

    def _programar(self, _evento=None):
        if self._activa():
            super()._programar(_evento)


class App(ctk.CTk):
    """Ventana principal de TMPDF."""

    def __init__(self) -> None:
        super().__init__(fg_color=tema.FONDO)
        self.title(TITULO)
        self.geometry("1100x700")
        self.minsize(1000, 620)
        self._poner_icono_ventana()

        self.documento = None
        self.vista = None
        self.vista_unir = None  # pantalla de unir PDF (solo existe mientras está abierta)
        self.vista_dividir = None  # pantalla de dividir PDF (solo existe mientras está abierta)
        self.vista_convertir = None  # pantalla de convertir a PDF (solo existe mientras está abierta)
        self.vista_comprimir = None  # pantalla de comprimir PDF (solo existe mientras está abierta)
        self._dialogo_imprimir = None  # ventana de imprimir (solo existe mientras está abierta)
        self._botones = {}
        self._iconos = {}
        self._cambiando_modo = False  # evita doble clic en el botón de modo
        self._menu_compacto = False
        self._tirador_menu = None

        self.grid_columnconfigure(2, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._crear_barra_lateral()
        self._crear_panel_central()
        self._crear_tirador_menu()
        self._actualizar_botones()

        self.bind("<Control-o>", lambda _evento: self.abrir_pdf())
        self.bind("<Control-s>", lambda _evento: self.guardar())
        self.bind("<Control-S>", lambda _evento: self.guardar_como())  # Ctrl + Shift + S
        self.bind("<Control-p>", lambda _evento: self.imprimir())
        self.bind("<Control-z>", self._atajo_deshacer)
        self.bind("<Control-y>", self._atajo_rehacer)
        self.bind("<Control-Z>", self._atajo_rehacer)  # Ctrl + Shift + Z
        self.protocol("WM_DELETE_WINDOW", self._al_salir)
        self.report_callback_exception = self._error_inesperado

    def _poner_icono_ventana(self) -> None:
        """Pone el logotipo como icono de la ventana y de la barra de tareas."""
        try:
            import ctypes

            # Sin esto Windows agrupa la app con python.exe y muestra su icono
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("tmpdf.app")
        except Exception:
            pass  # solo existe en Windows
        ruta = ruta_recurso("assets", "icono.ico")
        try:
            self.iconbitmap(ruta)
            # CustomTkinter pone su icono por defecto a los 200 ms; lo reemplazamos después
            self.after(300, lambda: self._reintentar_icono(ruta))
        except Exception:
            pass  # el icono es solo un detalle visual

    def _reintentar_icono(self, ruta: str) -> None:
        try:
            self.iconbitmap(ruta)
        except Exception:
            pass

    # ------------------------------------------------------------ diseño

    def _cargar_logo_barra(self):
        """Logotipo horizontal para la barra (versión clara y oscura).

        Si falla, devuelve None y se muestra el texto TMPDF como antes.
        """
        try:
            # La barra lateral es oscura en los dos modos: siempre letras blancas
            nombre = "logo_horizontal_oscuro.png"
            imagen = Image.open(ruta_recurso("assets", nombre)).convert("RGBA")
            ancho = 120
            alto = round(ancho * imagen.height / imagen.width)
            self._logo_barra = ctk.CTkImage(
                light_image=imagen, dark_image=imagen, size=(ancho, alto)
            )
            return self._logo_barra
        except Exception:
            traceback.print_exc()  # se ve en la terminal de VS Code
            return None

    def _cargar_logo_compacto(self):
        try:
            imagen = Image.open(ruta_recurso("assets", "logo_oscuro.png")).convert("RGBA")
            self._logo_compacto = ctk.CTkImage(light_image=imagen, dark_image=imagen, size=(34, 34))
            return self._logo_compacto
        except Exception:
            traceback.print_exc()
            return None

    def _crear_barra_lateral(self) -> None:
        barra = ctk.CTkFrame(self, width=ANCHO_BARRA, corner_radius=0, fg_color=tema.BARRA_LATERAL)
        barra.grid(row=0, column=0, sticky="nsew")
        barra.pack_propagate(False)

        linea = ctk.CTkFrame(self, width=1, corner_radius=0, fg_color=tema.BARRA_LATERAL_LINEA)
        linea.grid(row=0, column=1, sticky="ns")
        self._barra_lateral = barra
        self._linea_lateral = linea
        self._etiquetas_barra = []

        logo = self._cargar_logo_barra()
        self._logo_completo = logo
        self._logo_reducido = self._cargar_logo_compacto()
        self._logo_etiqueta = ctk.CTkLabel(
            barra, text="" if logo else TITULO, image=logo,
            font=ctk.CTkFont(size=24, weight="bold"), text_color=tema.BARRA_TEXTO,
        )
        self._logo_etiqueta.pack(padx=14, pady=(22, 16))

        acciones = {
            "abrir": self.abrir_pdf,
            "unir": self.abrir_unir,
            "dividir": self.abrir_dividir,
            "convertir": self.abrir_convertir,
            "comprimir": self.abrir_comprimir,
            "organizar": self.organizar_paginas,
            "guardar": self.guardar,
            "guardar_como": self.guardar_como,
            "imprimir": self.imprimir,
        }

        for clave, texto, icono in BOTONES:
            normal = graficos.crear_icono(icono, 20, tema.BARRA_TEXTO)
            apagado = graficos.crear_icono(icono, 20, tema.BARRA_TEXTO_DESACTIVADO)
            self._iconos[clave] = (normal, apagado)

            boton = ctk.CTkButton(
                barra,
                text=texto,
                image=normal,
                compound="left",
                command=acciones[clave],
                height=40,
                corner_radius=8,
                anchor="w",
                border_width=0,
                fg_color="transparent",
                hover_color=tema.BARRA_HOVER,
                text_color=tema.BARRA_TEXTO,
                text_color_disabled=tema.BARRA_TEXTO_DESACTIVADO,
                font=ctk.CTkFont(size=14),
            )
            boton.pack(padx=14, pady=3, fill="x")
            self._botones[clave] = boton
            self._etiquetas_barra.append((boton, texto))
            _AyudaCompacta(boton, texto, lambda: self._menu_compacto)

        # Botón para cambiar entre modo claro y oscuro (abajo del todo)
        oscuro = tema.MODO == "dark"
        texto_modo = "Modo claro" if oscuro else "Modo oscuro"
        boton_modo = ctk.CTkButton(
            barra,
            text=texto_modo,
            image=graficos.crear_icono("sol" if oscuro else "luna", 18, tema.BARRA_TEXTO_SUAVE),
            compound="left",
            anchor="w",
            command=self.cambiar_modo,
            height=34,
            corner_radius=8,
            fg_color="transparent",
            hover_color=tema.BARRA_HOVER,
            text_color=tema.BARRA_TEXTO_SUAVE,
            font=ctk.CTkFont(size=13),
        )
        boton_modo.pack(side="bottom", padx=14, pady=(0, 14), fill="x")
        self._etiquetas_barra.append((boton_modo, texto_modo))
        _AyudaCompacta(boton_modo, texto_modo, lambda: self._menu_compacto)

        # Botón INICIO: justo encima del de modo claro / oscuro
        boton_inicio = ctk.CTkButton(
            barra,
            text="INICIO",
            image=graficos.crear_icono("casa", 18, tema.BARRA_TEXTO_SUAVE),
            compound="left",
            anchor="w",
            command=self.ir_a_inicio,
            height=34,
            corner_radius=8,
            fg_color="transparent",
            hover_color=tema.BARRA_HOVER,
            text_color=tema.BARRA_TEXTO_SUAVE,
            font=ctk.CTkFont(size=13),
        )
        boton_inicio.pack(side="bottom", padx=14, pady=(0, 2), fill="x")
        self._etiquetas_barra.append((boton_inicio, "INICIO"))
        _AyudaCompacta(boton_inicio, "INICIO", lambda: self._menu_compacto)
        self._aplicar_menu()

    def _aplicar_menu(self) -> None:
        compacto = self._menu_compacto
        self._barra_lateral.configure(width=ANCHO_COMPACTO if compacto else ANCHO_BARRA)
        if compacto and self._logo_reducido is not None:
            self._logo_etiqueta.configure(image=self._logo_reducido, text="")
        else:
            self._logo_etiqueta.configure(
                image=self._logo_completo, text="" if self._logo_completo else TITULO
            )
        for boton, texto in self._etiquetas_barra:
            boton.configure(text="" if compacto else texto, anchor="center" if compacto else "w")

    def _crear_tirador_menu(self) -> None:
        self._iconos_tirador = {
            "contraer": graficos.crear_icono("chevron_izquierda", 14, tema.BARRA_TEXTO_SUAVE),
            "expandir": graficos.crear_icono("chevron_derecha", 14, tema.BARRA_TEXTO_SUAVE),
        }
        self._tirador_menu = ctk.CTkButton(
            self,
            text="",
            image=self._iconos_tirador["contraer"],
            command=self.alternar_menu,
            width=16,
            height=46,
            corner_radius=8,
            border_width=1,
            border_color=tema.BARRA_LATERAL_LINEA,
            fg_color=tema.BARRA_LATERAL,
            hover_color=tema.BARRA_HOVER,
        )
        self._ayuda_tirador_menu = _Tooltip(self._tirador_menu, "Contraer menú")
        self._ubicar_tirador_menu()

    def _ubicar_tirador_menu(self) -> None:
        if self._tirador_menu is None:
            return
        if self.vista is None:
            self._tirador_menu.place_forget()
            return
        compacto = self._menu_compacto
        self._tirador_menu.configure(image=self._iconos_tirador["expandir" if compacto else "contraer"])
        self._ayuda_tirador_menu.texto = "Expandir menú" if compacto else "Contraer menú"
        ancho = ANCHO_COMPACTO if compacto else ANCHO_BARRA
        self._tirador_menu.place(x=ancho - 7, rely=0.5, anchor="w")
        self._tirador_menu.lift()

    def alternar_menu(self) -> None:
        self._menu_compacto = not self._menu_compacto
        self._aplicar_menu()
        self._ubicar_tirador_menu()

    def ir_a_inicio(self) -> None:
        """Vuelve a la pantalla de inicio (archivos recientes) desde el visor o una herramienta."""
        if (
            self._unir_ocupado() or self._dividir_ocupado()
            or self._convertir_ocupado() or self._comprimir_ocupado()
        ):
            return
        # Cada «cerrar» ya pregunta por cambios sin guardar y vuelve al inicio
        if self.vista_unir is not None:
            self.cerrar_unir()
        elif self.vista_dividir is not None:
            self.cerrar_dividir()
        elif self.vista_convertir is not None:
            self.cerrar_convertir()
        elif self.vista_comprimir is not None:
            self.cerrar_comprimir()
        elif self.documento is not None:
            self.cerrar_pdf()
        else:
            self.zona.refrescar()  # ya estás en el inicio: vuelve a la lista principal

    def cambiar_modo(self) -> None:
        """Cambia entre modo claro y oscuro al instante, sin cerrar el PDF abierto."""
        if (
            self._unir_ocupado() or self._dividir_ocupado()
            or self._convertir_ocupado() or self._comprimir_ocupado()
        ):
            return
        if self._dialogo_imprimir is not None:
            messagebox.showinfo(TITULO, "Cierra la ventana de imprimir antes de cambiar el modo.", parent=self)
            return
        if self._cambiando_modo:
            return
        self._cambiando_modo = True
        # Se espera un momento: el botón todavía está terminando su animación de clic
        # y si se destruye antes, Tk muestra «bad window path name».
        self.after(300, self._reconstruir_modo)

    def _reconstruir_modo(self) -> None:
        """Parte 2 de cambiar_modo: guarda el ajuste y vuelve a construir la interfaz."""
        try:
            self._aplicar_modo_contrario()
        finally:
            self._cambiando_modo = False

    def _aplicar_modo_contrario(self) -> None:
        self._confirmar_escritura()  # un texto a medio escribir se coloca antes de reconstruir

        nuevo = "light" if tema.MODO == "dark" else "dark"
        try:
            ajustes.guardar_modo(nuevo)
        except Exception as error:
            messagebox.showwarning(
                TITULO,
                f"No se pudo guardar el ajuste (el cambio solo durará hasta cerrar TmPDF):\n\n{error}",
                parent=self,
            )

        # Se recuerda qué había abierto para volver a mostrarlo después
        herramienta = None
        for nombre, vista in (
            ("unir", self.vista_unir), ("dividir", self.vista_dividir),
            ("convertir", self.vista_convertir), ("comprimir", self.vista_comprimir),
        ):
            if vista is not None:
                herramienta = nombre
        documento = self.documento
        estado = self.vista.guardar_estado() if self.vista is not None else None

        # Se quitan las pantallas (el PDF NO se cierra: sigue con sus cambios sin guardar)
        self._quitar_unir()
        self._quitar_dividir()
        self._quitar_convertir()
        self._quitar_comprimir()
        if self.vista is not None:
            self.vista.destroy()
            self.vista = None

        # Se activan los colores nuevos y se vuelve a construir la interfaz
        # CustomTkinter recuerda qué widget tenía el foco y se lo devuelve 1 ms después.
        # Ese widget (el botón pulsado) se destruye abajo, así que se pasa el foco a la ventana.
        self.focus_set()
        tema.aplicar(nuevo)
        ctk.set_appearance_mode(nuevo)
        self.configure(fg_color=tema.FONDO)
        for widget in self.winfo_children():
            widget.destroy()
        self._botones = {}
        self._iconos = {}
        self._tirador_menu = None
        self._crear_barra_lateral()
        self._crear_panel_central()
        self._crear_tirador_menu()

        if documento is not None:
            self._mostrar_documento(documento)
            if estado is not None:
                self.vista.restaurar_estado(estado)
        elif herramienta is not None:
            getattr(self, f"abrir_{herramienta}")()
        self._actualizar_botones()
        self._actualizar_titulo()

    def _crear_panel_central(self) -> None:
        self.panel = ctk.CTkFrame(
            self,
            fg_color=tema.PANEL,
            border_width=1,
            border_color=tema.LINEA,
            corner_radius=14,
        )
        self.panel.grid(row=0, column=2, sticky="nsew", padx=40, pady=40)

        self.zona = ZonaInicio(
            self.panel, self.abrir_pdf, self._abrir_reciente, self._quitar_reciente
        )
        self._mostrar_zona()

    # ---------------------------------------------------------- acciones

    def abrir_pdf(self) -> None:
        if (
            self._unir_ocupado() or self._dividir_ocupado()
            or self._convertir_ocupado() or self._comprimir_ocupado()
        ):
            return
        ruta = filedialog.askopenfilename(
            parent=self,
            title="Abrir PDF",
            filetypes=[("Archivos PDF", "*.pdf")],
        )
        if ruta:
            self._abrir_ruta(ruta)

    def _abrir_ruta(self, ruta: str) -> None:
        """Abre el PDF `ruta` en el visor (valida, pregunta por cambios sin guardar y lo muestra)."""
        if not self._es_pdf(ruta):
            messagebox.showerror(
                TITULO, "El archivo seleccionado no parece ser un PDF válido.", parent=self
            )
            return

        # Si el PDF actual tiene cambios sin guardar, se pregunta antes de reemplazarlo.
        if not self._confirmar_cambios():
            return

        try:
            documento = DocumentoPDF(ruta)
        except ErrorPDF as error:
            messagebox.showerror(TITULO, str(error), parent=self)
            return

        self._quitar_unir()
        self._quitar_dividir()
        self._quitar_convertir()
        self._quitar_comprimir()
        self._cerrar_vista()
        self._mostrar_documento(documento)
        ajustes.agregar_reciente(ruta)  # solo se registra si se abrió bien

    def _abrir_reciente(self, ruta: str) -> None:
        """Abre un PDF de la lista de recientes (mismo camino que "Abrir PDF")."""
        if (
            self._unir_ocupado() or self._dividir_ocupado()
            or self._convertir_ocupado() or self._comprimir_ocupado()
        ):
            return
        self._abrir_ruta(ruta)

    def _quitar_reciente(self, ruta: str) -> None:
        ajustes.quitar_reciente(ruta)

    def _mostrar_zona(self) -> None:
        """Muestra la pantalla de inicio (a todo el panel) con la lista de recientes actualizada."""
        if self._menu_compacto:
            self._menu_compacto = False
            self._aplicar_menu()
        self._ubicar_tirador_menu()
        # En el inicio el panel ocupa todo el espacio, sin marco ni márgenes
        self.panel.grid_configure(padx=0, pady=0)
        self.panel.configure(corner_radius=0, border_width=0, fg_color=tema.INICIO_FONDO)
        self.zona.refrescar()
        self.zona.place(x=0, y=0, relwidth=1, relheight=1)

    def _ocultar_zona(self) -> None:
        """Oculta el inicio y devuelve al panel su marco de siempre (para el visor y las herramientas)."""
        self.zona.place_forget()
        self.panel.grid_configure(padx=40, pady=40)
        self.panel.configure(
            corner_radius=14, border_width=1, border_color=tema.LINEA, fg_color=tema.PANEL
        )

    def _mostrar_documento(self, documento) -> None:
        """Pone `documento` en el visor (también se usa al cambiar de modo claro/oscuro)."""
        self.documento = documento
        self.documento.al_cambiar_estado = self._al_cambiar_estado
        self._ocultar_zona()
        self.vista = VistaDocumento(
            self.panel, documento, documento.nombre, self.cerrar_pdf
        )
        self.vista.pack(fill="both", expand=True, padx=12, pady=12)
        self.vista.al_cambiar_organizador = self._marcar_organizar
        self._ubicar_tirador_menu()
        self._actualizar_botones()
        self._actualizar_titulo()

    def cerrar_pdf(self) -> None:
        if not self._confirmar_cambios():
            return
        self._cerrar_vista()
        self._mostrar_zona()
        self._actualizar_botones()
        self._actualizar_titulo()

    def abrir_unir(self) -> None:
        """Muestra la pantalla de unir PDF (si hay un PDF abierto, se cierra antes)."""
        if (
            self.vista_unir is not None or self._dividir_ocupado()
            or self._convertir_ocupado() or self._comprimir_ocupado()
        ):
            return
        if not self._confirmar_cambios():
            return
        self._quitar_dividir()
        self._quitar_convertir()
        self._quitar_comprimir()
        self._cerrar_vista()
        self._ocultar_zona()
        self.vista_unir = VistaUnir(self.panel, self.cerrar_unir, self._abrir_ruta)
        self.vista_unir.pack(fill="both", expand=True, padx=12, pady=12)
        self._resaltar_boton("unir", True)
        self._actualizar_botones()
        self._actualizar_titulo()

    def cerrar_unir(self) -> None:
        """Sale de la pantalla de unir y vuelve al inicio."""
        if self.vista_unir is None or self.vista_unir.ocupada:
            return
        self._quitar_unir()
        self._mostrar_zona()
        self._actualizar_botones()
        self._actualizar_titulo()

    def _quitar_unir(self) -> None:
        """Destruye la pantalla de unir (sin mostrar nada en su lugar)."""
        if self.vista_unir is not None:
            self.vista_unir.destroy()
            self.vista_unir = None
            self._resaltar_boton("unir", False)

    def _unir_ocupado(self) -> bool:
        """True (y avisa) si la pantalla de unir está leyendo o uniendo archivos."""
        if self.vista_unir is not None and self.vista_unir.ocupada:
            messagebox.showinfo(TITULO, "Espera a que termine de unir los PDF.", parent=self)
            return True
        return False

    def abrir_dividir(self) -> None:
        """Muestra la pantalla de dividir PDF. Si hay un PDF abierto, se cierra y se usa para dividir."""
        if (
            self.vista_dividir is not None or self._unir_ocupado()
            or self._convertir_ocupado() or self._comprimir_ocupado()
        ):
            return
        if not self._confirmar_cambios():
            return
        ruta = self.documento.ruta if self.documento is not None else None
        self._quitar_unir()
        self._quitar_convertir()
        self._quitar_comprimir()
        self._cerrar_vista()
        self._ocultar_zona()
        self.vista_dividir = VistaDividir(self.panel, self.cerrar_dividir, self._abrir_ruta, ruta)
        self.vista_dividir.pack(fill="both", expand=True, padx=12, pady=12)
        self._resaltar_boton("dividir", True)
        self._actualizar_botones()
        self._actualizar_titulo()

    def cerrar_dividir(self) -> None:
        """Sale de la pantalla de dividir y vuelve al inicio."""
        if self.vista_dividir is None or self.vista_dividir.ocupada:
            return
        self._quitar_dividir()
        self._mostrar_zona()
        self._actualizar_botones()
        self._actualizar_titulo()

    def _quitar_dividir(self) -> None:
        """Destruye la pantalla de dividir (sin mostrar nada en su lugar)."""
        if self.vista_dividir is not None:
            self.vista_dividir.destroy()
            self.vista_dividir = None
            self._resaltar_boton("dividir", False)

    def _dividir_ocupado(self) -> bool:
        """True (y avisa) si la pantalla de dividir está creando los PDF nuevos."""
        if self.vista_dividir is not None and self.vista_dividir.ocupada:
            messagebox.showinfo(TITULO, "Espera a que termine de dividir el PDF.", parent=self)
            return True
        return False

    def abrir_convertir(self) -> None:
        """Muestra la pantalla de convertir a PDF (si hay un PDF abierto, se cierra antes)."""
        if (
            self.vista_convertir is not None or self._unir_ocupado()
            or self._dividir_ocupado() or self._comprimir_ocupado()
        ):
            return
        if not self._confirmar_cambios():
            return
        self._quitar_unir()
        self._quitar_dividir()
        self._quitar_comprimir()
        self._cerrar_vista()
        self._ocultar_zona()
        self.vista_convertir = VistaConvertir(self.panel, self.cerrar_convertir, self._abrir_ruta)
        self.vista_convertir.pack(fill="both", expand=True, padx=12, pady=12)
        self._resaltar_boton("convertir", True)
        self._actualizar_botones()
        self._actualizar_titulo()

    def cerrar_convertir(self) -> None:
        """Sale de la pantalla de convertir y vuelve al inicio."""
        if self.vista_convertir is None or self.vista_convertir.ocupada:
            return
        self._quitar_convertir()
        self._mostrar_zona()
        self._actualizar_botones()
        self._actualizar_titulo()

    def _quitar_convertir(self) -> None:
        """Destruye la pantalla de convertir (sin mostrar nada en su lugar)."""
        if self.vista_convertir is not None:
            self.vista_convertir.destroy()
            self.vista_convertir = None
            self._resaltar_boton("convertir", False)

    def _convertir_ocupado(self) -> bool:
        """True (y avisa) si la pantalla de convertir está creando los PDF."""
        if self.vista_convertir is not None and self.vista_convertir.ocupada:
            messagebox.showinfo(TITULO, "Espera a que termine de convertir los archivos.", parent=self)
            return True
        return False

    def abrir_comprimir(self) -> None:
        """Muestra la pantalla de comprimir PDF. Si hay un PDF abierto, se cierra y se usa para comprimir."""
        if (
            self.vista_comprimir is not None or self._unir_ocupado()
            or self._dividir_ocupado() or self._convertir_ocupado()
        ):
            return
        if not self._confirmar_cambios():
            return
        ruta = self.documento.ruta if self.documento is not None else None
        self._quitar_unir()
        self._quitar_dividir()
        self._quitar_convertir()
        self._cerrar_vista()
        self._ocultar_zona()
        self.vista_comprimir = VistaComprimir(self.panel, self.cerrar_comprimir, self._abrir_ruta, ruta)
        self.vista_comprimir.pack(fill="both", expand=True, padx=12, pady=12)
        self._resaltar_boton("comprimir", True)
        self._actualizar_botones()
        self._actualizar_titulo()

    def cerrar_comprimir(self) -> None:
        """Sale de la pantalla de comprimir y vuelve al inicio."""
        if self.vista_comprimir is None or self.vista_comprimir.ocupada:
            return
        self._quitar_comprimir()
        self._mostrar_zona()
        self._actualizar_botones()
        self._actualizar_titulo()

    def _quitar_comprimir(self) -> None:
        """Destruye la pantalla de comprimir (sin mostrar nada en su lugar)."""
        if self.vista_comprimir is not None:
            self.vista_comprimir.destroy()
            self.vista_comprimir = None
            self._resaltar_boton("comprimir", False)

    def _comprimir_ocupado(self) -> bool:
        """True (y avisa) si la pantalla de comprimir está trabajando en un PDF."""
        if self.vista_comprimir is not None and self.vista_comprimir.ocupada:
            messagebox.showinfo(TITULO, "Espera a que termine de comprimir el PDF.", parent=self)
            return True
        return False

    def guardar(self) -> bool:
        """Pide confirmación y guarda sobre el mismo archivo."""
        if self.documento is None:
            return False
        if not self.documento.modificado:
            messagebox.showinfo(TITULO, "No hay cambios que guardar.", parent=self)
            return True

        confirmar = messagebox.askyesno(
            TITULO,
            f"¿Quieres guardar los cambios en «{self.documento.nombre}»?",
            parent=self,
        )
        if not confirmar:
            return False

        return self._guardar_en(None)

    def guardar_como(self) -> bool:
        """Pide un nombre y guarda una copia con él. Devuelve True si se guardó."""
        if self.documento is None:
            return False
        self._confirmar_escritura()
        ruta = filedialog.asksaveasfilename(
            parent=self,
            title="Guardar como",
            defaultextension=".pdf",
            initialdir=os.path.dirname(self.documento.ruta),
            initialfile=self.documento.nombre,
            filetypes=[("Archivos PDF", "*.pdf")],
        )
        if not ruta:
            return False
        return self._guardar_en(ruta)

    def _guardar_en(self, ruta) -> bool:
        try:
            if ruta is None:
                self.documento.guardar()
            else:
                self.documento.guardar_como(ruta)
        except ErrorPDF as error:
            messagebox.showerror(TITULO, str(error), parent=self)
            return False
        if self.vista is not None:
            self.vista.actualizar_nombre(self.documento.nombre)
        self._actualizar_titulo()
        return True

    def imprimir(self) -> None:
        """Abre la ventana de imprimir con el PDF abierto (incluye los cambios sin guardar)."""
        if self.documento is None or self.vista is None or self._dialogo_imprimir is not None:
            return
        if not impresion.disponible():
            messagebox.showinfo(TITULO, "Imprimir solo está disponible en Windows.", parent=self)
            return
        self._confirmar_escritura()
        self._dialogo_imprimir = DialogoImprimir(
            self, self.documento, self.vista.pagina_actual(), self._dialogo_imprimir_cerrado
        )

    def _dialogo_imprimir_cerrado(self) -> None:
        self._dialogo_imprimir = None

    def organizar_paginas(self) -> None:
        """Cambia entre el visor y la pestaña de organizar páginas."""
        if self.vista is not None:
            self.vista.alternar_organizador()

    def _marcar_organizar(self, activo: bool) -> None:
        """El botón «Organizar» se ve resaltado mientras la pestaña está abierta."""
        self._resaltar_boton("organizar", activo)

    def _resaltar_boton(self, clave: str, activo: bool) -> None:
        self._botones[clave].configure(
            fg_color=tema.BARRA_ACTIVO if activo else "transparent",
        )

    def deshacer(self) -> None:
        if self.vista is not None:
            self.vista.deshacer()

    def rehacer(self) -> None:
        if self.vista is not None:
            self.vista.rehacer()

    def _escribiendo(self) -> bool:
        """True si el cursor está en una casilla de texto (ahí Ctrl + Z deshace lo tecleado, no el PDF)."""
        try:
            return isinstance(self.focus_get(), (tk.Text, tk.Entry))
        except (KeyError, tk.TclError):
            return False

    def _atajo_deshacer(self, _evento=None) -> None:
        if not self._escribiendo():
            self.deshacer()

    def _atajo_rehacer(self, _evento=None) -> None:
        if not self._escribiendo():
            self.rehacer()

    def _al_cambiar_estado(self) -> None:
        """El documento cambió: se actualiza el título y los botones Deshacer / Rehacer."""
        self._actualizar_titulo()
        if self.vista is not None:
            self.vista.actualizar_historial()

    def _proximamente(self, nombre: str) -> None:
        messagebox.showinfo(
            TITULO, f"«{nombre}» estará disponible en una próxima etapa.", parent=self
        )

    def _error_inesperado(self, tipo, valor, traza) -> None:
        """Tkinter solo imprime los errores de los eventos en la terminal; aquí también se muestran."""
        traceback.print_exception(tipo, valor, traza)
        messagebox.showerror(
            TITULO, f"Ocurrió un error inesperado:\n\n{tipo.__name__}: {valor}", parent=self
        )

    def _al_salir(self) -> None:
        if self._dialogo_imprimir is not None and self._dialogo_imprimir.ocupada:
            messagebox.showinfo(TITULO, "Espera a que termine de enviarse a la impresora.", parent=self)
            return
        if self.vista_unir is not None and self.vista_unir.ocupada:
            salir = messagebox.askyesno(
                TITULO,
                "Se están uniendo PDF. Si sales ahora, el PDF nuevo no se creará.\n\n¿Quieres salir?",
                parent=self,
            )
            if not salir:
                return
        if self.vista_dividir is not None and self.vista_dividir.ocupada:
            salir = messagebox.askyesno(
                TITULO,
                "Se está dividiendo un PDF. Si sales ahora, los archivos nuevos no se terminarán de crear.\n\n¿Quieres salir?",
                parent=self,
            )
            if not salir:
                return
        if self.vista_convertir is not None and self.vista_convertir.ocupada:
            salir = messagebox.askyesno(
                TITULO,
                "Se están convirtiendo archivos. Si sales ahora, los PDF no se terminarán de crear.\n\n¿Quieres salir?",
                parent=self,
            )
            if not salir:
                return
        if self.vista_comprimir is not None and self.vista_comprimir.ocupada:
            salir = messagebox.askyesno(
                TITULO,
                "Se está comprimiendo un PDF. Si sales ahora, el archivo nuevo no se creará.\n\n¿Quieres salir?",
                parent=self,
            )
            if not salir:
                return
        if not self._confirmar_cambios():
            return
        self._quitar_unir()
        self._quitar_dividir()
        self._quitar_convertir()
        self._quitar_comprimir()
        if self._dialogo_imprimir is not None:
            self._dialogo_imprimir.destroy()
        self._cerrar_vista()
        self.destroy()

    # ----------------------------------------------------------- ayudas

    def _confirmar_cambios(self) -> bool:
        """True si se puede seguir (no había cambios, se guardaron o se descartaron)."""
        self._confirmar_escritura()
        if self.documento is None or not self.documento.modificado:
            return True
        respuesta = messagebox.askyesnocancel(
            TITULO,
            f"«{self.documento.nombre}» tiene cambios sin guardar.\n\n"
            "¿Quieres guardarlos antes de continuar?",
            parent=self,
        )
        if respuesta is None:  # Cancelar
            return False
        if respuesta:  # Sí: guardar
            return self.guardar()
        return True  # No: descartar

    def _confirmar_escritura(self) -> None:
        """Si hay un texto a medio escribir en el visor, lo coloca en la página antes de seguir."""
        if self.vista is not None:
            self.vista.confirmar_texto_pendiente()

    def _cerrar_vista(self) -> None:
        """Destruye la vista actual y cierra el PDF (primero la vista, luego el archivo)."""
        if self.vista is not None:
            self.vista.destroy()
            self.vista = None
            self._marcar_organizar(False)
            self._ubicar_tirador_menu()
        if self.documento is not None:
            self.documento.al_cambiar_estado = None
            self.documento.cerrar()
            self.documento = None

    def _actualizar_titulo(self) -> None:
        if self.documento is None:
            if self.vista_unir is not None:
                self.title(f"{TITULO} - Unir PDF")
            elif self.vista_dividir is not None:
                self.title(f"{TITULO} - Dividir PDF")
            elif self.vista_convertir is not None:
                self.title(f"{TITULO} - Convertir a PDF")
            elif self.vista_comprimir is not None:
                self.title(f"{TITULO} - Comprimir PDF")
            else:
                self.title(TITULO)
            return
        marca = " *" if self.documento.modificado else ""
        self.title(f"{TITULO} - {self.documento.nombre}{marca}")

    @staticmethod
    def _es_pdf(ruta: str) -> bool:
        try:
            with open(ruta, "rb") as archivo:
                return b"%PDF-" in archivo.read(1024)
        except OSError:
            return False

    def _actualizar_botones(self) -> None:
        hay_pdf = self.documento is not None
        for clave, boton in self._botones.items():
            activo = hay_pdf or clave not in NECESITAN_PDF
            normal, apagado = self._iconos[clave]
            boton.configure(
                state="normal" if activo else "disabled",
                image=normal if activo else apagado,
            )
