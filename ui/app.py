import os
from tkinter import filedialog, messagebox

import customtkinter as ctk

from core.documento import DocumentoPDF, ErrorPDF
from ui import graficos, tema
from ui.inicio import ZonaInicio
from ui.vista_documento import VistaDocumento

# (clave, texto, icono)
BOTONES = (
    ("abrir", "Abrir PDF", "carpeta"),
    ("unir", "Unir", "unir"),
    ("dividir", "Dividir", "dividir"),
    ("rotar", "Rotar", "rotar"),
    ("guardar", "Guardar", "guardar"),
)

# Botones que solo tienen sentido con un PDF abierto.
NECESITAN_PDF = {"rotar", "guardar"}


class App(ctk.CTk):
    """Ventana principal de TMPDF."""

    def __init__(self) -> None:
        super().__init__(fg_color=tema.FONDO)
        self.title("TMPDF")
        self.geometry("1100x700")
        self.minsize(900, 560)

        self.documento = None
        self.vista = None
        self._botones = {}
        self._iconos = {}

        self.grid_columnconfigure(2, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._crear_barra_lateral()
        self._crear_panel_central()
        self._actualizar_botones()

        self.bind("<Control-o>", lambda _evento: self.abrir_pdf())
        self.protocol("WM_DELETE_WINDOW", self._al_salir)

    # ------------------------------------------------------------ diseño

    def _crear_barra_lateral(self) -> None:
        barra = ctk.CTkFrame(self, width=220, corner_radius=0, fg_color=tema.BARRA)
        barra.grid(row=0, column=0, sticky="nsew")
        barra.pack_propagate(False)

        linea = ctk.CTkFrame(self, width=1, corner_radius=0, fg_color=tema.LINEA)
        linea.grid(row=0, column=1, sticky="ns")

        ctk.CTkLabel(
            barra,
            text="TMPDF",
            font=ctk.CTkFont(size=24, weight="bold"),
            text_color=tema.TEXTO,
        ).pack(padx=20, pady=(26, 18))

        acciones = {
            "abrir": self.abrir_pdf,
            "unir": lambda: self._proximamente("Unir"),
            "dividir": lambda: self._proximamente("Dividir"),
            "rotar": lambda: self._proximamente("Rotar"),
            "guardar": lambda: self._proximamente("Guardar"),
        }

        for clave, texto, icono in BOTONES:
            normal = graficos.crear_icono(icono, 20, graficos.COLOR_ICONO)
            apagado = graficos.crear_icono(icono, 20, graficos.COLOR_ICONO_DESACTIVADO)
            self._iconos[clave] = (normal, apagado)

            boton = ctk.CTkButton(
                barra,
                text=texto,
                image=normal,
                compound="left",
                command=acciones[clave],
                height=38,
                corner_radius=8,
                border_width=1,
                border_color=tema.BOTON_BORDE,
                fg_color=tema.BOTON,
                hover_color=tema.BOTON_HOVER,
                text_color=tema.TEXTO,
                text_color_disabled=tema.TEXTO_DESACTIVADO,
                font=ctk.CTkFont(size=14),
            )
            boton.pack(padx=20, pady=6, fill="x")
            self._botones[clave] = boton

    def _crear_panel_central(self) -> None:
        self.panel = ctk.CTkFrame(
            self,
            fg_color=tema.PANEL,
            border_width=1,
            border_color=tema.LINEA,
            corner_radius=14,
        )
        self.panel.grid(row=0, column=2, sticky="nsew", padx=40, pady=40)

        self.zona = ZonaInicio(self.panel, self.abrir_pdf)
        self.zona.place(relx=0.5, rely=0.5, anchor="center")

    # ---------------------------------------------------------- acciones

    def abrir_pdf(self) -> None:
        ruta = filedialog.askopenfilename(
            parent=self,
            title="Abrir PDF",
            filetypes=[("Archivos PDF", "*.pdf")],
        )
        if not ruta:
            return
        if not self._es_pdf(ruta):
            messagebox.showerror(
                "TMPDF", "El archivo seleccionado no parece ser un PDF válido.", parent=self
            )
            return

        try:
            documento = DocumentoPDF(ruta)
        except ErrorPDF as error:
            messagebox.showerror("TMPDF", str(error), parent=self)
            return

        self._cerrar_vista()
        self.documento = documento
        self.zona.place_forget()
        self.vista = VistaDocumento(
            self.panel, documento, os.path.basename(ruta), self.cerrar_pdf
        )
        self.vista.pack(fill="both", expand=True, padx=12, pady=12)
        self._actualizar_botones()

    def cerrar_pdf(self) -> None:
        self._cerrar_vista()
        self.zona.place(relx=0.5, rely=0.5, anchor="center")
        self._actualizar_botones()

    def _proximamente(self, nombre: str) -> None:
        messagebox.showinfo(
            "TMPDF", f"«{nombre}» estará disponible en una próxima etapa.", parent=self
        )

    def _al_salir(self) -> None:
        self._cerrar_vista()
        self.destroy()

    # ----------------------------------------------------------- ayudas

    def _cerrar_vista(self) -> None:
        """Destruye la vista actual y cierra el PDF (primero la vista, luego el archivo)."""
        if self.vista is not None:
            self.vista.destroy()
            self.vista = None
        if self.documento is not None:
            self.documento.cerrar()
            self.documento = None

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
