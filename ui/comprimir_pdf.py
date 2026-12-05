"""Pantalla «Comprimir PDF».

A la izquierda se ve el PDF elegido (miniatura, páginas y peso). A la derecha se
elige cuánto comprimirlo, con tres niveles: Suave, Equilibrado y Máximo.

Comprimir se hace en un hilo aparte para que la ventana no se congele; el hilo
avisa su avance por una cola y la ventana la revisa cada pocos milisegundos
(Tkinter solo se puede tocar desde el hilo principal).
"""
import os
import queue
import threading
from tkinter import filedialog, messagebox

import customtkinter as ctk

from core import comprimir as nucleo
from core.errores import ErrorPDF
from ui import graficos, tema

TITULO = "TMPDF"
REVISION_MS = 60  # cada cuánto se revisa lo que avisa el hilo
NIVEL_INICIAL = "equilibrado"


def _plural(cantidad: int, singular: str, plural: str) -> str:
    return f"{cantidad} {singular if cantidad == 1 else plural}"


class _TarjetaNivel(ctk.CTkFrame):
    """Una de las opciones de compresión (se ve resaltada si está elegida)."""

    def __init__(self, master, clave: str, titulo: str, detalle: str, al_elegir) -> None:
        super().__init__(
            master, fg_color=tema.TARJETA, border_width=1,
            border_color=tema.TARJETA_BORDE, corner_radius=10,
        )
        self._lbl_titulo = ctk.CTkLabel(
            self, text=titulo, font=ctk.CTkFont(size=13, weight="bold"),
            text_color=tema.TEXTO, anchor="w", fg_color=tema.TARJETA,
        )
        self._lbl_titulo.pack(fill="x", padx=12, pady=(8, 0))
        self._lbl_detalle = ctk.CTkLabel(
            self, text=detalle, font=ctk.CTkFont(size=12), text_color=tema.TEXTO_SUAVE,
            anchor="w", justify="left", wraplength=270, fg_color=tema.TARJETA,
        )
        self._lbl_detalle.pack(fill="x", padx=12, pady=(0, 8))

        for widget in (self, self._lbl_titulo, self._lbl_detalle):
            widget.bind("<Button-1>", lambda _evento: al_elegir(clave))
            try:
                widget.configure(cursor="hand2")
            except Exception:
                pass  # el cursor es solo un detalle visual

    def seleccionar(self, activo: bool) -> None:
        fondo = tema.ACENTO_SUAVE if activo else tema.TARJETA
        self.configure(
            fg_color=fondo,
            border_color=tema.ACENTO if activo else tema.TARJETA_BORDE,
            border_width=2 if activo else 1,
        )
        self._lbl_titulo.configure(fg_color=fondo)
        self._lbl_detalle.configure(fg_color=fondo)


