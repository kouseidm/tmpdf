"""Pantalla «Dividir PDF».

A la izquierda se ven todas las páginas del PDF. A la derecha se elige cómo
dividirlo, con tres modos simples:

- Por rangos:  se escribe «1-3, 5, 8-10» y cada grupo será un PDF.
- Cada N:      un PDF cada N páginas (con N = 1, una página por archivo).
- Elegir:      se marcan páginas con el mouse y salen en un solo PDF.

La vista previa de la izquierda cambia mientras se escribe: cada archivo nuevo
tiene su color y las páginas que no entran se ven apagadas. Así se ve el
resultado antes de dividir.

Dividir se hace en un hilo aparte para que la ventana no se congele; el hilo
avisa su avance por una cola y la ventana la revisa cada pocos milisegundos
(Tkinter solo se puede tocar desde el hilo principal).
"""
import os
import queue
import threading
from tkinter import filedialog, messagebox

import customtkinter as ctk

from core import dividir as nucleo
from core.errores import ErrorPDF
from ui import graficos, tema
from ui.dividir_tablero import TableroPaginas

TITULO = "TMPDF"
REVISION_MS = 60  # cada cuánto se revisa lo que avisa el hilo

# (clave, título, explicación corta)
MODOS = (
    ("rangos", "Por rangos", "Escribe qué páginas va en cada archivo"),
    ("cada", "Cada cierto número de páginas", "Una por archivo, de 2 en 2…"),
    ("elegir", "Elegir páginas", "Marca con el mouse las que quieres sacar"),
)


def _plural(cantidad: int, singular: str, plural: str) -> str:
    return f"{cantidad} {singular if cantidad == 1 else plural}"


class _TarjetaModo(ctk.CTkFrame):
    """Una de las tres opciones para elegir cómo dividir (se ve resaltada si está elegida)."""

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
            self, text=detalle, font=ctk.CTkFont(size=12),
            text_color=tema.TEXTO_SUAVE, anchor="w", fg_color=tema.TARJETA,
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


