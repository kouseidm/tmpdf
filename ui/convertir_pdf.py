"""Pantalla «Convertir a PDF».

A la izquierda está la lista de archivos (Word, PowerPoint, Excel e imágenes);
cada fila tiene flechas para cambiar el orden y una «x» para quitarla.
A la derecha, las opciones y el botón «Convertir a PDF».

- Por defecto cada archivo se convierte en su propio PDF (dentro de una carpeta nueva).
- Con «Unir todo en un único PDF» salen todos en un solo archivo, en el orden de la lista.

Convertir se hace en un hilo aparte para que la ventana no se congele; el hilo
avisa su avance por una cola y la ventana la revisa cada pocos milisegundos
(Tkinter solo se puede tocar desde el hilo principal).
"""
import os
import queue
import threading
from tkinter import filedialog, messagebox

import customtkinter as ctk

from core import convertir as nucleo
from core.errores import ErrorPDF
from ui import graficos, tema

TITULO = "TMPDF"
REVISION_MS = 60  # cada cuánto se revisa lo que avisa el hilo

# tipo -> (texto de la etiqueta, color fuerte, color suave)
_NOMBRES_ETIQUETA = {"word": "WORD", "ppt": "PPT", "excel": "EXCEL", "imagen": "IMAGEN"}


def _etiqueta(tipo):
    """(texto, color fuerte, color suave) del tipo, según el modo activo."""
    fuerte, suave = tema.ETIQUETAS[tipo]
    return _NOMBRES_ETIQUETA[tipo], fuerte, suave
TAMANOS = {"Igual a la imagen": "imagen", "Hoja A4": "a4"}


def _plural(cantidad: int, singular: str, plural: str) -> str:
    return f"{cantidad} {singular if cantidad == 1 else plural}"


def _patron(*tipos) -> str:
    """Patrón de extensiones para el diálogo de archivos: «*.doc *.docx …»."""
    return " ".join(f"*{extension}" for tipo in tipos for extension in nucleo.TIPOS[tipo])