class VistaComprimir(ctk.CTkFrame):
    """Pantalla para comprimir un PDF."""

    def __init__(self, master, al_cerrar, al_abrir_resultado, ruta=None) -> None:
        """
        al_cerrar:          () vuelve a la pantalla de inicio.
        al_abrir_resultado: (ruta) abre el PDF recién creado en el visor.
        ruta:               PDF con el que empezar (si es None, se pide dentro de la pantalla).
        """
        super().__init__(master, fg_color="transparent")
        self._al_cerrar = al_cerrar
        self._al_abrir_resultado = al_abrir_resultado

        self._ruta = None
        self._nombre = ""
        self._nivel = NIVEL_INICIAL
        self._miniatura = None       # imagen de la primera página (se guarda para que no desaparezca)

        self._ocupado = False        # comprimiendo
        self._cola = queue.Queue()   # avisos del hilo: (tipo, ...)
        self._revision = None        # id del after que revisa la cola
        self._iconos = {}

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._crear_zona_izquierda()
        self._crear_panel_derecho()
        self._cambiar_nivel(NIVEL_INICIAL)

        if ruta:
            self._cargar(ruta)

    # ------------------------------------------------------------ diseño

    def _icono(self, nombre: str, color: str, tam: int = 18):
        clave = (nombre, color, tam)
        if clave not in self._iconos:
            self._iconos[clave] = graficos.crear_icono(nombre, tam, color)
        return self._iconos[clave]

    def _boton_herramienta(self, padre, texto, nombre_icono, comando):
        """Botón de la barra superior, con el mismo estilo que los de la barra lateral."""
        boton = ctk.CTkButton(
            padre, text=texto, image=self._icono(nombre_icono, graficos.COLOR_ICONO),
            compound="left", command=comando, height=36, corner_radius=8,
            border_width=1, border_color=tema.BOTON_BORDE, fg_color=tema.BOTON,
            hover_color=tema.BOTON_HOVER, text_color=tema.TEXTO,
            text_color_disabled=tema.TEXTO_DESACTIVADO, font=ctk.CTkFont(size=13),
        )
        boton._icono_nombre = nombre_icono  # para cambiar el icono al desactivarlo
        return boton

    def _crear_zona_izquierda(self) -> None:
        zona = ctk.CTkFrame(self, fg_color="transparent")
        zona.grid(row=0, column=0, sticky="nsew")
        zona.grid_columnconfigure(0, weight=1)
        zona.grid_rowconfigure(1, weight=1)

        barra = ctk.CTkFrame(zona, fg_color="transparent")
        barra.grid(row=0, column=0, sticky="ew", padx=(4, 12), pady=(4, 10))
        self._btn_cambiar = self._boton_herramienta(barra, "Cambiar PDF", "carpeta", self.cambiar_pdf)
        self._btn_cambiar.configure(border_color=tema.ACENTO)
        self._btn_cambiar.pack(side="left")

        marco = ctk.CTkFrame(zona, fg_color=tema.FONDO_VISOR, corner_radius=10)
        marco.grid(row=1, column=0, sticky="nsew", padx=(4, 12), pady=(0, 4))

        # Sin PDF: invitación a elegir uno (se puede hacer clic).
        self._vacio = ctk.CTkLabel(
            marco, text="Elige un PDF para comprimirlo\nHaz clic aquí",
            image=self._icono("archivo_mas", tema.ICONO_ZONA, 56), compound="top",
            font=ctk.CTkFont(size=16), text_color=tema.TEXTO_SUAVE, justify="center",
        )
        self._vacio.bind("<Button-1>", lambda _evento: self.cambiar_pdf())
        try:
            self._vacio.configure(cursor="hand2")
        except Exception:
            pass
        self._vacio.place(relx=0.5, rely=0.5, anchor="center")

        # Con PDF: tarjeta con la miniatura y los datos.
        self._tarjeta = ctk.CTkFrame(
            marco, fg_color=tema.TARJETA, border_width=1,
            border_color=tema.TARJETA_BORDE, corner_radius=12,
        )
        self._lbl_miniatura = ctk.CTkLabel(self._tarjeta, text="")
        self._lbl_miniatura.pack(padx=24, pady=(24, 12))
        self._lbl_nombre = ctk.CTkLabel(
            self._tarjeta, text="", font=ctk.CTkFont(size=15, weight="bold"),
            text_color=tema.TEXTO, wraplength=260,
        )
        self._lbl_nombre.pack(padx=24)
        self._lbl_datos = ctk.CTkLabel(
            self._tarjeta, text="", font=ctk.CTkFont(size=13), text_color=tema.TEXTO_SUAVE,
        )
        self._lbl_datos.pack(padx=24, pady=(2, 24))

    def _crear_panel_derecho(self) -> None:
        linea = ctk.CTkFrame(self, width=1, corner_radius=0, fg_color=tema.LINEA)
        linea.grid(row=0, column=1, sticky="ns")

        panel = ctk.CTkFrame(self, width=320, corner_radius=0, fg_color="transparent")
        panel.grid(row=0, column=2, sticky="ns")
        panel.pack_propagate(False)

        cabecera = ctk.CTkFrame(panel, fg_color="transparent")
        cabecera.pack(fill="x", padx=18, pady=(8, 0))
        ctk.CTkLabel(
            cabecera, text="Comprimir PDF", font=ctk.CTkFont(size=20, weight="bold"),
            text_color=tema.TEXTO,
        ).pack(side="left")
        self._btn_cerrar = ctk.CTkButton(
            cabecera, text="", width=32, height=32, corner_radius=8,
            image=self._icono("cerrar", graficos.COLOR_ICONO),
            fg_color="transparent", hover_color=tema.BOTON_HOVER,
            command=self._al_cerrar,
        )
        self._btn_cerrar.pack(side="right")

        ctk.CTkLabel(
            panel, text="¿Cuánto quieres comprimirlo?", font=ctk.CTkFont(size=13),
            text_color=tema.TEXTO_SUAVE, anchor="w",
        ).pack(fill="x", padx=18, pady=(12, 4))

        self._tarjetas = {}
        for clave, datos in nucleo.NIVELES.items():
            tarjeta = _TarjetaNivel(panel, clave, datos["titulo"], datos["detalle"], self._cambiar_nivel)
            tarjeta.pack(fill="x", padx=18, pady=3)
            self._tarjetas[clave] = tarjeta

        ctk.CTkLabel(
            panel,
            text="Se crea un PDF nuevo; el original no se modifica.\n"
                 "Si el PDF casi no tiene imágenes (solo texto), el peso cambiará poco.",
            font=ctk.CTkFont(size=12), text_color=tema.TEXTO_SUAVE, anchor="w",
            justify="left", wraplength=282,
        ).pack(fill="x", padx=18, pady=(12, 0))

        # Abajo: ayuda, avance y botón principal.
        abajo = ctk.CTkFrame(panel, fg_color="transparent")
        abajo.pack(side="bottom", fill="x", padx=18, pady=(0, 6))

        self._lbl_avance = ctk.CTkLabel(
            abajo, text="", font=ctk.CTkFont(size=12), text_color=tema.TEXTO_SUAVE,
            justify="left", anchor="w", wraplength=282,
        )
        self._barra_avance = ctk.CTkProgressBar(
            abajo, height=8, progress_color=tema.ACENTO, fg_color=tema.LINEA,
        )
        self._barra_avance.set(0)
        self._lbl_ayuda = ctk.CTkLabel(
            abajo, text="Elige un PDF para empezar.", font=ctk.CTkFont(size=12),
            text_color=tema.TEXTO_SUAVE, justify="left", anchor="w", wraplength=282,
        )
        self._lbl_ayuda.pack(fill="x", pady=(0, 8))

        self._btn_comprimir = ctk.CTkButton(
            abajo, text="Comprimir PDF", height=50, corner_radius=10,
            image=graficos.crear_icono("comprimir", 20, tema.BLANCO), compound="right",
            font=ctk.CTkFont(size=17, weight="bold"), text_color=tema.BLANCO,
            text_color_disabled=tema.BLANCO, fg_color=tema.ACENTO,
            hover_color=tema.ACENTO_FUERTE, command=self._comprimir,
        )
        self._btn_comprimir.pack(fill="x")

    # ------------------------------------------------------------ estado

    @property
    def ocupada(self) -> bool:
        """True mientras se está comprimiendo (la ventana no debe cerrarse)."""
        return self._ocupado

    def _cambiar_nivel(self, clave: str) -> None:
        if self._ocupado:
            return
        self._nivel = clave
        for nombre, tarjeta in self._tarjetas.items():
            tarjeta.seleccionar(nombre == clave)

    def _actualizar_botones(self) -> None:
        libre = not self._ocupado
        color = graficos.COLOR_ICONO if libre else graficos.COLOR_ICONO_DESACTIVADO
        self._btn_cambiar.configure(
            state="normal" if libre else "disabled",
            image=self._icono(self._btn_cambiar._icono_nombre, color),
        )
        self._btn_cerrar.configure(state="normal" if libre else "disabled")

        puede = libre and self._ruta is not None
        self._btn_comprimir.configure(
            state="normal" if puede else "disabled",
            fg_color=tema.ACENTO if puede else tema.ACENTO_DESACTIVADO,
        )

    def _mostrar_avance(self, texto: str, fraccion: float) -> None:
        self._lbl_avance.configure(text=texto)
        self._barra_avance.set(max(0.0, min(1.0, fraccion)))

    # ------------------------------------------------------------ el PDF

    def cambiar_pdf(self) -> None:
        """Pide un PDF y lo muestra (si falla, se queda el que ya había)."""
        if self._ocupado:
            return
        ruta = filedialog.askopenfilename(
            parent=self.winfo_toplevel(),
            title="Elegir el PDF que quieres comprimir",
            initialdir=os.path.dirname(self._ruta) if self._ruta else None,
            filetypes=[("Archivos PDF", "*.pdf")],
        )
        if ruta:
            self._cargar(ruta)

    def _cargar(self, ruta: str) -> None:
        try:
            datos = nucleo.informacion(ruta, 220, 300)
        except ErrorPDF as error:
            messagebox.showerror(TITULO, str(error), parent=self.winfo_toplevel())
            return

        self._ruta = os.path.abspath(ruta)
        self._nombre = os.path.basename(self._ruta)
        self._miniatura = ctk.CTkImage(light_image=datos["miniatura"], size=datos["miniatura"].size)
        self._lbl_miniatura.configure(image=self._miniatura)
        self._lbl_nombre.configure(text=self._nombre)
        self._lbl_datos.configure(
            text=f"{_plural(datos['paginas'], 'página', 'páginas')}  ·  {nucleo.texto_tamano(datos['tamano'])}"
        )
        self._vacio.place_forget()
        self._tarjeta.place(relx=0.5, rely=0.5, anchor="center")
        self._lbl_ayuda.configure(text="Elige el nivel y pulsa Comprimir.")
        self._actualizar_botones()

    # --------------------------------------------------- comprimir (hilo)

    def _comprimir(self) -> None:
        if self._ocupado or self._ruta is None:
            return
        ruta, nivel = self._ruta, self._nivel
        ventana = self.winfo_toplevel()
        base = os.path.splitext(self._nombre)[0]

        destino = filedialog.asksaveasfilename(
            parent=ventana,
            title="Guardar el PDF comprimido",
            defaultextension=".pdf",
            initialdir=os.path.dirname(ruta),
            initialfile=f"{base}_comprimido.pdf",
            filetypes=[("Archivos PDF", "*.pdf")],
        )
        if not destino:
            return
        if os.path.abspath(destino) == ruta:
            messagebox.showerror(
                TITULO, "Elige un nombre distinto al del PDF original para no reemplazarlo.", parent=ventana
            )
            return

        self._ocupado = True
        self._lbl_ayuda.pack_forget()
        self._mostrar_avance("Preparando…", 0.0)
        self._lbl_avance.pack(fill="x", pady=(0, 6), before=self._btn_comprimir)
        self._barra_avance.pack(fill="x", pady=(0, 12), before=self._btn_comprimir)
        self._actualizar_botones()

        def trabajo():
            try:
                resultado = nucleo.comprimir(
                    ruta, destino, nivel,
                    lambda texto, fraccion: self._cola.put(("avance", texto, fraccion)),
                )
                self._cola.put(("comprimido", destino, nivel, resultado))
            except ErrorPDF as error:
                self._cola.put(("fallo", str(error)))
            except Exception:
                self._cola.put(("fallo", "Ocurrió un error inesperado al comprimir el PDF."))

        threading.Thread(target=trabajo, daemon=True).start()
        self._programar_revision()

    # ------------------------------------------------ avisos del hilo

    def _programar_revision(self) -> None:
        if self._revision is None:
            self._revision = self.after(REVISION_MS, self._revisar_cola)

    def _revisar_cola(self) -> None:
        self._revision = None
        if not self.winfo_exists():
            return
        try:
            while True:
                self._atender(self._cola.get_nowait())
        except queue.Empty:
            pass
        if self._ocupado:
            self._programar_revision()

    def _atender(self, aviso) -> None:
        tipo = aviso[0]
        ventana = self.winfo_toplevel()
        if tipo == "avance":
            self._mostrar_avance(aviso[1], aviso[2])
        elif tipo == "fallo":
            self._terminar()
            messagebox.showerror(TITULO, aviso[1], parent=ventana)
        elif tipo == "comprimido":
            self._terminar()
            _, destino, nivel, resultado = aviso
            extra = f"\n\n{resultado['aviso']}" if resultado["aviso"] else ""

            if not resultado["guardado"]:
                consejo = "" if nivel == "maximo" else " Prueba con un nivel más fuerte."
                messagebox.showinfo(
                    TITULO,
                    "Este PDF ya está bastante optimizado: al comprimirlo no queda más pequeño, "
                    f"así que no se creó ningún archivo.{consejo}{extra}",
                    parent=ventana,
                )
                return

            original = nucleo.texto_tamano(resultado["original"])
            nuevo = nucleo.texto_tamano(resultado["nuevo"])
            menos = nucleo.porcentaje_menos(resultado["original"], resultado["nuevo"])
            abrir = messagebox.askyesno(
                TITULO,
                f"Se creó «{os.path.basename(destino)}».\n\n"
                f"Pasó de {original} a {nuevo} ({menos} % menos).{extra}\n\n"
                "¿Quieres abrirlo ahora?",
                parent=ventana,
            )
            if abrir:
                # Se abre un instante después: abrirlo destruye esta pantalla y no debe pasar a mitad de este método.
                ventana.after(10, lambda: self._al_abrir_resultado(destino))

    def _terminar(self) -> None:
        self._ocupado = False
        self._barra_avance.set(0)
        self._lbl_avance.pack_forget()
        self._barra_avance.pack_forget()
        self._lbl_ayuda.pack(fill="x", pady=(0, 8), before=self._btn_comprimir)
        self._actualizar_botones()

    def destroy(self) -> None:
        if self._revision is not None:
            try:
                self.after_cancel(self._revision)
            except Exception:
                pass
            self._revision = None
        super().destroy()
