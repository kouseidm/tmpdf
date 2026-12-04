"""Pantalla «Unir PDF».

A la izquierda están las tarjetas de los PDF (se arrastran para ordenarlas) y
una barra con Agregar PDF, Ordenar A-Z y Quitar todos. A la derecha, el
resumen y el botón «Unir PDF».

Leer los archivos y unirlos se hace en un hilo aparte para que la ventana no se
congele; el hilo avisa su avance por una cola y la ventana la revisa cada
pocos milisegundos (Tkinter solo se puede tocar desde el hilo principal).
"""
import os
import queue
import threading
from tkinter import filedialog, messagebox

import customtkinter as ctk

from core import unir as nucleo_unir
from core.errores import ErrorPDF
from ui import graficos, tema
from ui.unir_tablero import MINI_ALTO, MINI_ANCHO, TableroPDF

TITULO = "TMPDF"
MINIMO_PDF = 2          # con menos de 2 archivos no hay nada que unir
REVISION_MS = 60        # cada cuánto se revisa lo que avisa el hilo


class VistaUnir(ctk.CTkFrame):
    """Pantalla para unir varios PDF en uno solo."""

    def __init__(self, master, al_cerrar, al_abrir_resultado) -> None:
        """
        al_cerrar:          () vuelve a la pantalla de inicio.
        al_abrir_resultado: (ruta) abre el PDF recién creado en el visor.
        """
        super().__init__(master, fg_color="transparent")
        self._al_cerrar = al_cerrar
        self._al_abrir_resultado = al_abrir_resultado

        self._entradas = []          # InfoPDF de cada PDF agregado, en el orden de unión
        self._ocupado = False        # leyendo archivos o uniendo
        self._cola = queue.Queue()   # avisos del hilo: (tipo, ...)
        self._errores_lectura = []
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
        barra.grid(row=0, column=0, columnspan=2, sticky="ew", padx=(4, 12), pady=(4, 10))

        self._btn_agregar = self._boton_herramienta(barra, "Agregar PDF", "mas", self.agregar_pdf)
        self._btn_agregar.configure(border_color=tema.ACENTO)
        self._btn_agregar.pack(side="left", padx=(0, 8))
        self._btn_ordenar = self._boton_herramienta(barra, "Ordenar A-Z", "orden_az", self._ordenar_az)
        self._btn_ordenar.pack(side="left", padx=(0, 8))
        self._btn_quitar_todos = self._boton_herramienta(
            barra, "Quitar todos", "papelera", self._quitar_todos
        )
        self._btn_quitar_todos.pack(side="left")

        marco = ctk.CTkFrame(zona, fg_color=tema.FONDO_VISOR, corner_radius=10)
        marco.grid(row=1, column=0, columnspan=2, sticky="nsew", padx=(4, 12), pady=(0, 4))
        marco.grid_columnconfigure(0, weight=1)
        marco.grid_rowconfigure(0, weight=1)

        self._tablero = TableroPDF(marco, self._quitar, self._mover, self.agregar_pdf)
        self._tablero.grid(row=0, column=0, sticky="nsew", padx=(6, 0), pady=6)
        barra_scroll = ctk.CTkScrollbar(marco, orientation="vertical")
        barra_scroll.grid(row=0, column=1, sticky="ns", padx=(2, 4), pady=6)
        self._tablero.conectar_barra(barra_scroll)

    def _crear_panel_derecho(self) -> None:
        linea = ctk.CTkFrame(self, width=1, corner_radius=0, fg_color=tema.LINEA)
        linea.grid(row=0, column=1, sticky="ns")

        panel = ctk.CTkFrame(self, width=300, corner_radius=0, fg_color="transparent")
        panel.grid(row=0, column=2, sticky="ns")
        panel.pack_propagate(False)

        cabecera = ctk.CTkFrame(panel, fg_color="transparent")
        cabecera.pack(fill="x", padx=18, pady=(8, 0))
        ctk.CTkLabel(
            cabecera, text="Unir PDF", font=ctk.CTkFont(size=20, weight="bold"),
            text_color=tema.TEXTO,
        ).pack(side="left")
        self._btn_cerrar = ctk.CTkButton(
            cabecera, text="", width=32, height=32, corner_radius=8,
            image=self._icono("cerrar", graficos.COLOR_ICONO),
            fg_color="transparent", hover_color=tema.BOTON_HOVER,
            command=self._al_cerrar,
        )
        self._btn_cerrar.pack(side="right")

        # Explicación breve de cómo se ordena.
        aviso = ctk.CTkFrame(
            panel, fg_color=tema.ACENTO_SUAVE, border_width=1,
            border_color=tema.ACENTO, corner_radius=10,
        )
        aviso.pack(fill="x", padx=18, pady=(16, 0))
        ctk.CTkLabel(
            aviso,
            text="Arrastra las tarjetas para cambiar el orden. "
                 "Se unirán en el orden en que las ves: de izquierda a derecha y de arriba abajo.",
            font=ctk.CTkFont(size=13), text_color=tema.TEXTO,
            justify="left", wraplength=236,
        ).pack(padx=14, pady=12, anchor="w")

        # Resumen de lo que se va a unir.
        resumen = ctk.CTkFrame(
            panel, fg_color=tema.TARJETA, border_width=1,
            border_color=tema.TARJETA_BORDE, corner_radius=10,
        )
        resumen.pack(fill="x", padx=18, pady=(14, 0))
        self._lbl_archivos = self._fila_resumen(resumen, "Archivos", 0)
        self._lbl_paginas = self._fila_resumen(resumen, "Páginas en total", 1)

        # Abajo: avance, ayuda y botón principal.
        abajo = ctk.CTkFrame(panel, fg_color="transparent")
        abajo.pack(side="bottom", fill="x", padx=18, pady=(0, 6))

        self._lbl_avance = ctk.CTkLabel(
            abajo, text="", font=ctk.CTkFont(size=12), text_color=tema.TEXTO_SUAVE,
            justify="left", anchor="w", wraplength=262,
        )
        self._barra_avance = ctk.CTkProgressBar(
            abajo, height=8, progress_color=tema.ACENTO, fg_color=tema.LINEA,
        )
        self._barra_avance.set(0)
        self._lbl_ayuda = ctk.CTkLabel(
            abajo, text=f"Agrega al menos {MINIMO_PDF} PDF para poder unirlos.",
            font=ctk.CTkFont(size=12), text_color=tema.TEXTO_SUAVE,
            justify="left", anchor="w", wraplength=262,
        )

        self._btn_unir = ctk.CTkButton(
            abajo, text="Unir PDF", height=50, corner_radius=10,
            image=graficos.crear_icono("unir", 20, tema.BLANCO), compound="right",
            font=ctk.CTkFont(size=17, weight="bold"), text_color=tema.BLANCO,
            text_color_disabled=tema.BLANCO, fg_color=tema.ACENTO,
            hover_color=tema.ACENTO_FUERTE, command=self._unir,
        )
        self._btn_unir.pack(fill="x")

    def _fila_resumen(self, padre, texto: str, fila: int):
        """Una fila «texto ..... valor» del resumen. Devuelve la etiqueta del valor."""
        padre.grid_columnconfigure(0, weight=1)
        arriba = 12 if fila == 0 else 4
        abajo = 12 if fila == 1 else 4
        ctk.CTkLabel(
            padre, text=texto, font=ctk.CTkFont(size=13), text_color=tema.TEXTO_SUAVE,
        ).grid(row=fila, column=0, sticky="w", padx=(14, 6), pady=(arriba, abajo))
        valor = ctk.CTkLabel(
            padre, text="0", font=ctk.CTkFont(size=15, weight="bold"), text_color=tema.TEXTO,
        )
        valor.grid(row=fila, column=1, sticky="e", padx=(6, 14), pady=(arriba, abajo))
        return valor

    # ------------------------------------------------------------ estado

    @property
    def ocupada(self) -> bool:
        """True mientras se leen archivos o se está uniendo (la ventana no debe cerrarse)."""
        return self._ocupado

    def _actualizar(self) -> None:
        """Refresca las tarjetas, el resumen y qué botones se pueden usar."""
        self._tablero.establecer(self._entradas)
        cantidad = len(self._entradas)
        self._lbl_archivos.configure(text=str(cantidad))
        self._lbl_paginas.configure(text=str(sum(e.paginas for e in self._entradas)))

        libre = not self._ocupado
        self._estado_boton(self._btn_agregar, libre)
        self._estado_boton(self._btn_ordenar, libre and cantidad > 1)
        self._estado_boton(self._btn_quitar_todos, libre and cantidad > 0)
        self._btn_cerrar.configure(state="normal" if libre else "disabled")

        puede_unir = libre and cantidad >= MINIMO_PDF
        self._btn_unir.configure(
            state="normal" if puede_unir else "disabled",
            fg_color=tema.ACENTO if puede_unir else tema.ACENTO_DESACTIVADO,
        )
        self._actualizar_pie()

    def _actualizar_pie(self) -> None:
        """Encima del botón se ve: el avance (mientras trabaja), la ayuda (si faltan PDF) o nada."""
        for widget in (self._lbl_avance, self._barra_avance, self._lbl_ayuda):
            widget.pack_forget()
        if self._ocupado:
            self._lbl_avance.pack(fill="x", pady=(0, 6), before=self._btn_unir)
            self._barra_avance.pack(fill="x", pady=(0, 12), before=self._btn_unir)
        elif len(self._entradas) < MINIMO_PDF:
            self._lbl_ayuda.pack(fill="x", pady=(0, 8), before=self._btn_unir)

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

    def agregar_pdf(self) -> None:
        """Pide uno o varios PDF y los suma al final de la lista."""
        if self._ocupado:
            return
        rutas = filedialog.askopenfilenames(
            parent=self.winfo_toplevel(),
            title="Agregar PDF",
            filetypes=[("Archivos PDF", "*.pdf")],
        )
        if rutas:
            self._leer_archivos(list(rutas))

    def _quitar(self, indice: int) -> None:
        if self._ocupado or not 0 <= indice < len(self._entradas):
            return
        del self._entradas[indice]
        self._actualizar()

    def _mover(self, indice: int, hueco: int) -> None:
        """Pasa la tarjeta `indice` al hueco indicado (0 = antes de la primera, total = al final)."""
        if self._ocupado or not 0 <= indice < len(self._entradas):
            return
        entrada = self._entradas.pop(indice)
        if hueco > indice:
            hueco -= 1  # al sacarla, los de la derecha corren un lugar
        self._entradas.insert(hueco, entrada)
        self._actualizar()

    def _ordenar_az(self) -> None:
        if self._ocupado:
            return
        self._entradas.sort(key=lambda e: nucleo_unir.clave_orden(e.nombre))
        self._actualizar()

    def _quitar_todos(self) -> None:
        if self._ocupado or not self._entradas:
            return
        if len(self._entradas) > 1 and not messagebox.askyesno(
            TITULO, "¿Quieres quitar todos los PDF de la lista?\n\nLos archivos no se borran.",
            parent=self.winfo_toplevel(),
        ):
            return
        self._entradas.clear()
        self._actualizar()

    # ------------------------------------------------ leer archivos (hilo)

    def _leer_archivos(self, rutas) -> None:
        self._ocupado = True
        self._errores_lectura = []
        self._mostrar_avance("Leyendo archivos…", 0.0)
        self._actualizar()

        def trabajo():
            total = len(rutas)
            for numero, ruta in enumerate(rutas, start=1):
                try:
                    info = nucleo_unir.leer_info(ruta, MINI_ANCHO, MINI_ALTO)
                    self._cola.put(("info", info))
                except ErrorPDF as error:
                    self._cola.put(("error_lectura", str(error)))
                except Exception:
                    nombre = os.path.basename(ruta)
                    self._cola.put(("error_lectura", f"No se pudo leer «{nombre}»."))
                self._cola.put(("avance", f"Leyendo archivos… {numero} de {total}", numero / total))
            self._cola.put(("lectura_lista",))

        threading.Thread(target=trabajo, daemon=True).start()
        self._programar_revision()

    # ---------------------------------------------------- unir (hilo)

    def _unir(self) -> None:
        if self._ocupado or len(self._entradas) < MINIMO_PDF:
            return
        rutas = [e.ruta for e in self._entradas]
        destino = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(),
            title="Guardar PDF unido",
            defaultextension=".pdf",
            initialdir=os.path.dirname(rutas[0]),
            initialfile="unido.pdf",
            filetypes=[("Archivos PDF", "*.pdf")],
        )
        if not destino:
            return

        self._ocupado = True
        self._mostrar_avance("Preparando…", 0.0)
        self._actualizar()

        def trabajo():
            try:
                paginas = nucleo_unir.unir(
                    rutas, destino,
                    lambda texto, fraccion: self._cola.put(("avance", texto, fraccion)),
                )
                self._cola.put(("unido", destino, len(rutas), paginas))
            except ErrorPDF as error:
                self._cola.put(("fallo", str(error)))
            except Exception:
                self._cola.put(("fallo", "Ocurrió un error inesperado al unir los PDF."))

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
        if tipo == "info":
            self._entradas.append(aviso[1])
            self._tablero.establecer(self._entradas)
        elif tipo == "error_lectura":
            self._errores_lectura.append(aviso[1])
        elif tipo == "avance":
            self._mostrar_avance(aviso[1], aviso[2])
        elif tipo == "lectura_lista":
            self._terminar()
            if self._errores_lectura:
                detalle = "\n".join(f"• {texto}" for texto in self._errores_lectura)
                messagebox.showwarning(
                    TITULO, f"Algunos archivos no se pudieron agregar:\n\n{detalle}",
                    parent=self.winfo_toplevel(),
                )
        elif tipo == "fallo":
            self._terminar()
            messagebox.showerror(TITULO, aviso[1], parent=self.winfo_toplevel())
        elif tipo == "unido":
            self._terminar()
            _, destino, archivos, paginas = aviso
            abrir = messagebox.askyesno(
                TITULO,
                f"Se unieron {archivos} archivos ({paginas} páginas) en «{os.path.basename(destino)}».\n\n"
                "¿Quieres abrirlo ahora?",
                parent=self.winfo_toplevel(),
            )
            if abrir:
                # Se abre un instante después: abrirlo destruye esta pantalla y no debe pasar a mitad de este método.
                self.winfo_toplevel().after(10, lambda: self._al_abrir_resultado(destino))

    def _terminar(self) -> None:
        self._ocupado = False
        self._barra_avance.set(0)
        self._actualizar()

    def destroy(self) -> None:
        if self._revision is not None:
            try:
                self.after_cancel(self._revision)
            except Exception:
                pass
            self._revision = None
        super().destroy()
