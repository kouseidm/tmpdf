"""Barra superior de pestañas para navegar entre Inicio y los PDF abiertos."""
import tkinter as tk

import customtkinter as ctk

from ui import graficos, tema
from ui.fuentes import FAMILIA
from ui.vista_documento import _Tooltip

ALTO_BARRA = 36
ALTO_PESTANA = 34
ANCHO_MAX_NOMBRE = 24
FUENTE_PESTANAS = FAMILIA


def _recortar_nombre(nombre: str, maximo: int = ANCHO_MAX_NOMBRE) -> str:
    if len(nombre) <= maximo:
        return nombre
    return nombre[: max(3, maximo - 1)] + "…"


class _ItemPestana(ctk.CTkFrame):
    """Pestaña individual de un PDF abierto."""

    def __init__(
        self,
        master,
        tab_id: int,
        nombre: str,
        ruta: str,
        modificado: bool,
        activa: bool,
        icono_pdf,
        icono_pdf_activo,
        icono_cerrar,
        al_seleccionar,
        al_cerrar,
        al_iniciar_arrastre,
    ) -> None:
        super().__init__(
            master,
            height=ALTO_PESTANA,
            corner_radius=0,
            border_width=0,
            fg_color=tema.PESTANA_ACTIVA if activa else tema.PESTANA_INACTIVA,
        )
        self.tab_id = tab_id
        self._activa = activa
        self._al_seleccionar = al_seleccionar
        self._al_cerrar = al_cerrar
        self._al_iniciar_arrastre = al_iniciar_arrastre
        self._ruta = ruta
        self._nombre = nombre
        self._modificado = modificado
        self._icono_pdf = icono_pdf
        self._icono_pdf_activo = icono_pdf_activo

        self.pack_propagate(False)

        self._indicador = ctk.CTkFrame(
            self,
            height=2,
            corner_radius=0,
            fg_color=tema.PESTANA_INDICADOR if activa else tema.PESTANA_INACTIVA,
        )
        self._indicador.place(relx=0, rely=0, relwidth=1)

        self._separador = ctk.CTkFrame(
            self,
            width=1,
            height=22,
            corner_radius=0,
            fg_color=tema.PESTANA_BORDE,
        )
        self._separador.place(relx=1, rely=0.5, x=-1, anchor="e")

        self._icono_lbl = ctk.CTkLabel(
            self,
            text="",
            image=icono_pdf_activo if activa else icono_pdf,
            width=18,
            cursor="hand2",
        )
        self._icono_lbl.pack(side="left", padx=(8, 4), pady=2)

        self._titulo_lbl = ctk.CTkLabel(
            self,
            text=self._texto_visible(),
            anchor="w",
            text_color=tema.TEXTO if activa else tema.TEXTO_SUAVE,
            font=ctk.CTkFont(
                family=FUENTE_PESTANAS, size=12, weight="bold" if activa else "normal"
            ),
            cursor="hand2",
        )
        self._titulo_lbl.pack(side="left", padx=(0, 6), pady=2)

        self._btn_cerrar = ctk.CTkButton(
            self,
            text="",
            image=icono_cerrar,
            width=22,
            height=20,
            corner_radius=6,
            border_width=0,
            fg_color="transparent",
            hover_color=tema.PESTANA_CERRAR_HOVER,
            command=lambda: self._al_cerrar(self.tab_id),
        )
        self._btn_cerrar.pack(side="right", padx=(0, 5), pady=2)

        # Ajusta el ancho al contenido para que muchas pestañas se alineen limpiamente.
        self._ajustar_ancho()

        self._tooltip = _Tooltip(self._titulo_lbl, self._texto_tooltip())
        _Tooltip(self._btn_cerrar, "Cerrar pestaña (Ctrl+W)")

        for widget in (self, self._icono_lbl, self._titulo_lbl):
            widget.bind("<Button-1>", self._al_clic, add="+")
            widget.bind("<Button-2>", self._al_clic_medio, add="+")
            widget.bind("<Enter>", self._al_entrar, add="+")
            widget.bind("<Leave>", self._al_salir, add="+")

    def _texto_visible(self) -> str:
        marca = "• " if self._modificado else ""
        return f"{marca}{_recortar_nombre(self._nombre)}"

    def _texto_tooltip(self) -> str:
        sufijo = " (sin guardar)" if self._modificado else ""
        return f"{self._ruta}{sufijo}"

    def _ajustar_ancho(self) -> None:
        self.update_idletasks()
        ancho_texto = self._titulo_lbl.winfo_reqwidth()
        ancho = max(126, min(236, 16 + 12 + ancho_texto + 22 + 18))
        self.configure(width=ancho)

    def actualizar(self, nombre: str, ruta: str, modificado: bool, activa: bool) -> None:
        cambio_texto = (nombre != self._nombre) or (modificado != self._modificado)
        self._nombre = nombre
        self._ruta = ruta
        self._modificado = modificado
        self._activa = activa

        self._titulo_lbl.configure(
            text=self._texto_visible(),
            text_color=tema.TEXTO if activa else tema.TEXTO_SUAVE,
            font=ctk.CTkFont(
                family=FUENTE_PESTANAS, size=12, weight="bold" if activa else "normal"
            ),
        )
        self._icono_lbl.configure(
            image=self._icono_pdf_activo if activa else self._icono_pdf
        )
        self.configure(
            fg_color=tema.PESTANA_ACTIVA if activa else tema.PESTANA_INACTIVA,
        )
        self._indicador.configure(
            fg_color=tema.PESTANA_INDICADOR if activa else tema.PESTANA_INACTIVA
        )
        self._tooltip.texto = self._texto_tooltip()
        if cambio_texto:
            self._ajustar_ancho()

    def _al_clic(self, _evento=None) -> None:
        self._al_seleccionar(self.tab_id)
        if _evento is not None:
            self._al_iniciar_arrastre(self.tab_id, _evento)

    def _al_clic_medio(self, _evento=None) -> None:
        self._al_cerrar(self.tab_id)

    def _al_entrar(self, _evento=None) -> None:
        if not self._activa:
            self.configure(fg_color=tema.PESTANA_HOVER)

    def _al_salir(self, evento=None) -> None:
        if self._activa:
            return
        try:
            bajo = self.winfo_containing(evento.x_root, evento.y_root) if evento else None
        except Exception:
            bajo = None
        if bajo is not None and (bajo is self or str(bajo).startswith(str(self) + ".")):
            return
        self.configure(fg_color=tema.PESTANA_INACTIVA)


