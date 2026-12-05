"""Ventana «Imprimir».

Se elige la impresora, qué páginas, cuántas copias y cómo se ajusta a la hoja.
Se imprime una copia del PDF tal como se ve ahora (incluye lo que aún no se ha
guardado); el archivo no se modifica.

Imprimir se hace en un hilo aparte para que la ventana no se congele; el hilo
avisa su avance por una cola y la ventana la revisa cada pocos milisegundos
(Tkinter solo se puede tocar desde el hilo principal).
"""
import queue
import threading
from tkinter import messagebox

import customtkinter as ctk

from core import imprimir as nucleo
from core.errores import ErrorPDF
from ui import tema

TITULO = "TMPDF"
REVISION_MS = 60  # cada cuánto se revisa lo que avisa el hilo
ANCHO, ALTO = 440, 640


def _plural(cantidad: int, singular: str, plural: str) -> str:
    return f"{cantidad} {singular if cantidad == 1 else plural}"


class DialogoImprimir(ctk.CTkToplevel):
    """Ventana modal para imprimir el PDF abierto."""

    def __init__(self, master, documento, pagina_actual: int, al_cerrar) -> None:
        """
        documento:     el DocumentoPDF abierto (de él se toma una copia al imprimir).
        pagina_actual: índice (desde 0) de la página que se está viendo.
        al_cerrar:     () la ventana principal se entera de que ya no existe este diálogo.
        """
        super().__init__(master, fg_color=tema.FONDO)
        self._documento = documento
        self._total = documento.total_paginas
        self._actual = min(max(pagina_actual, 0), self._total - 1)
        self._al_cerrar = al_cerrar

        self._impresoras, predeterminada = nucleo.listar_impresoras()
        self._ocupado = False
        self._cancelar = threading.Event()
        self._cola = queue.Queue()   # avisos del hilo: (tipo, ...)
        self._revision = None        # id del after que revisa la cola
        self._cerrado = False

        self.title("Imprimir")
        self.resizable(False, False)
        x = master.winfo_rootx() + max(0, (master.winfo_width() - ANCHO) // 2)
        y = master.winfo_rooty() + max(0, (master.winfo_height() - ALTO) // 2)
        self.geometry(f"{ANCHO}x{ALTO}+{x}+{y}")
        self.transient(master)
        self.protocol("WM_DELETE_WINDOW", self._cerrar)
        self.bind("<Escape>", lambda _evento: self._cerrar())

        self._crear_contenido(predeterminada)
        self._recalcular()
        self.after(150, self._hacer_modal)  # en Windows hay que esperar un instante antes de tomar el foco

    # ------------------------------------------------------------ diseño

    def _etiqueta(self, texto: str, arriba: int = 14) -> None:
        ctk.CTkLabel(
            self._cuerpo, text=texto, font=ctk.CTkFont(size=13, weight="bold"),
            text_color=tema.TEXTO, anchor="w",
        ).pack(fill="x", pady=(arriba, 4))

    def _radio(self, texto: str, valor: str, variable, comando, padre=None):
        radio = ctk.CTkRadioButton(
            padre or self._cuerpo, text=texto, variable=variable, value=valor, command=comando,
            font=ctk.CTkFont(size=13), text_color=tema.TEXTO,
            fg_color=tema.ACENTO, hover_color=tema.ACENTO_FUERTE,
            radiobutton_width=18, radiobutton_height=18, border_width_checked=5,
        )
        radio.pack(anchor="w", pady=3)
        return radio

    def _crear_contenido(self, predeterminada: str) -> None:
        cabecera = ctk.CTkLabel(
            self, text="Imprimir", font=ctk.CTkFont(size=20, weight="bold"), text_color=tema.TEXTO,
        )
        cabecera.pack(anchor="w", padx=24, pady=(18, 0))
        ctk.CTkLabel(
            self, text=self._documento.nombre if len(self._documento.nombre) <= 48
            else self._documento.nombre[:45] + "…",
            font=ctk.CTkFont(size=12), text_color=tema.TEXTO_SUAVE, anchor="w",
        ).pack(fill="x", padx=24)

        self._cuerpo = ctk.CTkFrame(self, fg_color="transparent")
        self._cuerpo.pack(fill="both", expand=True, padx=24, pady=(0, 0))

        # Impresora
        self._etiqueta("Impresora", arriba=10)
        self._var_impresora = ctk.StringVar(value=predeterminada or (self._impresoras[0] if self._impresoras else ""))
        if self._impresoras:
            self._menu_impresora = ctk.CTkOptionMenu(
                self._cuerpo, values=self._impresoras, variable=self._var_impresora,
                height=36, dynamic_resizing=False, anchor="w", font=ctk.CTkFont(size=13),
                fg_color=tema.BLANCO, button_color=tema.BOTON_BORDE, button_hover_color=tema.BORDE_PUNTEADO,
                text_color=tema.TEXTO, dropdown_font=ctk.CTkFont(size=13),
            )
            self._menu_impresora.pack(fill="x")
        else:
            self._menu_impresora = None
            ctk.CTkLabel(
                self._cuerpo, text="No se encontró ninguna impresora instalada.",
                font=ctk.CTkFont(size=13), text_color=tema.PELIGRO, anchor="w",
            ).pack(fill="x")

        # Páginas
        self._etiqueta("Páginas")
        self._var_paginas = ctk.StringVar(value="todas")
        self._radio(f"Todas ({_plural(self._total, 'página', 'páginas')})", "todas", self._var_paginas, self._recalcular)
        self._radio(f"Página actual ({self._actual + 1})", "actual", self._var_paginas, self._recalcular)
        fila = ctk.CTkFrame(self._cuerpo, fg_color="transparent")
        fila.pack(fill="x", pady=3)
        ctk.CTkRadioButton(
            fila, text="Rango:", variable=self._var_paginas, value="rango", command=self._recalcular,
            font=ctk.CTkFont(size=13), text_color=tema.TEXTO, fg_color=tema.ACENTO,
            hover_color=tema.ACENTO_FUERTE, radiobutton_width=18, radiobutton_height=18,
            border_width_checked=5, width=80,
        ).pack(side="left")
        self._entrada_rango = ctk.CTkEntry(
            fila, height=34, corner_radius=8, border_color=tema.BOTON_BORDE, fg_color=tema.BLANCO,
            text_color=tema.TEXTO, placeholder_text="Ejemplo: 1-3, 5, 8-10", font=ctk.CTkFont(size=13),
        )
        self._entrada_rango.pack(side="left", fill="x", expand=True)
        self._entrada_rango.bind("<FocusIn>", lambda _evento: self._elegir_rango())
        self._entrada_rango.bind("<KeyRelease>", lambda _evento: self._recalcular())

        # Copias
        self._etiqueta("Copias")
        fila = ctk.CTkFrame(self._cuerpo, fg_color="transparent")
        fila.pack(fill="x")
        estilo = dict(
            width=36, height=34, corner_radius=8, border_width=1, border_color=tema.BOTON_BORDE,
            fg_color=tema.BOTON, hover_color=tema.BOTON_HOVER, text_color=tema.TEXTO,
            font=ctk.CTkFont(size=18),
        )
        ctk.CTkButton(fila, text="−", command=lambda: self._cambiar_copias(-1), **estilo).pack(side="left")
        self._entrada_copias = ctk.CTkEntry(
            fila, width=64, height=34, corner_radius=8, border_color=tema.BOTON_BORDE,
            fg_color=tema.BLANCO, text_color=tema.TEXTO, justify="center", font=ctk.CTkFont(size=14),
        )
        self._entrada_copias.insert(0, "1")
        self._entrada_copias.pack(side="left", padx=6)
        self._entrada_copias.bind("<KeyRelease>", lambda _evento: self._recalcular())
        ctk.CTkButton(fila, text="+", command=lambda: self._cambiar_copias(1), **estilo).pack(side="left")

        # Tamaño
        self._etiqueta("Tamaño en la hoja")
        self._var_tamano = ctk.StringVar(value="ajustar")
        self._radio("Ajustar a la hoja", "ajustar", self._var_tamano, self._recalcular)
        self._radio("Tamaño real (100 %)", "real", self._var_tamano, self._recalcular)

        # Color
        self._var_grises = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            self._cuerpo, text="Blanco y negro (escala de grises)", variable=self._var_grises,
            font=ctk.CTkFont(size=13), text_color=tema.TEXTO, checkbox_width=20, checkbox_height=20,
            corner_radius=5, border_width=2, fg_color=tema.ACENTO, hover_color=tema.ACENTO_FUERTE,
        ).pack(anchor="w", pady=(14, 0))

        # Abajo: resumen/error, avance y botones
        abajo = ctk.CTkFrame(self, fg_color="transparent")
        abajo.pack(side="bottom", fill="x", padx=24, pady=(0, 18))

        self._lbl_avance = ctk.CTkLabel(
            abajo, text="", font=ctk.CTkFont(size=12), text_color=tema.TEXTO_SUAVE,
            justify="left", anchor="w", wraplength=ANCHO - 48,
        )
        self._barra_avance = ctk.CTkProgressBar(
            abajo, height=8, progress_color=tema.ACENTO, fg_color=tema.LINEA,
        )
        self._barra_avance.set(0)
        self._lbl_resumen = ctk.CTkLabel(
            abajo, text="", font=ctk.CTkFont(size=13, weight="bold"), text_color=tema.TEXTO,
            justify="left", anchor="w", wraplength=ANCHO - 48,
        )
        self._lbl_resumen.pack(fill="x", pady=(0, 10))

        botones = ctk.CTkFrame(abajo, fg_color="transparent")
        botones.pack(fill="x")
        self._fila_botones = botones
        botones.grid_columnconfigure((0, 1), weight=1, uniform="botones")
        self._btn_cancelar = ctk.CTkButton(
            botones, text="Cancelar", height=44, corner_radius=10, border_width=1,
            border_color=tema.BOTON_BORDE, fg_color=tema.BOTON, hover_color=tema.BOTON_HOVER,
            text_color=tema.TEXTO, font=ctk.CTkFont(size=15), command=self._cerrar,
        )
        self._btn_cancelar.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self._btn_imprimir = ctk.CTkButton(
            botones, text="Imprimir", height=44, corner_radius=10, fg_color=tema.ACENTO,
            hover_color=tema.ACENTO_FUERTE, text_color=tema.BLANCO, text_color_disabled=tema.BLANCO,
            font=ctk.CTkFont(size=15, weight="bold"), command=self._imprimir,
        )
        self._btn_imprimir.grid(row=0, column=1, sticky="ew", padx=(6, 0))

    def _hacer_modal(self) -> None:
        try:
            self.grab_set()
            self.focus_force()
        except Exception:
            pass  # si no se puede, la ventana funciona igual (solo que no bloquea la principal)

    # ------------------------------------------------------------ estado

    @property
    def ocupada(self) -> bool:
        """True mientras se está enviando a la impresora."""
        return self._ocupado

    def _elegir_rango(self) -> None:
        if not self._ocupado:
            self._var_paginas.set("rango")
            self._recalcular()

    def _cambiar_copias(self, paso: int) -> None:
        if self._ocupado:
            return
        texto = self._entrada_copias.get().strip()
        actual = int(texto) if texto.isdigit() else 1
        nuevo = max(1, min(nucleo.MAX_COPIAS, actual + paso))
        self._entrada_copias.delete(0, "end")
        self._entrada_copias.insert(0, str(nuevo))
        self._recalcular()

    def _leer_opciones(self):
        """Devuelve (indices, copias, error). Si hay error, el texto explica qué corregir."""
        try:
            indices = nucleo.indices_paginas(
                self._var_paginas.get(), self._entrada_rango.get().strip(), self._total, self._actual
            )
        except ValueError as error:
            texto = self._entrada_rango.get().strip()
            if not texto and self._var_paginas.get() == "rango":
                return [], 1, "Escribe las páginas. Ejemplo: 1-3, 5, 8-10."
            return [], 1, str(error)

        texto = self._entrada_copias.get().strip()
        if not texto.isdigit() or not 1 <= int(texto) <= nucleo.MAX_COPIAS:
            return indices, 1, f"Las copias deben estar entre 1 y {nucleo.MAX_COPIAS}."
        return indices, int(texto), ""

    def _recalcular(self) -> None:
        """Revisa lo elegido, muestra el resumen o el error y activa o no el botón Imprimir."""
        if self._ocupado:
            return
        indices, copias, error = self._leer_opciones()
        if error:
            self._lbl_resumen.configure(text=error, text_color=tema.PELIGRO, font=ctk.CTkFont(size=12))
        elif not self._impresoras:
            self._lbl_resumen.configure(
                text="Instala una impresora de Windows para poder imprimir.",
                text_color=tema.TEXTO_SUAVE, font=ctk.CTkFont(size=12),
            )
        else:
            hojas = len(indices) * copias
            self._lbl_resumen.configure(
                text=f"Se enviarán {_plural(hojas, 'página', 'páginas')} a la impresora",
                text_color=tema.TEXTO, font=ctk.CTkFont(size=13, weight="bold"),
            )
        puede = not error and bool(self._impresoras)
        self._btn_imprimir.configure(
            state="normal" if puede else "disabled",
            fg_color=tema.ACENTO if puede else tema.ACENTO_DESACTIVADO,
        )

    def _bloquear(self, bloqueado: bool) -> None:
        """Mientras se imprime, las opciones no se pueden cambiar."""
        estado = "disabled" if bloqueado else "normal"
        if self._menu_impresora is not None:
            self._menu_impresora.configure(state=estado)
        self._entrada_rango.configure(state=estado)
        self._entrada_copias.configure(state=estado)

    def _mostrar_avance(self, texto: str, fraccion: float) -> None:
        self._lbl_avance.configure(text=texto)
        self._barra_avance.set(max(0.0, min(1.0, fraccion)))

    # ----------------------------------------------------- imprimir (hilo)

    def _imprimir(self) -> None:
        if self._ocupado:
            return
        indices, copias, error = self._leer_opciones()
        impresora = self._var_impresora.get()
        if error or not impresora:
            return

        try:
            datos = self._documento.exportar_bytes()  # copia del PDF con los cambios actuales
        except ErrorPDF as fallo:
            messagebox.showerror(TITULO, str(fallo), parent=self)
            return

        modo = self._var_tamano.get()
        grises = bool(self._var_grises.get())
        nombre = self._documento.nombre
        self._cancelar.clear()

        self._ocupado = True
        self._bloquear(True)
        self._lbl_resumen.pack_forget()
        self._mostrar_avance("Preparando…", 0.0)
        self._lbl_avance.pack(fill="x", pady=(0, 6), before=self._fila_botones)
        self._barra_avance.pack(fill="x", pady=(0, 12), before=self._fila_botones)
        self._btn_imprimir.configure(state="disabled", fg_color=tema.ACENTO_DESACTIVADO)

        def trabajo():
            try:
                terminado = nucleo.imprimir(
                    datos, impresora, indices, copias, modo, grises, nombre,
                    lambda texto, fraccion: self._cola.put(("avance", texto, fraccion)),
                    self._cancelar.is_set,
                )
                self._cola.put(("fin", terminado, impresora, len(indices) * copias))
            except ErrorPDF as fallo:
                self._cola.put(("fallo", str(fallo)))
            except Exception:
                self._cola.put(("fallo", "Ocurrió un error inesperado al imprimir."))

        threading.Thread(target=trabajo, daemon=True).start()
        self._programar_revision()

    # ------------------------------------------------ avisos del hilo

    def _programar_revision(self) -> None:
        if self._revision is None and not self._cerrado:
            self._revision = self.after(REVISION_MS, self._revisar_cola)

    def _revisar_cola(self) -> None:
        self._revision = None
        if self._cerrado or not self.winfo_exists():
            return
        try:
            while True:
                self._atender(self._cola.get_nowait())
        except queue.Empty:
            pass
        if self._ocupado and not self._cerrado:
            self._programar_revision()

    def _atender(self, aviso) -> None:
        tipo = aviso[0]
        if tipo == "avance":
            self._mostrar_avance(aviso[1], aviso[2])
        elif tipo == "fallo":
            self._terminar()
            messagebox.showerror(TITULO, aviso[1], parent=self)
        elif tipo == "fin":
            _, terminado, impresora, hojas = aviso
            self._terminar()
            if terminado:
                messagebox.showinfo(
                    TITULO,
                    f"Se envió a «{impresora}»: {_plural(hojas, 'página', 'páginas')}.",
                    parent=self,
                )
                self._cerrar()
            else:
                self._lbl_resumen.configure(
                    text="Impresión cancelada.", text_color=tema.TEXTO_SUAVE, font=ctk.CTkFont(size=12)
                )

    def _terminar(self) -> None:
        self._ocupado = False
        self._barra_avance.set(0)
        self._lbl_avance.pack_forget()
        self._barra_avance.pack_forget()
        self._lbl_resumen.pack(fill="x", pady=(0, 10), before=self._fila_botones)
        self._bloquear(False)
        self._btn_cancelar.configure(text="Cancelar", state="normal")
        self._recalcular()

    # ------------------------------------------------------------ cerrar

    def _cerrar(self) -> None:
        """Cancelar o cerrar. Si se está imprimiendo, primero se cancela el envío."""
        if self._ocupado:
            self._cancelar.set()
            self._btn_cancelar.configure(text="Cancelando…", state="disabled")
            return
        self.destroy()

    def destroy(self) -> None:
        if self._cerrado:
            return
        self._cerrado = True
        self._cancelar.set()
        if self._revision is not None:
            try:
                self.after_cancel(self._revision)
            except Exception:
                pass
            self._revision = None
        try:
            self.grab_release()
        except Exception:
            pass
        alerta, self._al_cerrar = self._al_cerrar, None
        super().destroy()
        if alerta is not None:
            alerta()