class VistaConvertir(ctk.CTkFrame):
    """Pantalla para convertir Word, PowerPoint, Excel e imágenes a PDF."""

    def __init__(self, master, al_cerrar, al_abrir_resultado) -> None:
        """
        al_cerrar:          () vuelve a la pantalla de inicio.
        al_abrir_resultado: (ruta) abre el PDF recién creado en el visor.
        """
        super().__init__(master, fg_color="transparent")
        self._al_cerrar = al_cerrar
        self._al_abrir_resultado = al_abrir_resultado

        self._archivos = []          # (ruta, tipo) de cada archivo agregado, en orden
        self._motores = nucleo.motores_disponibles()  # qué programa convierte cada tipo en este PC
        self._ocupado = False        # convirtiendo
        self._cola = queue.Queue()   # avisos del hilo: (tipo, ...)
        self._revision = None        # id del after que revisa la cola
        self._iconos = {}

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._crear_zona_izquierda()
        self._crear_panel_derecho()
        self._actualizar()

    # ------------------------------------------------------------ diseño

    def _icono(self, nombre: str, color: str):
        clave = (nombre, color)
        if clave not in self._iconos:
            self._iconos[clave] = graficos.crear_icono(nombre, 18, color)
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
        self._btn_agregar = self._boton_herramienta(barra, "Agregar archivos", "mas", self.agregar)
        self._btn_agregar.configure(border_color=tema.ACENTO)
        self._btn_agregar.pack(side="left", padx=(0, 8))
        self._btn_quitar_todos = self._boton_herramienta(
            barra, "Quitar todos", "papelera", self._quitar_todos
        )
        self._btn_quitar_todos.pack(side="left")

        marco = ctk.CTkFrame(zona, fg_color=tema.FONDO_VISOR, corner_radius=10)
        marco.grid(row=1, column=0, sticky="nsew", padx=(4, 12), pady=(0, 4))
        marco.grid_columnconfigure(0, weight=1)
        marco.grid_rowconfigure(0, weight=1)
        self._lista = ctk.CTkScrollableFrame(marco, fg_color="transparent", corner_radius=10)
        self._lista.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)
        self._lista.grid_columnconfigure(0, weight=1)

    def _crear_panel_derecho(self) -> None:
        linea = ctk.CTkFrame(self, width=1, corner_radius=0, fg_color=tema.LINEA)
        linea.grid(row=0, column=1, sticky="ns")

        panel = ctk.CTkFrame(self, width=320, corner_radius=0, fg_color="transparent")
        panel.grid(row=0, column=2, sticky="ns")
        panel.pack_propagate(False)

        cabecera = ctk.CTkFrame(panel, fg_color="transparent")
        cabecera.pack(fill="x", padx=18, pady=(8, 0))
        ctk.CTkLabel(
            cabecera, text="Convertir a PDF", font=ctk.CTkFont(size=20, weight="bold"),
            text_color=tema.TEXTO,
        ).pack(side="left")
        self._btn_cerrar = ctk.CTkButton(
            cabecera, text="", width=32, height=32, corner_radius=8,
            image=self._icono("cerrar", graficos.COLOR_ICONO),
            fg_color="transparent", hover_color=tema.BOTON_HOVER,
            command=self._al_cerrar,
        )
        self._btn_cerrar.pack(side="right")

        aviso = ctk.CTkFrame(
            panel, fg_color=tema.ACENTO_SUAVE, border_width=1,
            border_color=tema.ACENTO, corner_radius=10,
        )
        aviso.pack(fill="x", padx=18, pady=(16, 0))
        ctk.CTkLabel(
            aviso,
            text="Acepta Word, PowerPoint, Excel e imágenes (PNG, JPG…). "
                 "Cada archivo se convierte en su propio PDF.",
            font=ctk.CTkFont(size=13), text_color=tema.TEXTO,
            justify="left", wraplength=256,
        ).pack(padx=14, pady=12, anchor="w")

        # Opciones.
        opciones = ctk.CTkFrame(panel, fg_color="transparent")
        opciones.pack(fill="x", padx=18, pady=(16, 0))
        self._var_unir = ctk.BooleanVar(value=False)
        self._casilla_unir = ctk.CTkCheckBox(
            opciones, text="Unir todo en un único PDF", variable=self._var_unir,
            command=self._actualizar, font=ctk.CTkFont(size=13), text_color=tema.TEXTO,
            text_color_disabled=tema.TEXTO_DESACTIVADO,
            checkbox_width=20, checkbox_height=20, corner_radius=5, border_width=2,
            fg_color=tema.ACENTO, hover_color=tema.ACENTO_FUERTE,
        )
        self._casilla_unir.pack(anchor="w")

        # Esta parte solo se ve si en la lista hay imágenes.
        self._opciones_imagen = ctk.CTkFrame(opciones, fg_color="transparent")
        ctk.CTkLabel(
            self._opciones_imagen, text="Tamaño de página de las imágenes:",
            font=ctk.CTkFont(size=13), text_color=tema.TEXTO, anchor="w",
        ).pack(fill="x", pady=(14, 4))
        self._tamano = ctk.CTkSegmentedButton(
            self._opciones_imagen, values=list(TAMANOS), height=34,
            selected_color=tema.ACENTO, selected_hover_color=tema.ACENTO_FUERTE,
            unselected_color=tema.BOTON, unselected_hover_color=tema.BOTON_HOVER,
            text_color=tema.TEXTO, font=ctk.CTkFont(size=13),
        )
        self._tamano.set(next(iter(TAMANOS)))
        self._tamano.pack(fill="x")

        # Abajo: avance, ayuda o error, resumen y botón principal.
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
        self._btn_convertir = ctk.CTkButton(
            abajo, text="Convertir a PDF", height=50, corner_radius=10,
            image=graficos.crear_icono("convertir", 20, tema.BLANCO), compound="right",
            font=ctk.CTkFont(size=17, weight="bold"), text_color=tema.BLANCO,
            text_color_disabled=tema.BLANCO, fg_color=tema.ACENTO,
            hover_color=tema.ACENTO_FUERTE, command=self._convertir,
        )
        self._btn_convertir.pack(fill="x")

    # ------------------------------------------------------------ lista

    def _dibujar_lista(self) -> None:
        for fila in self._lista.winfo_children():
            fila.destroy()

        if not self._archivos:
            vacio = ctk.CTkFrame(self._lista, fg_color="transparent")
            vacio.grid(row=0, column=0, pady=70)
            icono = ctk.CTkLabel(
                vacio, text="",
                image=graficos.crear_icono("archivo_mas", 56, tema.ICONO_ZONA, grosor=1.6),
            )
            icono.pack()
            titulo = ctk.CTkLabel(
                vacio, text="Agrega archivos para convertirlos", font=ctk.CTkFont(size=16),
                text_color=tema.TEXTO,
            )
            titulo.pack(pady=(10, 2))
            detalle = ctk.CTkLabel(
                vacio, text="Word, PowerPoint, Excel o imágenes", font=ctk.CTkFont(size=13),
                text_color=tema.TEXTO_SUAVE,
            )
            detalle.pack()
            for widget in (vacio, icono, titulo, detalle):
                widget.bind("<Button-1>", lambda _evento: self.agregar())
                try:
                    widget.configure(cursor="hand2")
                except Exception:
                    pass  # el cursor es solo un detalle visual
            return

        libre = not self._ocupado
        ultimo = len(self._archivos) - 1
        for i, (ruta, tipo) in enumerate(self._archivos):
            texto, fuerte, suave = _etiqueta(tipo)
            fila = ctk.CTkFrame(
                self._lista, fg_color=tema.TARJETA, border_width=1,
                border_color=tema.TARJETA_BORDE, corner_radius=10,
            )
            fila.grid(row=i, column=0, sticky="ew", padx=4, pady=3)
            fila.grid_columnconfigure(1, weight=1)

            ctk.CTkLabel(
                fila, text=texto, width=64, height=24, corner_radius=6,
                fg_color=suave, text_color=fuerte, font=ctk.CTkFont(size=11, weight="bold"),
            ).grid(row=0, column=0, padx=(12, 10), pady=12)

            nombre = os.path.basename(ruta)
            nombre = nombre if len(nombre) <= 44 else nombre[:41] + "…"
            ctk.CTkLabel(
                fila, text=f"{i + 1}.  {nombre}", font=ctk.CTkFont(size=13),
                text_color=tema.TEXTO, anchor="w",
            ).grid(row=0, column=1, sticky="ew")

            for columna, (simbolo, activo, comando) in enumerate((
                ("▲", libre and i > 0, lambda i=i: self._mover(i, -1)),
                ("▼", libre and i < ultimo, lambda i=i: self._mover(i, 1)),
                ("✕", libre, lambda i=i: self._quitar(i)),
            ), start=2):
                ctk.CTkButton(
                    fila, text=simbolo, width=30, height=30, corner_radius=8,
                    fg_color="transparent", hover_color=tema.BOTON_HOVER,
                    text_color=tema.PELIGRO if simbolo == "✕" else tema.TEXTO,
                    text_color_disabled=tema.TEXTO_DESACTIVADO,
                    font=ctk.CTkFont(size=12), state="normal" if activo else "disabled",
                    command=comando,
                ).grid(row=0, column=columna, padx=(0, 8 if columna == 4 else 0))

    # ------------------------------------------------------------ estado

    @property
    def ocupada(self) -> bool:
        """True mientras se está convirtiendo (la ventana no debe cerrarse)."""
        return self._ocupado

    def _actualizar(self) -> None:
        """Refresca la lista, el resumen y qué botones se pueden usar."""
        self._dibujar_lista()
        cantidad = len(self._archivos)
        tipos = {tipo for _, tipo in self._archivos}
        faltan = nucleo.tipos_sin_motor(tipos, self._motores)
        libre = not self._ocupado

        self._estado_boton(self._btn_agregar, libre)
        self._estado_boton(self._btn_quitar_todos, libre and cantidad > 0)
        self._btn_cerrar.configure(state="normal" if libre else "disabled")

        # Unir solo tiene sentido con 2 o más archivos.
        if cantidad < 2:
            self._var_unir.set(False)
        self._casilla_unir.configure(state="normal" if libre and cantidad >= 2 else "disabled")

        if "imagen" in tipos:
            self._opciones_imagen.pack(fill="x")
        else:
            self._opciones_imagen.pack_forget()

        puede = libre and cantidad > 0 and not faltan
        self._btn_convertir.configure(
            state="normal" if puede else "disabled",
            fg_color=tema.ACENTO if puede else tema.ACENTO_DESACTIVADO,
        )

        # Encima del botón: avance (mientras trabaja), un aviso o el resumen.
        for widget in (self._lbl_resumen, self._lbl_ayuda):
            widget.pack_forget()
        if self._ocupado:
            return
        if cantidad == 0:
            self._mostrar_ayuda("Agrega al menos un archivo para empezar.", False)
        elif faltan:
            self._mostrar_ayuda(
                f"Para convertir {', '.join(faltan)} necesitas Microsoft Office o LibreOffice "
                "(gratis: libreoffice.org). Instala uno y vuelve a abrir TmPDF.",
                True,
            )
        else:
            salen = 1 if self._var_unir.get() or cantidad == 1 else cantidad
            self._lbl_resumen.configure(
                text=f"Se {'creará' if salen == 1 else 'crearán'} {_plural(salen, 'archivo', 'archivos')} PDF"
            )
            self._lbl_resumen.pack(fill="x", pady=(0, 8), before=self._btn_convertir)

    def _mostrar_ayuda(self, texto: str, es_error: bool) -> None:
        self._lbl_ayuda.configure(text=texto, text_color=tema.PELIGRO if es_error else tema.TEXTO_SUAVE)
        self._lbl_ayuda.pack(fill="x", pady=(0, 8), before=self._btn_convertir)

    def _estado_boton(self, boton, activo: bool) -> None:
        color = graficos.COLOR_ICONO if activo else graficos.COLOR_ICONO_DESACTIVADO
        boton.configure(
            state="normal" if activo else "disabled",
            image=self._icono(boton._icono_nombre, color),
        )

    def _mostrar_avance(self, texto: str, fraccion: float) -> None:
        self._lbl_avance.configure(text=texto)
        self._barra_avance.set(max(0.0, min(1.0, fraccion)))

    # ------------------------------------------------------------ acciones

    def agregar(self) -> None:
        """Pide uno o varios archivos y los suma al final de la lista."""
        if self._ocupado:
            return
        rutas = filedialog.askopenfilenames(
            parent=self.winfo_toplevel(),
            title="Agregar archivos",
            filetypes=[
                ("Todos los compatibles", _patron("word", "ppt", "excel", "imagen")),
                ("Word", _patron("word")),
                ("PowerPoint", _patron("ppt")),
                ("Excel", _patron("excel")),
                ("Imágenes", _patron("imagen")),
            ],
        )
        no_validos = []
        for ruta in rutas:
            tipo = nucleo.tipo_de(ruta)
            if tipo is None:
                no_validos.append(os.path.basename(ruta))
            else:
                self._archivos.append((os.path.abspath(ruta), tipo))
        if no_validos:
            messagebox.showwarning(
                TITULO,
                "Estos archivos no se pueden convertir y no se agregaron:\n\n"
                + "\n".join(f"• {nombre}" for nombre in no_validos),
                parent=self.winfo_toplevel(),
            )
        if rutas:
            self._actualizar()

    def _quitar(self, indice: int) -> None:
        if self._ocupado or not 0 <= indice < len(self._archivos):
            return
        del self._archivos[indice]
        self._actualizar()

    def _mover(self, indice: int, paso: int) -> None:
        nuevo = indice + paso
        if self._ocupado or not 0 <= nuevo < len(self._archivos):
            return
        self._archivos[indice], self._archivos[nuevo] = self._archivos[nuevo], self._archivos[indice]
        self._actualizar()

    def _quitar_todos(self) -> None:
        if self._ocupado or not self._archivos:
            return
        if len(self._archivos) > 1 and not messagebox.askyesno(
            TITULO, "¿Quieres quitar todos los archivos de la lista?\n\nLos archivos no se borran.",
            parent=self.winfo_toplevel(),
        ):
            return
        self._archivos.clear()
        self._actualizar()

    # ------------------------------------------------ convertir (hilo)

    def _convertir(self) -> None:
        if self._ocupado or not self._archivos:
            return
        rutas = [ruta for ruta, _ in self._archivos]
        unir = bool(self._var_unir.get())
        tamano = TAMANOS[self._tamano.get()]
        ventana = self.winfo_toplevel()
        un_archivo = unir or len(rutas) == 1
        inicial = os.path.dirname(rutas[0])

        if un_archivo:
            sugerido = "unido.pdf" if len(rutas) > 1 else os.path.splitext(os.path.basename(rutas[0]))[0] + ".pdf"
            destino = filedialog.asksaveasfilename(
                parent=ventana, title="Guardar el PDF", defaultextension=".pdf",
                initialdir=inicial, initialfile=sugerido, filetypes=[("Archivos PDF", "*.pdf")],
            )
        else:
            padre = filedialog.askdirectory(
                parent=ventana,
                title="¿Dónde guardo los PDF? (se creará una carpeta nueva ahí)",
                initialdir=inicial, mustexist=True,
            )
            destino = nucleo.carpeta_nueva(padre) if padre else ""
        if not destino:
            return

        self._ocupado = True
        self._mostrar_avance("Preparando…", 0.0)
        self._lbl_avance.pack(fill="x", pady=(0, 6), before=self._btn_convertir)
        self._barra_avance.pack(fill="x", pady=(0, 12), before=self._btn_convertir)
        self._actualizar()

        def trabajo():
            try:
                creados, fallos = nucleo.convertir(
                    rutas, destino, unir, tamano,
                    lambda texto, fraccion: self._cola.put(("avance", texto, fraccion)),
                )
                self._cola.put(("convertido", destino, creados, fallos))
            except ErrorPDF as error:
                self._cola.put(("fallo", str(error)))
            except Exception:
                self._cola.put(("fallo", "Ocurrió un error inesperado al convertir los archivos."))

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
        elif tipo == "convertido":
            self._terminar()
            _, destino, creados, fallos = aviso
            if fallos:
                detalle = "\n".join(f"• {nombre}: {mensaje}" for nombre, mensaje in fallos)
                messagebox.showwarning(
                    TITULO, f"Algunos archivos no se pudieron convertir:\n\n{detalle}", parent=ventana
                )
            if len(creados) == 1:
                abrir = messagebox.askyesno(
                    TITULO,
                    f"Se creó «{os.path.basename(creados[0])}».\n\n¿Quieres abrirlo ahora?",
                    parent=ventana,
                )
                if abrir:
                    # Se abre un instante después: abrirlo destruye esta pantalla y no debe pasar a mitad de este método.
                    ventana.after(10, lambda: self._al_abrir_resultado(creados[0]))
            else:
                abrir = messagebox.askyesno(
                    TITULO,
                    f"Se crearon {len(creados)} PDF en la carpeta «{os.path.basename(destino)}».\n\n"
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
        self._actualizar()

    def destroy(self) -> None:
        if self._revision is not None:
            try:
                self.after_cancel(self._revision)
            except Exception:
                pass
            self._revision = None
        super().destroy()