class BarraPestanas(ctk.CTkFrame):
    """Barra superior estilo navegador/Acrobat con Inicio, pestañas PDF y botón +."""

    def __init__(
        self,
        master,
        al_ir_inicio,
        al_seleccionar,
        al_cerrar,
        al_abrir_nuevo,
        al_reordenar,
        al_separar,
    ) -> None:
        super().__init__(master, height=ALTO_BARRA, corner_radius=0, fg_color=tema.PESTANA_BARRA)
        self._al_ir_inicio = al_ir_inicio
        self._al_seleccionar = al_seleccionar
        self._al_cerrar = al_cerrar
        self._al_abrir_nuevo = al_abrir_nuevo
        self._al_reordenar = al_reordenar
        self._al_separar = al_separar

        self._items: dict[int, _ItemPestana] = {}
        self._orden: list[int] = []
        self._inicio_activo = True
        self._activa_id: int | None = None
        self._trabajo_diseno = None
        self._pendiente_asegurar = False
        self._arrastre_id: int | None = None
        self._arrastre_x = 0
        self._arrastre_y = 0
        self._arrastre_activo = False
        self._bind_arrastre_movimiento = None
        self._bind_arrastre_soltar = None

        self.grid_propagate(False)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        fila = ctk.CTkFrame(self, fg_color="transparent", height=ALTO_BARRA - 1)
        fila.grid(row=0, column=0, sticky="nsew", padx=(10, 10), pady=0)
        fila.pack_propagate(False)

        linea = ctk.CTkFrame(self, height=1, corner_radius=0, fg_color=tema.PESTANA_BORDE)
        linea.grid(row=1, column=0, sticky="ew")

        self._icono_casa = graficos.crear_icono("casa", 16, tema.TEXTO_SUAVE)
        self._icono_casa_activo = graficos.crear_icono("casa", 16, tema.TEXTO)
        self._icono_pdf = graficos.crear_icono_pdf(
            18, tema.TEXTO_SUAVE, tema.PESTANA_INACTIVA
        )
        self._icono_pdf_activo = graficos.crear_icono_pdf(
            18, tema.TEXTO, tema.PESTANA_ACTIVA
        )
        self._icono_cerrar = graficos.crear_icono("cerrar", 11, tema.TEXTO_SUAVE)
        self._icono_mas = graficos.crear_icono("mas", 15, tema.TEXTO)
        self._icono_izq = graficos.crear_icono("chevron_izquierda", 13, tema.TEXTO_SUAVE)
        self._icono_der = graficos.crear_icono("chevron_derecha", 13, tema.TEXTO_SUAVE)

        self._btn_inicio = ctk.CTkButton(
            fila,
            text="Inicio",
            image=self._icono_casa_activo,
            compound="left",
            width=96,
            height=ALTO_PESTANA,
            corner_radius=0,
            border_width=0,
            fg_color="transparent",
            hover_color=tema.PESTANA_HOVER,
            text_color=tema.TEXTO_SUAVE,
            font=ctk.CTkFont(family=FUENTE_PESTANAS, size=12),
            command=self._al_ir_inicio,
        )
        self._indicador_inicio = ctk.CTkFrame(
            self._btn_inicio,
            height=2,
            corner_radius=0,
            fg_color=tema.PESTANA_INACTIVA,
        )
        self._indicador_inicio.place(relx=0, rely=0, relwidth=1)
        self._btn_inicio.pack(side="left", padx=(0, 6), pady=0)
        _Tooltip(self._btn_inicio, "Pantalla de inicio (archivos recientes)")

        sep = ctk.CTkFrame(fila, width=1, height=20, corner_radius=0, fg_color=tema.PESTANA_BORDE)
        sep.pack(side="left", padx=(0, 6), pady=7)

        self._zona_tabs = ctk.CTkFrame(fila, fg_color="transparent")
        self._zona_tabs.pack(side="left", fill="both", expand=True)
        self._zona_tabs.bind("<Configure>", lambda _e: self._programar_ajuste())

        self._canvas = tk.Canvas(
            self._zona_tabs,
            bg=tema.PESTANA_BARRA,
            highlightthickness=0,
            bd=0,
            height=ALTO_BARRA - 1,
            width=0,
        )
        self._canvas.pack(side="left", fill="y")

        self._tira = ctk.CTkFrame(
            self._canvas,
            fg_color=tema.PESTANA_BARRA,
            height=ALTO_BARRA - 1,
            corner_radius=0,
        )
        self._ventana_tira = self._canvas.create_window(
            (0, 0), window=self._tira, anchor="nw", height=ALTO_BARRA - 1
        )
        self._tira.bind("<Configure>", lambda _e: self._programar_ajuste())

        self._btn_mas = ctk.CTkButton(
            self._zona_tabs,
            text="",
            image=self._icono_mas,
            width=30,
            height=26,
            corner_radius=0,
            border_width=0,
            fg_color="transparent",
            hover_color=tema.PESTANA_HOVER,
            command=self._al_abrir_nuevo,
        )
        self._btn_mas.pack(side="left", padx=(4, 0), pady=4)
        _Tooltip(self._btn_mas, "Abrir otro PDF (Ctrl+O)")

        self._btn_der = ctk.CTkButton(
            self._zona_tabs,
            text="",
            image=self._icono_der,
            width=24,
            height=24,
            corner_radius=6,
            border_width=0,
            fg_color="transparent",
            hover_color=tema.PESTANA_HOVER,
            command=lambda: self._desplazar(160),
        )
        self._btn_izq = ctk.CTkButton(
            self._zona_tabs,
            text="",
            image=self._icono_izq,
            width=24,
            height=24,
            corner_radius=6,
            border_width=0,
            fg_color="transparent",
            hover_color=tema.PESTANA_HOVER,
            command=lambda: self._desplazar(-160),
        )
        self._flechas_visibles = False

        # Soporte de desplazamiento horizontal con rueda o touchpad sobre la barra.
        self._canvas._rueda = self._rueda
        self._canvas._touchpad = self._touchpad
        self._tira._rueda = self._rueda
        self._tira._touchpad = self._touchpad

    # ------------------------------------------------------------ API pública

    def sincronizar(
        self,
        pestanas: list[tuple[int, str, str, bool]],
        activa_id: int | None,
        inicio_activo: bool,
    ) -> None:
        """Sincroniza las pestañas mostradas con la lista [(id, nombre, ruta, modificado)]."""
        self._inicio_activo = inicio_activo
        self._activa_id = activa_id
        self._actualizar_boton_inicio()

        ids_nuevos = [p[0] for p in pestanas]
        set_nuevos = set(ids_nuevos)

        # Eliminar las pestañas cerradas
        for tab_id in list(self._items):
            if tab_id not in set_nuevos:
                item = self._items.pop(tab_id)
                item.destroy()

        # Crear o actualizar las pestañas existentes en orden
        reordenar = ids_nuevos != self._orden
        for tab_id, nombre, ruta, modificado in pestanas:
            es_activa = (not inicio_activo) and (tab_id == activa_id)
            if tab_id in self._items:
                self._items[tab_id].actualizar(nombre, ruta, modificado, es_activa)
            else:
                item = _ItemPestana(
                    self._tira,
                    tab_id=tab_id,
                    nombre=nombre,
                    ruta=ruta,
                    modificado=modificado,
                    activa=es_activa,
                    icono_pdf=self._icono_pdf,
                    icono_pdf_activo=self._icono_pdf_activo,
                    icono_cerrar=self._icono_cerrar,
                    al_seleccionar=self._al_seleccionar,
                    al_cerrar=self._al_cerrar,
                    al_iniciar_arrastre=self._iniciar_arrastre,
                )
                item._rueda = self._rueda
                item._touchpad = self._touchpad
                self._items[tab_id] = item
                reordenar = True

        if reordenar:
            for item in self._items.values():
                item.pack_forget()
            for tab_id in ids_nuevos:
                self._items[tab_id].pack(side="left", padx=0, pady=0)
            self._orden = ids_nuevos

        self._programar_ajuste(asegurar_activa=True)

    def actualizar_pestana(
        self, tab_id: int, nombre: str, ruta: str, modificado: bool
    ) -> None:
        """Actualiza título, ruta e indicador de modificación de una pestaña concreta."""
        item = self._items.get(tab_id)
        if item is None:
            return
        es_activa = (not self._inicio_activo) and (tab_id == self._activa_id)
        item.actualizar(nombre, ruta, modificado, es_activa)
        self._programar_ajuste()

    def _iniciar_arrastre(self, tab_id: int, evento) -> None:
        """Inicia un arrastre de pestaña; el movimiento se sigue desde la ventana raíz."""
        raiz = self.winfo_toplevel()
        self._finalizar_arrastre_bindings()
        self._arrastre_id = tab_id
        self._arrastre_x = evento.x_root
        self._arrastre_y = evento.y_root
        self._arrastre_activo = False
        self._bind_arrastre_movimiento = raiz.bind(
            "<B1-Motion>", self._al_mover_arrastre, add="+"
        )
        self._bind_arrastre_soltar = raiz.bind(
            "<ButtonRelease-1>", self._al_soltar_arrastre, add="+"
        )

    def _al_mover_arrastre(self, evento) -> None:
        tab_id = self._arrastre_id
        if tab_id is None:
            return
        if not self._arrastre_activo:
            dx = evento.x_root - self._arrastre_x
            dy = evento.y_root - self._arrastre_y
            if dx * dx + dy * dy < 64:
                return
            self._arrastre_activo = True

        # Reordena mientras el puntero se mueve sobre la tira de pestañas.
        if not self._esta_sobre_tira(evento.x_root, evento.y_root):
            return
        otros = [tid for tid in self._orden if tid != tab_id]
        indice = sum(
            1
            for tid in otros
            if evento.x_root
            > self._items[tid].winfo_rootx() + self._items[tid].winfo_width() / 2
        )
        actual = self._orden.index(tab_id) if tab_id in self._orden else -1
        if indice != actual:
            self._al_reordenar(tab_id, indice)

    def _esta_sobre_tira(self, x_root: int, y_root: int) -> bool:
        izquierda = self._canvas.winfo_rootx()
        arriba = self._canvas.winfo_rooty()
        return (
            izquierda <= x_root <= izquierda + self._canvas.winfo_width()
            and arriba <= y_root <= arriba + self._canvas.winfo_height()
        )

    def _al_soltar_arrastre(self, evento) -> None:
        tab_id = self._arrastre_id
        activo = self._arrastre_activo
        if tab_id is not None and activo and not self._dentro_ventana(evento.x_root, evento.y_root):
            self._al_separar(tab_id)
        self._arrastre_id = None
        self._arrastre_activo = False
        self._finalizar_arrastre_bindings()

    def _dentro_ventana(self, x_root: int, y_root: int) -> bool:
        raiz = self.winfo_toplevel()
        x = raiz.winfo_rootx()
        y = raiz.winfo_rooty()
        return x <= x_root < x + raiz.winfo_width() and y <= y_root < y + raiz.winfo_height()

    def _finalizar_arrastre_bindings(self) -> None:
        raiz = self.winfo_toplevel()
        if self._bind_arrastre_movimiento:
            try:
                raiz.unbind("<B1-Motion>", self._bind_arrastre_movimiento)
            except tk.TclError:
                pass
            self._bind_arrastre_movimiento = None
        if self._bind_arrastre_soltar:
            try:
                raiz.unbind("<ButtonRelease-1>", self._bind_arrastre_soltar)
            except tk.TclError:
                pass
            self._bind_arrastre_soltar = None

    # ------------------------------------------------------------ diseño / scroll

    def _actualizar_boton_inicio(self) -> None:
        activa = self._inicio_activo
        self._btn_inicio.configure(
            fg_color=tema.PESTANA_ACTIVA if activa else "transparent",
            image=self._icono_casa_activo if activa else self._icono_casa,
            text_color=tema.TEXTO if activa else tema.TEXTO_SUAVE,
            font=ctk.CTkFont(
                family=FUENTE_PESTANAS, size=12, weight="bold" if activa else "normal"
            ),
        )
        self._indicador_inicio.configure(
            fg_color=tema.PESTANA_INDICADOR if activa else tema.PESTANA_INACTIVA
        )

    def _programar_ajuste(self, asegurar_activa: bool = False) -> None:
        if asegurar_activa:
            self._pendiente_asegurar = True
        if self._trabajo_diseno is not None:
            return
        self._trabajo_diseno = self.after_idle(self._ajustar_diseno)

    def _ajustar_diseno(self) -> None:
        self._trabajo_diseno = None
        if not self.winfo_exists():
            return
        self.update_idletasks()

        ancho_zona = self._zona_tabs.winfo_width()
        if ancho_zona <= 1:
            return

        req_tira = self._tira.winfo_reqwidth() if self._orden else 0
        ancho_mas = 38
        ancho_flechas = 56
        disponible_sin_flechas = max(0, ancho_zona - ancho_mas)
        desborda = req_tira > disponible_sin_flechas and len(self._orden) > 0

        if desborda != self._flechas_visibles:
            self._flechas_visibles = desborda
            self._btn_mas.pack_forget()
            self._btn_izq.pack_forget()
            self._btn_der.pack_forget()
            if desborda:
                self._btn_mas.pack(side="right", padx=(4, 0), pady=4)
                self._btn_der.pack(side="right", padx=(2, 0), pady=6)
                self._btn_izq.pack(side="right", padx=(4, 0), pady=6)
            else:
                self._btn_mas.pack(side="left", padx=(4, 0), pady=4)

        if desborda:
            ancho_canvas = max(40, ancho_zona - ancho_mas - ancho_flechas)
        else:
            ancho_canvas = min(req_tira, disponible_sin_flechas)

        self._canvas.configure(
            width=ancho_canvas,
            scrollregion=(0, 0, max(req_tira, ancho_canvas), ALTO_BARRA - 1),
        )
        if not desborda:
            self._canvas.xview_moveto(0.0)

        if getattr(self, "_pendiente_asegurar", False):
            self._pendiente_asegurar = False
            if not self._inicio_activo and self._activa_id is not None:
                self._asegurar_visible(self._activa_id)

    def _asegurar_visible(self, tab_id: int) -> None:
        item = self._items.get(tab_id)
        if item is None or not self._flechas_visibles:
            return
        total = max(1, self._tira.winfo_reqwidth())
        ancho_vis = max(1, self._canvas.winfo_width())
        if total <= ancho_vis:
            return
        x0 = item.winfo_x()
        x1 = x0 + item.winfo_width()
        vis_izq = self._canvas.canvasx(0)
        vis_der = vis_izq + ancho_vis
        if x0 < vis_izq:
            self._canvas.xview_moveto(max(0.0, x0 - 4) / total)
        elif x1 > vis_der:
            self._canvas.xview_moveto(min(total - ancho_vis, x1 - ancho_vis + 4) / total)

    def _desplazar(self, delta_px: float) -> None:
        if not self._flechas_visibles:
            return
        total = max(1, self._tira.winfo_reqwidth())
        ancho_vis = max(1, self._canvas.winfo_width())
        if total <= ancho_vis:
            return
        nuevo_x = min(max(0.0, self._canvas.canvasx(0) + delta_px), total - ancho_vis)
        self._canvas.xview_moveto(nuevo_x / total)

    def _rueda(self, evento):
        if evento.num == 4:
            delta = -80
        elif evento.num == 5:
            delta = 80
        else:
            delta = -int(evento.delta / 2)
        self._desplazar(delta)
        return "break"

    def _touchpad(self, dx: float, dy: float, _evento=None) -> None:
        paso = -dx if abs(dx) >= abs(dy) else -dy
        self._desplazar(paso * 1.5)

    def destroy(self) -> None:
        self._finalizar_arrastre_bindings()
        if self._trabajo_diseno is not None:
            try:
                self.after_cancel(self._trabajo_diseno)
            except Exception:
                pass
            self._trabajo_diseno = None
        super().destroy()