class VistaDividir(ctk.CTkFrame):
    """Pantalla para dividir un PDF en varios."""

    def __init__(self, master, al_cerrar, al_abrir_resultado, ruta=None) -> None:
        """
        al_cerrar:          () vuelve a la pantalla de inicio.
        al_abrir_resultado: (ruta) abre el PDF recién creado en el visor.
        ruta:               PDF con el que empezar (si es None, se pide dentro de la pantalla).
        """
        super().__init__(master, fg_color="transparent")
        self._al_cerrar = al_cerrar
        self._al_abrir_resultado = al_abrir_resultado

        self._doc = None             # el PDF abierto solo para las miniaturas
        self._ruta = None
        self._nombre = ""
        self._total = 0

        self._modo = "rangos"
        self._marcadas = set()       # páginas marcadas en el modo «Elegir»
        self._ancla = None           # última página marcada (para Shift + clic)
        self._grupos = []            # el reparto actual: lista de listas de índices
        self._un_solo = False        # True si todo sale en un único PDF

        self._ocupado = False        # dividiendo
        self._cola = queue.Queue()   # avisos del hilo: (tipo, ...)
        self._revision = None        # id del after que revisa la cola
        self._iconos = {}

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._crear_zona_izquierda()
        self._crear_panel_derecho()
        self._cambiar_modo("rangos")

        if ruta:
            self._cargar(ruta)

    # ------------------------------------------------------------ diseño

    def _icono(self, nombre: str, color: str):
        clave = (nombre, color)
        if clave not in self._iconos:
            self._iconos[clave] = graficos.crear_icono(nombre, 18, color)
        return self._iconos[clave]

    def _actualizar_zoom(self, zoom: float) -> None:
        self._lbl_zoom.configure(text=f"{round(zoom * 100)}%")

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
        barra.grid(row=0, column=0, columnspan=2, sticky="ew", padx=(4, 12), pady=(4, 10))
        self._barra_herramientas = barra

        self._btn_cambiar = self._boton_herramienta(barra, "Cambiar PDF", "carpeta", self.cambiar_pdf)
        self._btn_cambiar.configure(border_color=tema.ACENTO)
        self._btn_cambiar.pack(side="left", padx=(0, 8))

        controles_zoom = ctk.CTkFrame(barra, fg_color="transparent")
        controles_zoom.pack(side="right", padx=(8, 0))
        estilo_zoom = dict(
            width=30, height=30, corner_radius=7, border_width=1,
            border_color=tema.BOTON_BORDE, fg_color=tema.BOTON,
            hover_color=tema.BOTON_HOVER, text_color=tema.TEXTO,
            font=ctk.CTkFont(size=16),
        )
        ctk.CTkButton(
            controles_zoom, text="−", command=lambda: self._tablero.cambiar_zoom(-0.1),
            **estilo_zoom,
        ).pack(side="left")
        self._lbl_zoom = ctk.CTkLabel(
            controles_zoom, text="100%", width=48, font=ctk.CTkFont(size=12),
            text_color=tema.TEXTO, cursor="hand2",
        )
        self._lbl_zoom.pack(side="left", padx=2)
        self._lbl_zoom.bind("<Button-1>", lambda _evento: self._tablero.restablecer_zoom())
        ctk.CTkButton(
            controles_zoom, text="+", command=lambda: self._tablero.cambiar_zoom(0.1),
            **estilo_zoom,
        ).pack(side="left")

        # Estos dos solo se ven en el modo «Elegir páginas».
        self._btn_todas = self._boton_herramienta(barra, "Marcar todas", "seleccion", self._marcar_todas)
        self._btn_ninguna = self._boton_herramienta(barra, "Quitar marcas", "cerrar", self._quitar_marcas)

        self._lbl_archivo = ctk.CTkLabel(
            barra, text="", font=ctk.CTkFont(size=13), text_color=tema.TEXTO_SUAVE,
        )
        self._lbl_archivo.pack(side="right", padx=(8, 0))

        marco = ctk.CTkFrame(zona, fg_color=tema.FONDO_VISOR, corner_radius=10)
        marco.grid(row=1, column=0, columnspan=2, sticky="nsew", padx=(4, 12), pady=(0, 4))
        marco.grid_columnconfigure(0, weight=1)
        marco.grid_rowconfigure(0, weight=1)

        self._tablero = TableroPaginas(
            marco, self._al_clic_pagina, self.cambiar_pdf, self._actualizar_zoom
        )
        self._tablero.grid(row=0, column=0, sticky="nsew", padx=(6, 0), pady=6)
        barra_scroll = ctk.CTkScrollbar(marco, orientation="vertical")
        barra_scroll.grid(row=0, column=1, sticky="ns", padx=(2, 4), pady=6)
        self._tablero.conectar_barra(barra_scroll)

    def _crear_panel_derecho(self) -> None:
        linea = ctk.CTkFrame(self, width=1, corner_radius=0, fg_color=tema.LINEA)
        linea.grid(row=0, column=1, sticky="ns")

        panel = ctk.CTkFrame(self, width=320, corner_radius=0, fg_color="transparent")
        panel.grid(row=0, column=2, sticky="ns")
        panel.pack_propagate(False)

        cabecera = ctk.CTkFrame(panel, fg_color="transparent")
        cabecera.pack(fill="x", padx=18, pady=(8, 0))
        ctk.CTkLabel(
            cabecera, text="Dividir PDF", font=ctk.CTkFont(size=20, weight="bold"),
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
            panel, text="¿Cómo quieres dividirlo?", font=ctk.CTkFont(size=13),
            text_color=tema.TEXTO_SUAVE, anchor="w",
        ).pack(fill="x", padx=18, pady=(12, 4))

        self._tarjetas = {}
        for clave, titulo, detalle in MODOS:
            tarjeta = _TarjetaModo(panel, clave, titulo, detalle, self._cambiar_modo)
            tarjeta.pack(fill="x", padx=18, pady=3)
            self._tarjetas[clave] = tarjeta

        # Opciones del modo elegido (solo se ve el bloque del modo activo).
        self._opciones = ctk.CTkFrame(panel, fg_color="transparent")
        self._opciones.pack(fill="x", padx=18, pady=(12, 0))
        self._bloques = {
            "rangos": self._crear_opciones_rangos(self._opciones),
            "cada": self._crear_opciones_cada(self._opciones),
            "elegir": self._crear_opciones_elegir(self._opciones),
        }

        # Abajo: resumen, ayuda o error, avance y botón principal.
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
            abajo, text="", font=ctk.CTkFont(size=12), text_color=tema.TEXTO_SUAVE,
            justify="left", anchor="w", wraplength=282,
        )
        self._lbl_resumen = ctk.CTkLabel(
            abajo, text="", font=ctk.CTkFont(size=14, weight="bold"), text_color=tema.TEXTO,
            justify="left", anchor="w", wraplength=282,
        )

        self._btn_dividir = ctk.CTkButton(
            abajo, text="Dividir PDF", height=50, corner_radius=10,
            image=graficos.crear_icono("dividir", 20, tema.BLANCO), compound="right",
            font=ctk.CTkFont(size=17, weight="bold"), text_color=tema.BLANCO,
            text_color_disabled=tema.BLANCO, fg_color=tema.ACENTO,
            hover_color=tema.ACENTO_FUERTE, command=self._dividir,
        )
        self._btn_dividir.pack(fill="x")

    def _fuente_pequena(self):
        return ctk.CTkFont(size=13)

    def _crear_opciones_rangos(self, padre):
        bloque = ctk.CTkFrame(padre, fg_color="transparent")
        ctk.CTkLabel(
            bloque, text="Páginas de cada archivo:", font=self._fuente_pequena(),
            text_color=tema.TEXTO, anchor="w",
        ).pack(fill="x")
        self._entrada_rangos = ctk.CTkEntry(
            bloque, height=38, corner_radius=8, border_color=tema.BOTON_BORDE,
            fg_color=tema.BLANCO, text_color=tema.TEXTO,
            placeholder_text="Ejemplo: 1-3, 5, 8-10", font=ctk.CTkFont(size=14),
        )
        self._entrada_rangos.pack(fill="x", pady=(4, 0))
        self._entrada_rangos.bind("<KeyRelease>", lambda _evento: self._recalcular())
        ctk.CTkLabel(
            bloque, text="Cada grupo separado por coma será un PDF.",
            font=ctk.CTkFont(size=12), text_color=tema.TEXTO_SUAVE, anchor="w",
        ).pack(fill="x", pady=(4, 0))

        self._var_unir = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            bloque, text="Unir todo en un único PDF", variable=self._var_unir,
            command=self._recalcular, font=self._fuente_pequena(), text_color=tema.TEXTO,
            checkbox_width=20, checkbox_height=20, corner_radius=5, border_width=2,
            fg_color=tema.ACENTO, hover_color=tema.ACENTO_FUERTE,
        ).pack(anchor="w", pady=(10, 0))
        return bloque

    def _crear_opciones_cada(self, padre):
        bloque = ctk.CTkFrame(padre, fg_color="transparent")
        ctk.CTkLabel(
            bloque, text="Cada archivo tendrá:", font=self._fuente_pequena(),
            text_color=tema.TEXTO, anchor="w",
        ).pack(fill="x")

        fila = ctk.CTkFrame(bloque, fg_color="transparent")
        fila.pack(fill="x", pady=(6, 0))
        estilo = dict(
            width=36, height=38, corner_radius=8, border_width=1, border_color=tema.BOTON_BORDE,
            fg_color=tema.BOTON, hover_color=tema.BOTON_HOVER, text_color=tema.TEXTO,
            font=ctk.CTkFont(size=18),
        )
        ctk.CTkButton(fila, text="−", command=lambda: self._cambiar_cantidad(-1), **estilo).pack(side="left")
        self._entrada_cada = ctk.CTkEntry(
            fila, width=64, height=38, corner_radius=8, border_color=tema.BOTON_BORDE,
            fg_color=tema.BLANCO, text_color=tema.TEXTO, justify="center", font=ctk.CTkFont(size=15),
        )
        self._entrada_cada.insert(0, "1")
        self._entrada_cada.pack(side="left", padx=6)
        self._entrada_cada.bind("<KeyRelease>", lambda _evento: self._recalcular())
        ctk.CTkButton(fila, text="+", command=lambda: self._cambiar_cantidad(1), **estilo).pack(side="left")
        ctk.CTkLabel(
            fila, text="páginas", font=self._fuente_pequena(), text_color=tema.TEXTO,
        ).pack(side="left", padx=(10, 0))

        ctk.CTkLabel(
            bloque, text="Con 1 página por archivo, cada página se guarda aparte.",
            font=ctk.CTkFont(size=12), text_color=tema.TEXTO_SUAVE, anchor="w",
            justify="left", wraplength=282,
        ).pack(fill="x", pady=(8, 0))
        return bloque

    def _crear_opciones_elegir(self, padre):
        bloque = ctk.CTkFrame(padre, fg_color="transparent")
        ctk.CTkLabel(
            bloque,
            text="Haz clic en las páginas que quieres sacar.\n"
                 "Con Shift + clic marcas varias seguidas.\n"
                 "Todas las marcadas se guardan en un solo PDF.",
            font=self._fuente_pequena(), text_color=tema.TEXTO, anchor="w",
            justify="left", wraplength=282,
        ).pack(fill="x")
        return bloque

    # ------------------------------------------------------------ estado

    @property
    def ocupada(self) -> bool:
        """True mientras se está dividiendo (la ventana no debe cerrarse)."""
        return self._ocupado

    def _cambiar_modo(self, clave: str) -> None:
        if self._ocupado:
            return
        self._modo = clave
        for nombre, tarjeta in self._tarjetas.items():
            tarjeta.seleccionar(nombre == clave)
        for nombre, bloque in self._bloques.items():
            if nombre == clave:
                bloque.pack(fill="x")
            else:
                bloque.pack_forget()

        # Los botones de marcar solo tienen sentido eligiendo páginas.
        self._btn_todas.pack_forget()
        self._btn_ninguna.pack_forget()
        if clave == "elegir":
            self._btn_todas.pack(side="left", padx=(0, 8))
            self._btn_ninguna.pack(side="left")
        self._btn_dividir.configure(text="Extraer páginas" if clave == "elegir" else "Dividir PDF")
        self._recalcular()

    def _recalcular(self) -> None:
        """Calcula qué archivos saldrían con lo que hay escrito o marcado y refresca todo."""
        grupos, un_solo, mensaje, hay_error = [], False, "", False

        if self._doc is None:
            mensaje = "Elige un PDF para empezar."
        elif self._modo == "rangos":
            texto = self._entrada_rangos.get().strip()
            if not texto:
                mensaje = "Escribe las páginas de cada archivo. Ejemplo: 1-3, 5, 8-10."
            else:
                try:
                    grupos = nucleo.leer_rangos(texto, self._total)
                except ValueError as error:
                    mensaje, hay_error = str(error), True
                else:
                    if not grupos:
                        mensaje = "Escribe al menos un rango. Ejemplo: 1-3."
                    un_solo = bool(self._var_unir.get())
        elif self._modo == "cada":
            texto = self._entrada_cada.get().strip()
            if not texto.isdigit() or int(texto) < 1:
                mensaje, hay_error = "Escribe un número mayor que 0.", True
            else:
                grupos = nucleo.grupos_cada(self._total, int(texto))
                if len(grupos) < 2:
                    mensaje = (
                        f"Así no hay nada que dividir: el PDF tiene {_plural(self._total, 'página', 'páginas')}."
                    )
                    grupos = []
        else:  # elegir
            if self._marcadas:
                grupos, un_solo = [sorted(self._marcadas)], True
            else:
                mensaje = "Marca al menos una página."

        self._grupos, self._un_solo = grupos, un_solo
        self._mostrar_vista_previa()
        self._mostrar_resumen(mensaje, hay_error)
        self._actualizar_botones()

    def _mostrar_vista_previa(self) -> None:
        if self._modo == "elegir":
            self._tablero.mostrar(None, set(self._marcadas))
        elif self._grupos:
            reparto = {}
            for numero, grupo in enumerate(self._grupos, start=1):
                for i in grupo:
                    reparto.setdefault(i, 1 if self._un_solo else numero)
            self._tablero.mostrar(reparto, None)
        else:
            self._tablero.mostrar(None, None)

    def _mostrar_resumen(self, mensaje: str, hay_error: bool) -> None:
        for widget in (self._lbl_resumen, self._lbl_ayuda):
            widget.pack_forget()
        if self._ocupado:
            return
        if self._grupos:
            archivos = 1 if self._un_solo else len(self._grupos)
            paginas = sum(len(grupo) for grupo in self._grupos)
            self._lbl_resumen.configure(
                text=f"Se {'creará' if archivos == 1 else 'crearán'} "
                     f"{_plural(archivos, 'archivo', 'archivos')} "
                     f"({_plural(paginas, 'página', 'páginas')})"
            )
            self._lbl_resumen.pack(fill="x", pady=(0, 8), before=self._btn_dividir)
        elif mensaje:
            self._lbl_ayuda.configure(
                text=mensaje, text_color=tema.PELIGRO if hay_error else tema.TEXTO_SUAVE,
            )
            self._lbl_ayuda.pack(fill="x", pady=(0, 8), before=self._btn_dividir)

    def _actualizar_botones(self) -> None:
        libre = not self._ocupado
        hay_pdf = self._doc is not None
        self._estado_boton(self._btn_cambiar, libre)
        self._estado_boton(self._btn_todas, libre and hay_pdf)
        self._estado_boton(self._btn_ninguna, libre and hay_pdf and bool(self._marcadas))
        self._btn_cerrar.configure(state="normal" if libre else "disabled")

        puede = libre and bool(self._grupos)
        self._btn_dividir.configure(
            state="normal" if puede else "disabled",
            fg_color=tema.ACENTO if puede else tema.ACENTO_DESACTIVADO,
        )

    def _estado_boton(self, boton, activo: bool) -> None:
        color = graficos.COLOR_ICONO if activo else graficos.COLOR_ICONO_DESACTIVADO
        boton.configure(
            state="normal" if activo else "disabled",
            image=self._icono(boton._icono_nombre, color),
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
            title="Elegir el PDF que quieres dividir",
            initialdir=os.path.dirname(self._ruta) if self._ruta else None,
            filetypes=[("Archivos PDF", "*.pdf")],
        )
        if ruta:
            self._cargar(ruta)

    def _cargar(self, ruta: str) -> None:
        try:
            doc = nucleo.abrir_en_memoria(ruta)
        except ErrorPDF as error:
            messagebox.showerror(TITULO, str(error), parent=self.winfo_toplevel())
            return

        # Primero la pantalla suelta el PDF viejo y solo después se cierra.
        self._tablero.establecer_documento(None)
        self._cerrar_doc()
        self._doc = doc
        self._ruta = os.path.abspath(ruta)
        self._nombre = os.path.basename(self._ruta)
        self._total = doc.page_count
        self._marcadas = set()
        self._ancla = None

        nombre = self._nombre if len(self._nombre) <= 36 else self._nombre[:33] + "…"
        self._lbl_archivo.configure(
            text=f"{nombre}  ·  {_plural(self._total, 'página', 'páginas')}"
        )
        self._tablero.establecer_documento(doc)
        self._recalcular()

    def _cerrar_doc(self) -> None:
        if self._doc is not None:
            try:
                self._doc.close()
            except Exception:
                pass
            self._doc = None

    # ----------------------------------------------- marcar páginas (Elegir)

    def _al_clic_pagina(self, indice: int, con_shift: bool) -> None:
        if self._ocupado or self._modo != "elegir":
            return
        if con_shift and self._ancla is not None:
            desde, hasta = sorted((self._ancla, indice))
            self._marcadas.update(range(desde, hasta + 1))
        else:
            self._marcadas ^= {indice}  # marca o desmarca
            self._ancla = indice
        self._recalcular()

    def _marcar_todas(self) -> None:
        if self._ocupado or self._doc is None:
            return
        self._marcadas = set(range(self._total))
        self._recalcular()

    def _quitar_marcas(self) -> None:
        if self._ocupado:
            return
        self._marcadas = set()
        self._ancla = None
        self._recalcular()

    def _cambiar_cantidad(self, paso: int) -> None:
        """Botones − y + del modo «Cada N páginas»."""
        texto = self._entrada_cada.get().strip()
        actual = int(texto) if texto.isdigit() else 1
        tope = max(1, self._total)
        nuevo = max(1, min(tope, actual + paso))
        self._entrada_cada.delete(0, "end")
        self._entrada_cada.insert(0, str(nuevo))
        self._recalcular()

    # ---------------------------------------------------- dividir (hilo)

    def _dividir(self) -> None:
        if self._ocupado or not self._grupos or self._doc is None:
            return
        ruta, grupos, un_solo = self._ruta, [list(g) for g in self._grupos], self._un_solo
        base = os.path.splitext(self._nombre)[0]
        ventana = self.winfo_toplevel()

        if un_solo:
            sufijo = "seleccion" if self._modo == "elegir" else "rangos"
            destino = filedialog.asksaveasfilename(
                parent=ventana,
                title="Guardar el PDF nuevo",
                defaultextension=".pdf",
                initialdir=os.path.dirname(ruta),
                initialfile=f"{base}_{sufijo}.pdf",
                filetypes=[("Archivos PDF", "*.pdf")],
            )
        else:
            padre = filedialog.askdirectory(
                parent=ventana,
                title="¿Dónde guardo los archivos? (se creará una carpeta nueva ahí)",
                initialdir=os.path.dirname(ruta),
                mustexist=True,
            )
            destino = nucleo.carpeta_nueva(padre, base) if padre else ""
        if not destino:
            return

        self._ocupado = True
        self._tablero.congelar(True)  # el hilo va a usar el PDF; la pantalla no lo toca mientras tanto
        self._mostrar_avance("Preparando…", 0.0)
        self._lbl_avance.pack(fill="x", pady=(0, 6), before=self._btn_dividir)
        self._barra_avance.pack(fill="x", pady=(0, 12), before=self._btn_dividir)
        self._recalcular()

        def trabajo():
            try:
                archivos = nucleo.dividir(
                    ruta, grupos, destino, un_solo,
                    lambda texto, fraccion: self._cola.put(("avance", texto, fraccion)),
                )
                self._cola.put(("dividido", destino, archivos))
            except ErrorPDF as error:
                self._cola.put(("fallo", str(error)))
            except Exception:
                self._cola.put(("fallo", "Ocurrió un error inesperado al dividir el PDF."))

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
        elif tipo == "dividido":
            self._terminar()
            _, destino, archivos = aviso
            if len(archivos) == 1:
                abrir = messagebox.askyesno(
                    TITULO,
                    f"Se creó «{os.path.basename(archivos[0])}».\n\n¿Quieres abrirlo ahora?",
                    parent=ventana,
                )
                if abrir:
                    # Se abre un instante después: abrirlo destruye esta pantalla y no debe pasar a mitad de este método.
                    ventana.after(10, lambda: self._al_abrir_resultado(archivos[0]))
            else:
                abrir = messagebox.askyesno(
                    TITULO,
                    f"Se crearon {len(archivos)} archivos en la carpeta «{os.path.basename(destino)}».\n\n"
                    "¿Quieres abrir la carpeta?",
                    parent=ventana,
                )
                if abrir:
                    self._abrir_carpeta(destino)

    def _abrir_carpeta(self, carpeta: str) -> None:
        try:
            os.startfile(carpeta)  # Windows: abre el Explorador
        except (AttributeError, OSError):
            messagebox.showinfo(
                TITULO, f"Los archivos están en:\n{carpeta}", parent=self.winfo_toplevel()
            )

    def _terminar(self) -> None:
        self._ocupado = False
        self._barra_avance.set(0)
        self._lbl_avance.pack_forget()
        self._barra_avance.pack_forget()
        self._tablero.congelar(False)
        self._recalcular()

    def destroy(self) -> None:
        if self._revision is not None:
            try:
                self.after_cancel(self._revision)
            except Exception:
                pass
            self._revision = None
        # Primero la pantalla suelta el PDF y solo después se cierra el archivo.
        try:
            self._tablero.establecer_documento(None)
        except Exception:
            pass
        self._cerrar_doc()
        super().destroy()
