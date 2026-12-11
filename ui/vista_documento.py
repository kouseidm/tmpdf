"""Visor de PDF: miniaturas a la izquierda y páginas con zoom a la derecha.

Las páginas se dibujan solo cuando entran en pantalla, así que un PDF de
cientos de páginas abre rápido y no consume mucha memoria.
"""
import bisect
import os
import queue
import tkinter as tk
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from collections import OrderedDict

import customtkinter as ctk
from PIL import Image, ImageTk
from tkinter import colorchooser, filedialog, messagebox

from core.anotaciones import COLOR_POR_DEFECTO, COLORES
from core.dibujo import COLORES_TRAZO, EstiloTrazo
from core.documento import ErrorPDF
from core.imagenes import cargar_imagen
from core.texto import COLORES_TEXTO, FAMILIAS, EstiloTexto
from ui import graficos, tema
from ui.fuentes import FAMILIA
from ui.herramienta_dibujo import HerramientaDibujo
from ui.herramienta_insertar import HerramientaInsertar
from ui.herramienta_lectura import HerramientaLectura
from ui.herramienta_marcado import HerramientaMarcado
from ui.herramienta_seleccion import HerramientaSeleccion
from ui.herramienta_texto import HerramientaTexto
from ui.organizador_paginas import OrganizadorPaginas
from ui.seleccion_paginas import SeleccionPaginas

PX_POR_PUNTO = 96 / 72  # 100 % = tamaño en pantalla a 96 ppp (como otros visores)
ZOOM_MIN, ZOOM_MAX = 0.25, 4.0
ZOOM_INICIAL_MAX = 1.25
PASOS_ZOOM = (0.25, 0.33, 0.5, 0.67, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0, 4.0)

MARGEN = 16        # espacio alrededor de las páginas
SEPARACION = 14    # espacio entre páginas
ANCHO_MINIATURA = 112
ETIQUETA = 20      # alto reservado para el número bajo cada miniatura
HERRAMIENTAS = (
    ("seleccion", "Seleccionar"),
    ("resaltar", "Resaltar"),
    ("subrayar", "Subrayar"),
    ("tachar", "Tachar"),
    ("texto", "Texto"),
    ("dibujo", "Dibujar"),
    ("imagen", "Insertar imagen"),
)
TIPOS_DIBUJO = (
    ("lapiz", "Lápiz"),
    ("marcador", "Marcador"),
    ("rectangulo", "Rectángulo"),
    ("circulo", "Círculo"),
    ("triangulo", "Triángulo"),
    ("flecha", "Flecha"),
    ("linea", "Línea"),
    ("borrador", "Goma de borrar"),
)
GROSORES = ("1", "2", "3", "5", "8", "12", "18", "24")
TAMANOS_TEXTO = (
    "6", "8", "9", "10", "11", "12", "14", "16", "18", "20", "24", "28",
    "32", "36", "48", "60", "72", "96", "120", "150", "200",
)
ANCHO_PANEL_MINIATURAS = 170
CACHE_IMAGENES_MAX_BYTES = 128 * 1024 * 1024  # límite por columna (128 MB)
UMBRAL_ZOOM_CLIP = 2.0  # por encima se rasteriza solo la región cercana a la vista


class _Tooltip:
    """Ayuda emergente pequeña para los botones que solo muestran un icono."""

    def __init__(self, widget, texto):
        self.widget = widget
        self.texto = texto
        self._trabajo = None
        self._ventana = None
        widget.bind("<Enter>", self._programar, add="+")
        widget.bind("<Leave>", self._ocultar, add="+")
        widget.bind("<ButtonPress>", self._ocultar, add="+")

    def _programar(self, _evento=None):
        self._cancelar_trabajo()
        self._trabajo = self.widget.after(450, self._mostrar)

    def _mostrar(self):
        self._trabajo = None
        if not self.widget.winfo_exists():
            return
        self._ventana = tk.Toplevel(self.widget)
        self._ventana.wm_overrideredirect(True)
        etiqueta = tk.Label(
            self._ventana, text=self.texto, bg=tema.AYUDA_FONDO, fg=tema.AYUDA_TEXTO,
            padx=8, pady=4, font=(FAMILIA, 9),
        )
        etiqueta.pack()
        self._ventana.geometry(
            f"+{self.widget.winfo_rootx()}+{self.widget.winfo_rooty() + self.widget.winfo_height() + 4}"
        )

    def _cancelar_trabajo(self):
        if self._trabajo is not None:
            try:
                self.widget.after_cancel(self._trabajo)
            except tk.TclError:
                pass
            self._trabajo = None

    def _ocultar(self, _evento=None):
        self._cancelar_trabajo()
        if self._ventana is not None:
            try:
                self._ventana.destroy()
            except tk.TclError:
                pass
            self._ventana = None


class _ColumnaPaginas(tk.Canvas):
    """Páginas apiladas en vertical; solo dibuja las que están a la vista."""

    def __init__(
        self,
        master,
        renderizar,
        fondo,
        margen,
        separacion,
        resalte=None,
        numeros=False,
        incremento=40,
    ):
        super().__init__(
            master,
            bg=fondo,
            highlightthickness=0,
            bd=0,
            yscrollincrement=incremento,
            takefocus=1,
        )
        self._renderizar = renderizar  # (indice, ancho_px, alto_px) -> imagen PIL
        self._margen = margen
        self._sep = separacion
        self._resalte = resalte
        self._numeros = numeros

        self._tams = []
        self._ys = []
        self._alto_total = 1
        self._ancho_total = 1
        self._ancho_region = 1
        self._ancho_ventana = 0
        self._items = {}  # indice -> (foto, [ids del lienzo], imagen PIL original)
        self._cache_imagenes = OrderedDict()  # (página, ancho, alto, clip) -> imagen PIL
        self._cache_imagenes_bytes = 0
        self._clips_items = {}
        self._congelado = False
        self._barra_v = None

        # Un solo trabajador por lienzo. DocumentoPDF serializa el acceso al
        # objeto PyMuPDF compartido para evitar operaciones concurrentes inseguras.
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="tmpdf-render")
        self._resultados_render = queue.SimpleQueue()
        self._pendientes = {}
        self._tokens_render = {}
        self._sin_renderizar = set()
        self._generacion_render = 0
        self._poll_render_id = None

        self.actual = 0
        self.seleccion = set()  # páginas elegidas (solo se usa en las miniaturas)
        self.al_mover = None
        self.al_clic_pagina = None
        self.al_redimensionar = None
        self.al_zoom = None  # recibe +1 / -1 con Ctrl + rueda

        self.bind("<Enter>", lambda _e: self.focus_set())
        self.bind("<Configure>", self._al_configurar)
        self.bind("<MouseWheel>", self._rueda)
        self.bind("<Button-4>", self._rueda)
        self.bind("<Button-5>", self._rueda)
        self.bind("<Button-1>", self._clic)

    # ----------------------------------------------------------- conexión

    def conectar_barras(self, barra_v, barra_h=None) -> None:
        self._barra_v = barra_v
        barra_v.configure(command=self.yview)
        self.configure(yscrollcommand=self._scroll_y)
        if barra_h is not None:
            barra_h.configure(command=self.xview)
            self.configure(xscrollcommand=barra_h.set)

    def _scroll_y(self, primero, ultimo) -> None:
        try:
            self._barra_v.set(primero, ultimo)
        except Exception:
            pass
        self._dibujar()
        if self.al_mover:
            self.al_mover()

    # ------------------------------------------------------------ tamaños

    def _slot(self, i) -> int:
        return self._tams[i][1] + (ETIQUETA if self._numeros else 0)

    def definir_tamanos(self, tams, preservar_cache=False) -> None:
        """Fija tamaños. En zoom conserva otras escalas; al cambiar páginas invalida."""
        self._congelado = True
        self._generacion_render += 1
        for futuro in self._pendientes.values():
            futuro.cancel()
        self._pendientes.clear()
        self._tokens_render.clear()
        self._tams = list(tams)
        self._ys = []
        y = self._margen
        for i in range(len(self._tams)):
            self._ys.append(y)
            y += self._slot(i) + self._sep
        self._alto_total = max(1, y - self._sep + self._margen)
        self._ancho_total = max(w for w, _ in self._tams) + 2 * self._margen

        self.delete("all")
        self._items.clear()
        self._clips_items.clear()
        if not preservar_cache:
            self._limpiar_cache_imagenes()
        self._actualizar_region()

    def terminar_cambio(self) -> None:
        self._congelado = False
        self._dibujar()

    def _actualizar_region(self) -> None:
        self._ancho_region = max(self._ancho_total, self.winfo_width())
        self.configure(scrollregion=(0, 0, self._ancho_region, self._alto_total))

    # ----------------------------------------------------------- posición

    def pagina_en(self, y) -> int:
        i = bisect.bisect_right(self._ys, y) - 1
        return min(max(i, 0), len(self._ys) - 1)

    def y_pagina(self, i) -> float:
        return self._ys[i]

    def pagina_actual(self) -> int:
        if not self._tams:
            return 0
        if self.yview()[1] >= 0.999:
            return len(self._tams) - 1
        return self.pagina_en(self.canvasy(0) + self.winfo_height() * 0.3)

    def mover_a_y(self, y) -> None:
        self.yview_moveto(max(0.0, y) / self._alto_total)

    def ancla(self):
        """(página, fracción) de lo que hay arriba de la vista, para conservarlo al hacer zoom."""
        top = self.canvasy(0)
        i = self.pagina_en(top)
        return i, (top - self._ys[i]) / self._tams[i][1]

    def restaurar_ancla(self, pagina, fraccion) -> None:
        self.mover_a_y(self._ys[pagina] + fraccion * self._tams[pagina][1])

    def centrar_horizontal(self) -> None:
        sobrante = self._ancho_region - self.winfo_width()
        if sobrante > 0:
            self.xview_moveto(sobrante / 2 / self._ancho_region)

    def asegurar_visible(self, i) -> None:
        arriba = self._ys[i] - 6
        abajo = self._ys[i] + self._slot(i) + 6
        top = self.canvasy(0)
        alto = self.winfo_height()
        if arriba < top:
            self.mover_a_y(arriba)
        elif abajo > top + alto:
            self.mover_a_y(abajo - alto)

    def ubicar(self, x, y, indice=None):
        """Dónde cae el punto (x, y) del canvas: (página, x_local, y_local) en píxeles.

        Sin `indice` devuelve None si el punto no cae sobre ninguna página.
        Con `indice` mide respecto a esa página aunque el punto quede fuera de ella.
        """
        if not self._tams:
            return None
        i = self.pagina_en(y) if indice is None else indice
        ancho, alto = self._tams[i]
        x0 = self._ancho_region / 2 - ancho / 2  # igual que en _crear
        y0 = self._ys[i]
        if indice is None and not (x0 <= x <= x0 + ancho and y0 <= y <= y0 + alto):
            return None
        return i, x - x0, y - y0

    def total(self) -> int:
        return len(self._tams)

    def indice_en(self, y):
        """La página que está a la altura `y` del canvas (None si no hay ninguna)."""
        if not self._tams:
            return None
        i = self.pagina_en(y)
        if self._ys[i] - self._sep / 2 <= y <= self._ys[i] + self._slot(i) + self._sep / 2:
            return i
        return None

    def hueco_en(self, y) -> int:
        """Entre qué páginas cae `y`: 0 = antes de la primera, total = después de la última."""
        return sum(1 for i in range(len(self._tams)) if y > self._ys[i] + self._slot(i) / 2)

    def mostrar_hueco(self, hueco) -> None:
        """Línea que indica dónde quedarán las páginas arrastradas (None la quita)."""
        self.delete("hueco")
        if hueco is None or not self._tams:
            return
        if hueco < len(self._tams):
            y = self._ys[hueco] - self._sep / 2
        else:
            y = self._ys[-1] + self._slot(len(self._tams) - 1) + self._sep / 2
        self.create_line(8, y, self.winfo_width() - 8, y, fill=tema.ACENTO, width=3, tags="hueco")

    def seleccionar(self, indices) -> None:
        nueva = set(indices)
        cambiadas = nueva ^ self.seleccion
        self.seleccion = nueva
        for i in cambiadas:
            if i in self._items:
                self._quitar(i)
        self._dibujar()

    def refrescar_todo(self) -> None:
        """Vuelve a dibujar todas las páginas (por ejemplo después de deshacer o rehacer)."""
        self._limpiar_cache_imagenes()
        for i in list(self._items):
            _foto, ids, _imagen = self._items.pop(i)
            self.delete(*ids)
        self._clips_items.clear()
        self._dibujar()

    def tamano(self, i):
        """(ancho, alto) en píxeles de la página `i` tal como está dibujada."""
        return self._tams[i]

    def origen(self, i):
        """Esquina superior izquierda de la página `i` en coordenadas del canvas."""
        ancho, _alto = self._tams[i]
        return self._ancho_region / 2 - ancho / 2, self._ys[i]

    def refrescar(self, i) -> None:
        """Vuelve a dibujar la página `i` (por ejemplo después de marcar texto)."""
        if i in self._items:
            _foto, ids, _imagen = self._items.pop(i)
            self.delete(*ids)
        self._invalidar_cache_pagina(i)
        self._dibujar()

    # ------------------------------------------------------------ dibujo

    def destroy(self):
        if self._poll_render_id is not None:
            try:
                self.after_cancel(self._poll_render_id)
            except tk.TclError:
                pass
            self._poll_render_id = None
        for futuro in self._pendientes.values():
            futuro.cancel()
        self._pendientes.clear()
        self._tokens_render.clear()
        self._sin_renderizar.clear()
        self._executor.shutdown(wait=False, cancel_futures=True)
        super().destroy()

    def _color_borde(self, i):
        if self._resalte and i == self.actual:
            return self._resalte, 2
        return tema.BORDE_PAGINA, 1

    def _clip_visible(self, i):
        """Región visible de una página en píxeles; None significa página completa."""
        if self._numeros:
            return None
        # Solo merece la pena recortar cuando el zoom principal es elevado.
        if getattr(self, "_zoom_actual", 1.0) <= UMBRAL_ZOOM_CLIP:
            return None
        ancho, alto = self._tams[i]
        x0 = self._ancho_region / 2 - ancho / 2
        y0 = self._ys[i]
        margen = 160
        izq = max(0, int(self.canvasx(0) - margen - x0))
        der = min(ancho, int(self.canvasx(self.winfo_width()) + margen - x0))
        sup = max(0, int(self.canvasy(0) - margen - y0))
        inf = min(alto, int(self.canvasy(self.winfo_height()) + margen - y0))
        if der <= izq or inf <= sup:
            return None
        # Cuantiza los bordes: pequeños movimientos de rueda no fuerzan otro render.
        bloque = 128
        izq = max(0, (izq // bloque) * bloque)
        sup = max(0, (sup // bloque) * bloque)
        der = min(ancho, ((der + bloque - 1) // bloque) * bloque)
        inf = min(alto, ((inf + bloque - 1) // bloque) * bloque)
        return (izq, sup, der, inf)

    def _cache_key(self, i, ancho, alto, clip):
        return (i, ancho, alto, clip)

    def _cache_obtener(self, clave):
        imagen = self._cache_imagenes.pop(clave, None)
        if imagen is not None:
            self._cache_imagenes[clave] = imagen
        return imagen

    def _cache_guardar(self, clave, imagen):
        anterior = self._cache_imagenes.pop(clave, None)
        if anterior is not None:
            self._cache_imagenes_bytes -= anterior.width * anterior.height * 3
        self._cache_imagenes[clave] = imagen
        self._cache_imagenes_bytes += imagen.width * imagen.height * 3
        while self._cache_imagenes and self._cache_imagenes_bytes > CACHE_IMAGENES_MAX_BYTES:
            _clave, vieja = self._cache_imagenes.popitem(last=False)
            self._cache_imagenes_bytes -= vieja.width * vieja.height * 3

    def _invalidar_cache_pagina(self, indice):
        for clave in [k for k in self._cache_imagenes if k[0] == indice]:
            imagen = self._cache_imagenes.pop(clave)
            self._cache_imagenes_bytes -= imagen.width * imagen.height * 3

    def _limpiar_cache_imagenes(self):
        self._cache_imagenes.clear()
        self._cache_imagenes_bytes = 0

    def _crear(self, i) -> None:
        ancho, alto = self._tams[i]
        y = self._ys[i]
        x0 = self._ancho_region / 2 - ancho / 2
        clip = self._clip_visible(i)
        clave = self._cache_key(i, ancho, alto, clip)
        imagen = self._cache_obtener(clave)
        if imagen is None:
            if i in self._sin_renderizar:
                imagen = None
        pendiente = imagen is None
        if pendiente:
            if clip is None:
                imagen = Image.new("RGB", (ancho, alto), "white")
            else:
                imagen = Image.new("RGB", (clip[2] - clip[0], clip[3] - clip[1]), "white")
        elif clip is None and imagen.size != (ancho, alto):
            imagen = imagen.resize((ancho, alto), Image.Resampling.LANCZOS)
        foto = ImageTk.PhotoImage(imagen)
        px = clip[0] if clip else 0
        py = clip[1] if clip else 0

        color, grosor = self._color_borde(i)
        ids = [
            self.create_image(x0 + px, y + py, image=foto, anchor="nw"),
            self.create_rectangle(
                x0 - 1, y - 1, x0 + ancho, y + alto, outline=color, width=grosor
            ),
        ]
        if self._numeros:
            ids.append(self.create_text(
                x0 + ancho / 2, y + alto + ETIQUETA / 2, text=str(i + 1),
                fill=tema.TEXTO_SUAVE, font=(FAMILIA, 9),
            ))
        if i in self.seleccion:
            fondo = self.create_rectangle(
                x0 - 7, y - 5, x0 + ancho + 7, y + alto + ETIQUETA,
                fill=tema.ACENTO_SUAVE, outline=tema.ACENTO,
            )
            self.tag_lower(fondo)
            ids.append(fondo)
        self._items[i] = (foto, ids, imagen)
        self._clips_items[i] = clip
        if pendiente:
            self._solicitar_render(i, ancho, alto, clip)

    def _solicitar_render(self, indice, ancho, alto, clip=None) -> None:
        if indice in self._pendientes or indice not in self._items:
            return
        generacion = self._generacion_render
        token = object()
        self._tokens_render[indice] = token
        renderizar = self._renderizar

        def trabajo():
            try:
                imagen = renderizar(indice, ancho, alto, clip)
                if not isinstance(imagen, Image.Image):
                    raise TypeError("El renderizador no devolvió una imagen PIL")
                esperado = (clip[2] - clip[0], clip[3] - clip[1]) if clip else (ancho, alto)
                if imagen.size != esperado:
                    imagen = imagen.resize(esperado, Image.Resampling.LANCZOS)
                return imagen, None
            except Exception as error:
                return None, error

        futuro = self._executor.submit(trabajo)
        self._pendientes[indice] = futuro

        def terminado(resultado):
            try:
                imagen, error = resultado.result()
            except Exception:
                imagen = None
            self._resultados_render.put((generacion, indice, token, imagen, clip))

        futuro.add_done_callback(terminado)
        if self._poll_render_id is None:
            self._programar_poll_render()

    def _programar_poll_render(self):
        if self._poll_render_id is None:
            try:
                self._poll_render_id = self.after(25, self._procesar_resultados_render)
            except tk.TclError:
                self._poll_render_id = None

    def _procesar_resultados_render(self):
        self._poll_render_id = None
        while True:
            try:
                generacion, indice, token, imagen, clip = self._resultados_render.get_nowait()
            except queue.Empty:
                break
            if self._tokens_render.get(indice) is not token:
                continue
            self._tokens_render.pop(indice, None)
            self._pendientes.pop(indice, None)
            if imagen is None or generacion != self._generacion_render or indice not in self._items:
                continue
            if self._clips_items.get(indice) != clip:
                continue
            try:
                _foto_anterior, ids, _imagen_anterior = self._items[indice]
                foto = ImageTk.PhotoImage(imagen)
                self.coords(ids[0], self._ancho_region / 2 - self._tams[indice][0] / 2 + (clip[0] if clip else 0), self._ys[indice] + (clip[1] if clip else 0))
                self.itemconfigure(ids[0], image=foto)
                self._items[indice] = (foto, ids, imagen)
                self._cache_guardar(self._cache_key(indice, *self._tams[indice], clip), imagen)
                self._sin_renderizar.discard(indice)
            except tk.TclError:
                continue
        if self._pendientes:
            self._programar_poll_render()

    def _quitar(self, i) -> None:
        _foto, ids, imagen = self._items.pop(i)
        self.delete(*ids)
        clip = self._clips_items.pop(i, None)
        # Reingresa al LRU para que volver a esta zona no exija rasterizarla otra vez.
        if i not in self._pendientes and imagen is not None:
            self._cache_guardar(self._cache_key(i, *self._tams[i], clip), imagen)

    def _dibujar(self) -> None:
        if self._congelado or not self._tams:
            return
        alto = max(self.winfo_height(), 1)
        extra = 80 if getattr(self, "_zoom_actual", 1.0) > UMBRAL_ZOOM_CLIP and not self._numeros else max(alto // 2, 200)
        arriba = self.canvasy(0) - extra
        abajo = self.canvasy(alto) + extra

        n = len(self._tams)
        i = max(0, bisect.bisect_right(self._ys, arriba) - 1)
        visibles = []
        while i < n and self._ys[i] <= abajo:
            visibles.append(i)
            i += 1

        conjunto = set(visibles)
        # Cancela trabajos que ya no aportan: el callback de un render en curso
        # será ignorado mediante su token aunque el hilo no pueda interrumpirse.
        for k in list(self._pendientes):
            if k not in conjunto:
                self._tokens_render.pop(k, None)
                self._sin_renderizar.add(k)
                futuro = self._pendientes.pop(k)
                futuro.cancel()
        for k in [k for k in self._items if k not in conjunto]:
            self._quitar(k)
        for k in visibles:
            if k in self._items and self._clips_items.get(k) != self._clip_visible(k):
                self._tokens_render.pop(k, None)
                futuro = self._pendientes.pop(k, None)
                if futuro is not None:
                    futuro.cancel()
                self._quitar(k)
            if k not in self._items:
                self._crear(k)
        self.tag_raise("seleccion")  # el recuadro de selección debe quedar sobre las páginas
        self.tag_raise("seleccion_lectura")

    def marcar(self, i) -> None:
        """Resalta la página `i` (solo tiene efecto si hay color de resalte)."""
        if i == self.actual:
            return
        anterior, self.actual = self.actual, i
        for k in (anterior, i):
            if k in self._items:
                color, grosor = self._color_borde(k)
                self.itemconfigure(self._items[k][1][1], outline=color, width=grosor)

    def _escalar_previsualizacion(self, factor: float) -> None:
        """Escala rápidamente las páginas ya renderizadas durante el arrastre."""
        if not self._tams or factor <= 0 or abs(factor - 1.0) < 0.015:
            return
        ancla = self.ancla()
        self._tams = [
            (max(1, round(w * factor)), max(1, round(h * factor)))
            for w, h in self._tams
        ]
        self._ys = []
        y = self._margen
        for i in range(len(self._tams)):
            self._ys.append(y)
            y += self._slot(i) + self._sep
        self._alto_total = max(1, y - self._sep + self._margen)

        def escalar(imagen):
            nuevo_tam = (max(1, round(imagen.width * factor)), max(1, round(imagen.height * factor)))
            return imagen.resize(nuevo_tam, Image.Resampling.BILINEAR)

        for i, (foto, ids, imagen) in list(self._items.items()):
            nueva = escalar(imagen)
            nueva_foto = ImageTk.PhotoImage(nueva)
            self.itemconfigure(ids[0], image=nueva_foto)
            self._items[i] = (nueva_foto, ids, nueva)
        self._actualizar_region()
        self.restaurar_ancla(*ancla)
        for i, (foto, ids, _imagen) in list(self._items.items()):
            x0 = self._ancho_region / 2 - self._tams[i][0] / 2
            y0 = self._ys[i]
            ancho, alto = self._tams[i]
            self.coords(ids[0], x0, y0)
            self.coords(ids[1], x0 - 1, y0 - 1, x0 + ancho, y0 + alto)
            if self._numeros and len(ids) > 2:
                self.coords(ids[2], x0 + ancho / 2, y0 + alto + ETIQUETA / 2)
            if i in self.seleccion and len(ids) > 3:
                self.coords(ids[3], x0 - 7, y0 - 5, x0 + ancho + 7, y0 + alto + ETIQUETA)

    # ----------------------------------------------------------- eventos

    def _al_configurar(self, evento) -> None:
        if evento.width != self._ancho_ventana:
            anterior = self._ancho_ventana
            self._ancho_ventana = evento.width
            self._actualizar_region()
            if anterior > 1 and self._tams:
                # Mantiene una vista provisional fluida sin volver a consultar el PDF.
                self._escalar_previsualizacion(evento.width / anterior)
            if self.al_redimensionar:
                self.al_redimensionar()
        self._dibujar()

    def _rueda(self, evento):
        if evento.num == 4:
            delta = 120
        elif evento.num == 5:
            delta = -120
        else:
            delta = evento.delta

        if evento.state & 0x4 and self.al_zoom:  # Ctrl + rueda (o pellizco) = zoom
            self._acum_zoom = getattr(self, "_acum_zoom", 0) + delta
            if abs(self._acum_zoom) >= 120:
                self.al_zoom(1 if self._acum_zoom > 0 else -1)
                self._acum_zoom = 0
            return "break"

        # Acumula el delta: la rueda da 120 por clic, el touchpad da valores chicos
        self._acum_rueda = getattr(self, "_acum_rueda", 0) + delta
        pasos = int(self._acum_rueda / 40)  # 120 / 40 = 3 unidades por clic, como antes
        if pasos:
            self._acum_rueda -= pasos * 40
            if evento.state & 0x1:  # Shift + rueda = horizontal
                self.xview_scroll(-pasos, "units")
            else:
                self.yview_scroll(-pasos, "units")
        return "break"
    
    def _clic(self, evento) -> None:
        self.focus_set()
        if not (self.al_clic_pagina and self._tams):
            return
        y = self.canvasy(evento.y)
        i = self.pagina_en(y)
        if self._ys[i] - self._sep <= y <= self._ys[i] + self._slot(i) + self._sep:
            self.al_clic_pagina(i)


class VistaDocumento(ctk.CTkFrame):
    """Barra de herramientas + miniaturas + páginas de un PDF abierto."""

    def __init__(self, master, documento, nombre, al_cerrar=None) -> None:
        super().__init__(master, fg_color="transparent")
        self.documento = documento
        self._al_cerrar = al_cerrar
        self._total = documento.total_paginas
        self._tam_pts = [documento.tamano_pagina(i) for i in range(self._total)]

        self.zoom = 1.0
        self._ajuste = True
        self._listo = False
        self._editando_pagina = False
        self._trabajos = {}
        self._redibujado_pendiente = False
        self.organizador = None      # la pestaña de organizar páginas (se crea la primera vez que se abre)
        self._en_organizador = False
        self._miniaturas_ocultas = False
        self.al_cambiar_organizador = None  # función(activo: bool); la ventana la usa para marcar su botón

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        self._crear_barra(nombre)
        self._crear_herramientas()
        self._crear_barra_texto()
        self._crear_barra_dibujo()
        self._crear_cuerpo()
        self._actualizar_herramientas()

        self.miniaturas.definir_tamanos(self._tams_miniaturas())
        self.miniaturas.terminar_cambio()
        self.paginas._zoom_actual = self.zoom
        self.paginas.definir_tamanos(self._tams_principal())
        self.paginas.terminar_cambio()
        self._actualizar_indicadores()
        self.actualizar_historial()

    @staticmethod
    def _abreviar(nombre) -> str:
        return nombre if len(nombre) <= 36 else nombre[:33] + "…"

    def actualizar_nombre(self, nombre) -> None:
        """Cambia el nombre que se ve en la barra (por ejemplo después de Guardar como)."""
        self._etiqueta_nombre.configure(text=self._abreviar(nombre))

    @property
    def en_organizador(self) -> bool:
        """True si la vista está mostrando el organizador de páginas."""
        return self._en_organizador

    def preparar_ocultar(self) -> None:
        """Confirma textos pendientes y cancela trazos a medias antes de cambiar de pestaña."""
        self.confirmar_texto_pendiente()
        dibujo = getattr(self, "dibujo", None)
        if dibujo is not None:
            dibujo.cancelar()
        insertar = getattr(self, "insertar", None)
        if insertar is not None:
            insertar.cancelar()

    def pagina_actual(self) -> int:
        """Índice (desde 0) de la página que se está viendo."""
        return self.paginas.pagina_actual()

    def guardar_estado(self) -> dict:
        """Zoom, página y pestaña actuales (para recrear el visor, por ejemplo al cambiar de modo)."""
        return {
            "zoom": self.zoom,
            "ajuste": self._ajuste,
            "pagina": self.pagina_actual(),
            "organizador": self._en_organizador,
            "miniaturas_ocultas": self._miniaturas_ocultas,
        }

    def restaurar_estado(self, estado: dict, intentos: int = 15) -> None:
        """Vuelve al zoom y la página guardados (espera a que el visor tenga su tamaño)."""
        try:
            if not self.winfo_exists():
                return
            if not self._listo and intentos > 0:
                previo = self._trabajos.pop("restaurar_estado", None)
                if previo is not None:
                    try:
                        self.after_cancel(previo)
                    except Exception:
                        pass
                self._trabajos["restaurar_estado"] = self.after(
                    100, lambda: self.restaurar_estado(estado, intentos - 1)
                )
                return
            self._aplicar_zoom(estado["zoom"], ajuste=estado["ajuste"])
            self.ir_a_pagina(estado["pagina"])
            if estado.get("miniaturas_ocultas") and not self._miniaturas_ocultas:
                self._alternar_miniaturas()
            if estado["organizador"] and not self._en_organizador:
                self._abrir_organizador()
        except Exception:
            pass  # si la ventana ya se cerró o algo falla, el visor queda en su estado inicial

    # ------------------------------------------------------------ diseño

    def _boton(self, padre, texto, comando, ancho):
        return ctk.CTkButton(
            padre,
            text=texto,
            command=comando,
            width=ancho,
            height=30,
            corner_radius=8,
            border_width=1,
            border_color=tema.BOTON_BORDE,
            fg_color=tema.BOTON,
            hover_color=tema.BOTON_HOVER,
            text_color=tema.TEXTO,
            font=ctk.CTkFont(size=13),
        )

    def _crear_barra(self, nombre) -> None:
        barra = ctk.CTkFrame(self, height=44, corner_radius=8, fg_color=tema.BARRA)
        barra.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        barra.pack_propagate(False)

        # Lo de la derecha se empaqueta primero para que el nombre ceda espacio si falta.
        self._boton(barra, "Ajustar", self._ajustar_ancho, 70).pack(side="right", padx=(3, 10))
        self._boton(barra, "+", lambda: self._paso_zoom(+1), 32).pack(side="right", padx=3)
        self._etiqueta_zoom = ctk.CTkLabel(
            barra, text="100 %", width=52, text_color=tema.TEXTO, font=ctk.CTkFont(size=13)
        )
        self._etiqueta_zoom.pack(side="right")
        self._boton(barra, "−", lambda: self._paso_zoom(-1), 32).pack(side="right", padx=3)

        self._etiqueta_total = ctk.CTkLabel(
            barra, text=f"/ {self._total}", text_color=tema.TEXTO_SUAVE, font=ctk.CTkFont(size=13)
        )
        self._etiqueta_total.pack(side="right", padx=(2, 16))
        self._entrada_pagina = ctk.CTkEntry(
            barra,
            width=48,
            height=30,
            justify="center",
            fg_color=tema.BOTON,
            border_color=tema.BOTON_BORDE,
            text_color=tema.TEXTO,
        )
        self._entrada_pagina.pack(side="right")
        self._entrada_pagina.bind("<Return>", self._ir_a_pagina_escrita)
        self._entrada_pagina.bind("<FocusIn>", lambda _e: self._cambiar_edicion(True))
        self._entrada_pagina.bind("<FocusOut>", lambda _e: self._cambiar_edicion(False))

        # Deshacer y rehacer: se empaquetan antes que el nombre, que es el que cede espacio.
        self._iconos_historial = {}
        self._botones_historial = {}
        for clave, comando in (("deshacer", self.deshacer), ("rehacer", self.rehacer)):
            normal = graficos.crear_icono(clave, 18, graficos.COLOR_ICONO)
            apagado = graficos.crear_icono(clave, 18, graficos.COLOR_ICONO_DESACTIVADO)
            self._iconos_historial[clave] = (normal, apagado)
            boton = ctk.CTkButton(
                barra, text="", image=normal, command=comando, width=34, **self._estilo_btn()
            )
            boton.pack(side="left", padx=(10 if clave == "deshacer" else 3, 0), pady=7)
            self._botones_historial[clave] = boton

        self._etiqueta_nombre = ctk.CTkLabel(
            barra,
            text=self._abreviar(nombre),
            anchor="w",
            text_color=tema.TEXTO,
            font=ctk.CTkFont(size=14, weight="bold"),
        )
        self._etiqueta_nombre.pack(side="left", padx=(12, 8))

    def _crear_cuerpo(self) -> None:
        cuerpo = ctk.CTkFrame(self, fg_color="transparent")
        cuerpo.grid(row=3, column=0, sticky="nsew")
        self._cuerpo = cuerpo
        cuerpo.grid_columnconfigure(1, weight=1)
        cuerpo.grid_rowconfigure(0, weight=1)

        # Miniaturas
        panel_mini = ctk.CTkFrame(
            cuerpo, width=ANCHO_PANEL_MINIATURAS, corner_radius=8, fg_color=tema.MINIATURAS_FONDO
        )
        panel_mini.grid(row=0, column=0, sticky="ns", padx=(0, 10))
        self._panel_mini = panel_mini
        panel_mini.grid_propagate(False)
        panel_mini.grid_columnconfigure(0, weight=1)
        panel_mini.grid_rowconfigure(0, weight=1)

        self.miniaturas = _ColumnaPaginas(
            panel_mini,
            self._renderizar_miniatura,
            fondo=tema.MINIATURAS_FONDO,
            margen=14,
            separacion=10,
            resalte=tema.ACENTO,
            numeros=True,
            incremento=30,
        )
        self.miniaturas.grid(row=0, column=0, sticky="nsew", padx=(2, 0), pady=4)
        barra_mini = ctk.CTkScrollbar(panel_mini, width=12)
        barra_mini.grid(row=0, column=1, sticky="ns", pady=4, padx=(0, 2))
        self.miniaturas.conectar_barras(barra_mini)
        self.seleccion_paginas = SeleccionPaginas(
            self.miniaturas,
            self.ir_a_pagina,
            self._rotar_paginas,
            self._eliminar_paginas,
            self._mover_paginas,
            self._extraer_paginas,
        )

        # Página(s)
        panel_pag = ctk.CTkFrame(cuerpo, corner_radius=8, fg_color=tema.FONDO_VISOR)
        panel_pag.grid(row=0, column=1, sticky="nsew")
        panel_pag.grid_columnconfigure(0, weight=1)
        panel_pag.grid_rowconfigure(0, weight=1)

        self.paginas = _ColumnaPaginas(
            panel_pag,
            self._renderizar_pagina,
            fondo=tema.FONDO_VISOR,
            margen=MARGEN,
            separacion=SEPARACION,
        )
        self.paginas.grid(row=0, column=0, sticky="nsew", padx=(4, 0), pady=(4, 0))
        barra_v = ctk.CTkScrollbar(panel_pag)
        barra_v.grid(row=0, column=1, sticky="ns", pady=4, padx=(0, 3))
        barra_h = ctk.CTkScrollbar(panel_pag, orientation="horizontal")
        barra_h.grid(row=1, column=0, sticky="ew", padx=4, pady=(0, 3))
        self.paginas.conectar_barras(barra_v, barra_h)

        self.paginas.al_mover = self._actualizar_indicadores
        self.paginas.al_redimensionar = self._al_redimensionar
        self.paginas.al_zoom = self._paso_zoom
        self._enlazar_teclas()
        self._crear_tirador_miniaturas(cuerpo)

        self.marcado = HerramientaMarcado(
            self.paginas,
            self.paginas.ubicar,
            self.paginas.origen,
            lambda: self.zoom * PX_POR_PUNTO,
            self.documento.caracteres_pagina,
            self._marcar,
        )
        self.texto = HerramientaTexto(
            self.paginas,
            self.paginas.ubicar,
            lambda: self.zoom * PX_POR_PUNTO,
            self._estilo_texto,
            self._escribir,
            self.paginas.origen,
        )
        self.dibujo = HerramientaDibujo(
            self.paginas,
            self.paginas.ubicar,
            self.paginas.origen,
            self.paginas.tamano,
            lambda: self.zoom * PX_POR_PUNTO,
            self._estilo_trazo,
            self._dibujar,
            self._buscar_dibujos,
            self._borrar_dibujos,
        )
        self.insertar = HerramientaInsertar(
            self.paginas,
            self.paginas.ubicar,
            self.paginas.origen,
            self.paginas.tamano,
            lambda: self.zoom * PX_POR_PUNTO,
            self._colocar,
        )
        self._imagen_elegida = None
        self.seleccion = HerramientaSeleccion(
            self.paginas,
            self.paginas.ubicar,
            self.paginas.origen,
            lambda: self.zoom * PX_POR_PUNTO,
            self._buscar_objeto,
            self._mover_objeto,
            self._borrar_objeto,
            self._editar_objeto,
            self._al_cambiar_seleccion,
            self._redimensionar_objeto,
            self._rotar_imagen,
            self.paginas.tamano,
        )
        self.lectura = HerramientaLectura(
            self.paginas,
            self.paginas.ubicar,
            self.paginas.origen,
            lambda: self.zoom * PX_POR_PUNTO,
            self.documento.caracteres_pagina,
            self.documento.texto_de_rango,
            self._avisar_error,
            self.documento.enlaces_pagina,
            self._abrir_enlace,
        )

    def _crear_tirador_miniaturas(self, cuerpo) -> None:
        self._iconos_tirador = {
            "ocultar": graficos.crear_icono("chevron_izquierda", 14, graficos.COLOR_ICONO),
            "mostrar": graficos.crear_icono("chevron_derecha", 14, graficos.COLOR_ICONO),
        }
        self._tirador_miniaturas = ctk.CTkButton(
            cuerpo,
            text="",
            image=self._iconos_tirador["ocultar"],
            command=self._alternar_miniaturas,
            width=16,
            height=46,
            corner_radius=8,
            border_width=1,
            border_color=tema.LINEA,
            fg_color=tema.MINIATURAS_FONDO,
            hover_color=tema.BOTON_HOVER,
        )
        self._ayuda_tirador = _Tooltip(self._tirador_miniaturas, "Ocultar miniaturas")
        self._ubicar_tirador_miniaturas()

    def _ubicar_tirador_miniaturas(self) -> None:
        if self._miniaturas_ocultas:
            self._tirador_miniaturas.place(x=0, rely=0.5, anchor="w")
        else:
            self._tirador_miniaturas.place(x=ANCHO_PANEL_MINIATURAS, rely=0.5, anchor="w")

    def _alternar_miniaturas(self) -> None:
        self._miniaturas_ocultas = not self._miniaturas_ocultas
        if self._miniaturas_ocultas:
            self._panel_mini.grid_remove()
        else:
            self._panel_mini.grid()
        oculto = self._miniaturas_ocultas
        self._tirador_miniaturas.configure(image=self._iconos_tirador["mostrar" if oculto else "ocultar"])
        self._ayuda_tirador.texto = "Mostrar miniaturas" if oculto else "Ocultar miniaturas"
        self._ubicar_tirador_miniaturas()
        self.paginas.focus_set()

    def _enlazar_teclas(self) -> None:
        p = self.paginas
        p.bind("<Prior>", lambda _e: p.yview_scroll(-1, "pages"))
        p.bind("<Next>", lambda _e: p.yview_scroll(1, "pages"))
        p.bind("<Up>", lambda _e: p.yview_scroll(-3, "units"))
        p.bind("<Down>", lambda _e: p.yview_scroll(3, "units"))
        p.bind("<Home>", lambda _e: p.yview_moveto(0))
        p.bind("<End>", lambda _e: p.yview_moveto(1))
        p.bind("<Control-plus>", lambda _e: self._paso_zoom(+1))
        p.bind("<Control-equal>", lambda _e: self._paso_zoom(+1))
        p.bind("<Control-minus>", lambda _e: self._paso_zoom(-1))
        p.bind("<Control-Key-0>", lambda _e: self._aplicar_zoom(1.0))
        p.bind("<Escape>", lambda _e: self._desactivar_herramienta())

    # ------------------------------------------------------------ herramientas

    @staticmethod
    def _hex(rgb) -> str:
        return "#%02X%02X%02X" % tuple(round(c * 255) for c in rgb)

    def _estilo_btn(self, **extra) -> dict:
        """Aspecto común de los botones pequeños de las barras."""
        base = dict(
            height=30,
            corner_radius=8,
            border_width=1,
            border_color=tema.BOTON_BORDE,
            fg_color=tema.BOTON,
            hover_color=tema.BOTON_HOVER,
            text_color=tema.TEXTO,
            font=ctk.CTkFont(size=13),
        )
        base.update(extra)
        return base

    def _crear_herramientas(self) -> None:
        barra = ctk.CTkFrame(self, height=44, corner_radius=8, fg_color=tema.BARRA)
        barra.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        barra.pack_propagate(False)
        self._barra_herramientas = barra

        self._botones_herramienta = {}
        self._iconos_herramienta = []  # hay que guardarlos o Tk los borra
        self._ayudas_herramienta = []
        for tipo, texto in HERRAMIENTAS:
            icono = graficos.crear_icono(tipo, 18, graficos.COLOR_ICONO)
            self._iconos_herramienta.append(icono)
            boton = ctk.CTkButton(
                barra,
                text="",  # solo icono: con texto no entran en la ventana pequeña
                image=icono,
                command=lambda t=tipo: self._elegir_herramienta(t),
                width=34,
                **self._estilo_btn(),
            )
            boton.pack(side="left", padx=(8, 0), pady=7)
            self._ayudas_herramienta.append(_Tooltip(boton, texto))
            self._botones_herramienta[tipo] = boton

        # Colores del marcado de texto (se esconden cuando la herramienta es "Texto")
        self._marco_colores = ctk.CTkFrame(barra, fg_color="transparent")
        self._marco_colores.pack(side="left", fill="y")
        ctk.CTkFrame(self._marco_colores, width=1, fg_color=tema.LINEA).pack(
            side="left", fill="y", padx=10, pady=8
        )
        self._botones_color = {}
        for nombre, rgb in COLORES.items():
            boton = ctk.CTkButton(
                self._marco_colores,
                text="",
                command=lambda c=nombre: self._elegir_color(c),
                width=22,
                height=22,
                corner_radius=11,
                border_width=0,
                border_color=tema.TEXTO,
                fg_color=self._hex(rgb),
                hover_color=self._hex(rgb),
            )
            boton.pack(side="left", padx=2, pady=11)
            self._botones_color[nombre] = boton

    def _crear_barra_texto(self) -> None:
        """Opciones de la herramienta Texto: fuente, tamaño, negrita, cursiva y color."""
        barra = ctk.CTkFrame(self, height=44, corner_radius=8, fg_color=tema.BARRA)
        barra.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        barra.pack_propagate(False)
        barra.grid_remove()  # solo se ve con la herramienta Texto
        self._barra_texto = barra

        self._negrita = False
        self._cursiva = False
        self._color_texto = COLORES_TEXTO["negro"]

        self._menu_fuente = ctk.CTkOptionMenu(
            barra,
            values=list(FAMILIAS),
            command=lambda _valor: self._aplicar_estilo_a_seleccion(),
            width=110,
            height=30,
            fg_color=tema.BOTON,
            button_color=tema.BOTON_BORDE,
            button_hover_color=tema.BOTON_BORDE,
            text_color=tema.TEXTO,
            dropdown_fg_color=tema.PANEL,
            dropdown_text_color=tema.TEXTO,
            dropdown_hover_color=tema.BOTON_HOVER,
            font=ctk.CTkFont(size=13),
        )
        self._menu_fuente.set(FAMILIAS[0])
        self._menu_fuente.pack(side="left", padx=(10, 0), pady=7)

        self._combo_tamano = ctk.CTkComboBox(
            barra,
            values=list(TAMANOS_TEXTO),
            command=lambda _valor: self._aplicar_estilo_a_seleccion(),
            width=72,
            height=30,
            fg_color=tema.BOTON,
            border_color=tema.BOTON_BORDE,
            button_color=tema.BOTON_BORDE,
            button_hover_color=tema.BOTON_BORDE,
            text_color=tema.TEXTO,
            dropdown_fg_color=tema.PANEL,
            dropdown_text_color=tema.TEXTO,
            dropdown_hover_color=tema.BOTON_HOVER,
            font=ctk.CTkFont(size=13),
        )
        self._combo_tamano.set("14")
        self._combo_tamano.bind("<Return>", lambda _e: self._aplicar_estilo_a_seleccion())
        self._combo_tamano.pack(side="left", padx=(8, 0), pady=7)

        self._boton_negrita = ctk.CTkButton(
            barra,
            text="N",
            command=self._alternar_negrita,
            width=30,
            **self._estilo_btn(font=ctk.CTkFont(size=13, weight="bold")),
        )
        self._boton_negrita.pack(side="left", padx=(8, 0), pady=7)
        self._boton_cursiva = ctk.CTkButton(
            barra,
            text="K",
            command=self._alternar_cursiva,
            width=30,
            **self._estilo_btn(font=ctk.CTkFont(size=13, slant="italic")),
        )
        self._boton_cursiva.pack(side="left", padx=(4, 0), pady=7)

        ctk.CTkFrame(barra, width=1, fg_color=tema.LINEA).pack(side="left", fill="y", padx=10, pady=8)
        self._botones_color_texto = {}
        for nombre, rgb in COLORES_TEXTO.items():
            boton = ctk.CTkButton(
                barra,
                text="",
                command=lambda r=rgb: self._elegir_color_texto(r),
                width=22,
                height=22,
                corner_radius=11,
                border_width=0,
                border_color=tema.ACENTO,
                fg_color=self._hex(rgb),
                hover_color=self._hex(rgb),
            )
            boton.pack(side="left", padx=2, pady=11)
            self._botones_color_texto[nombre] = boton
        self._boton_otro_color = ctk.CTkButton(
            barra, text="Otro…", command=self._otro_color_texto, width=56, **self._estilo_btn()
        )
        self._boton_otro_color.pack(side="left", padx=(6, 0), pady=7)

    # ------------------------------------------------------ estado de las barras

    def _herramienta_activa(self):
        if self.seleccion.activa:
            return "seleccion"
        if self.texto.activa:
            return "texto"
        if self.dibujo.activa:
            return "dibujo"
        if self.insertar.activa:
            return "imagen"
        return self.marcado.tipo if self.marcado.activa else None

    def _seleccion_es_texto(self) -> bool:
        objeto = self.seleccion.objeto
        return objeto is not None and objeto.tipo == "texto"

    def _actualizar_herramientas(self) -> None:
        activa = self._herramienta_activa()
        if activa is None:
            self.lectura.activar()
        else:
            self.lectura.desactivar()
        for tipo, boton in self._botones_herramienta.items():
            elegido = tipo == activa
            boton.configure(
                fg_color=tema.ACENTO_SUAVE if elegido else tema.BOTON,
                border_color=tema.ACENTO if elegido else tema.BOTON_BORDE,
            )
        for nombre, boton in self._botones_color.items():
            boton.configure(border_width=2 if nombre == self.marcado.color else 0)

        # Colores del marcado y opciones de texto: cada uno aparece con su herramienta.
        # Con "Seleccionar" la barra de texto queda siempre visible: si apareciera solo al
        # seleccionar, empujaría el visor hacia abajo y el segundo clic de un doble clic
        # caería fuera del texto.
        con_barra_texto = activa in ("texto", "seleccion")
        con_colores = activa not in ("texto", "seleccion", "dibujo", "imagen")
        if activa == "dibujo":
            self._barra_dibujo.grid()
            self._actualizar_barra_dibujo()
        else:
            self._barra_dibujo.grid_remove()
        if con_barra_texto:
            self._barra_texto.grid()
        else:
            self._barra_texto.grid_remove()
        if con_colores:
            if not self._marco_colores.winfo_ismapped():
                self._marco_colores.pack(side="left", fill="y")
        else:
            self._marco_colores.pack_forget()
        self._actualizar_barra_texto()

    def _actualizar_barra_texto(self) -> None:
        self._boton_negrita.configure(
            fg_color=tema.ACENTO_SUAVE if self._negrita else tema.BOTON,
            border_color=tema.ACENTO if self._negrita else tema.BOTON_BORDE,
        )
        self._boton_cursiva.configure(
            fg_color=tema.ACENTO_SUAVE if self._cursiva else tema.BOTON,
            border_color=tema.ACENTO if self._cursiva else tema.BOTON_BORDE,
        )
        de_la_paleta = False
        for nombre, boton in self._botones_color_texto.items():
            igual = COLORES_TEXTO[nombre] == self._color_texto
            de_la_paleta = de_la_paleta or igual
            boton.configure(border_width=2 if igual else 0)
        self._boton_otro_color.configure(
            border_color=tema.ACENTO if not de_la_paleta else tema.BOTON_BORDE,
            border_width=2 if not de_la_paleta else 1,
        )

    def _elegir_herramienta(self, tipo) -> None:
        if self._herramienta_activa() == tipo:
            self._desactivar_herramienta()  # segundo clic en el mismo botón: apagar
            return
        if tipo == "imagen" and not self._pedir_imagen():
            return  # canceló o la imagen no sirve: todo sigue como estaba
        self._apagar_herramientas()
        if tipo == "seleccion":
            self.seleccion.activar()
        elif tipo == "texto":
            self.texto.activar()
        elif tipo == "dibujo":
            self.dibujo.activar()
        elif tipo == "imagen":
            self.insertar.activar()
        else:
            self.marcado.activar(tipo)
            self.marcado.color = COLOR_POR_DEFECTO[tipo]
        self._actualizar_herramientas()
        self.paginas.focus_set()

    def _apagar_herramientas(self) -> None:
        self.texto.desactivar()
        self.marcado.desactivar()
        self.dibujo.desactivar()
        self.insertar.desactivar()
        self.seleccion.desactivar()
        self.lectura.desactivar()

    def _desactivar_herramienta(self) -> None:
        self._apagar_herramientas()
        self._actualizar_herramientas()

    def confirmar_texto_pendiente(self) -> None:
        """Si hay un texto a medio escribir, lo coloca en la página (se llama antes de guardar o cerrar)."""
        texto = getattr(self, "texto", None)
        if texto is not None:
            texto.confirmar()

    # ------------------------------------------------------------ marcado

    def _elegir_color(self, nombre) -> None:
        self.marcado.color = nombre
        self._actualizar_herramientas()

    def _marcar(self, indice, tipo, desde, hasta, color):
        """Aplica el marcado en el documento y vuelve a dibujar la página y su miniatura."""
        try:
            cantidad = self.documento.marcar_texto(indice, tipo, desde, hasta, color)
        except ErrorPDF as error:
            self._error(error)
            return None
        if cantidad:
            self.paginas.refrescar(indice)
            self.miniaturas.refrescar(indice)
        return cantidad

    # -------------------------------------------------------------- texto

    def _alternar_negrita(self) -> None:
        self._negrita = not self._negrita
        self._actualizar_barra_texto()
        self._aplicar_estilo_a_seleccion()

    def _alternar_cursiva(self) -> None:
        self._cursiva = not self._cursiva
        self._actualizar_barra_texto()
        self._aplicar_estilo_a_seleccion()

    def _elegir_color_texto(self, rgb) -> None:
        self._color_texto = rgb
        self._actualizar_barra_texto()
        self._aplicar_estilo_a_seleccion()

    def _otro_color_texto(self) -> None:
        _rgb, hexa = colorchooser.askcolor(
            color=self._hex(self._color_texto),
            parent=self.winfo_toplevel(),
            title="Color del texto",
        )
        if hexa:  # None si se cancela
            r, g, b = (int(hexa[i:i + 2], 16) / 255 for i in (1, 3, 5))
            self._elegir_color_texto((r, g, b))

    def _estilo_texto(self) -> EstiloTexto:
        """Lo que está elegido en la barra de Texto."""
        try:
            tamano = float(self._combo_tamano.get().replace(",", "."))
        except ValueError:
            tamano = 14.0
        tamano = min(max(tamano, 4.0), 200.0)
        return EstiloTexto(
            familia=self._menu_fuente.get(),
            negrita=self._negrita,
            cursiva=self._cursiva,
            tamano=tamano,
            color=self._color_texto,
        )

    def _escribir(self, indice, texto, x, y, estilo) -> None:
        """Coloca el texto en el documento y vuelve a dibujar la página y su miniatura."""
        try:
            cambiados = self.documento.escribir_texto(indice, texto, x, y, estilo)
        except ErrorPDF as error:
            self._error(error)
            return
        self.paginas.refrescar(indice)
        self.miniaturas.refrescar(indice)
        if cambiados:
            messagebox.showinfo(
                "TMPDF",
                f"{cambiados} carácter(es) no son compatibles con esta fuente "
                "y se cambiaron por «?».",
                parent=self.winfo_toplevel(),
            )

    # ------------------------------------------------------------- dibujo

    def _crear_barra_dibujo(self) -> None:
        """Opciones de la herramienta Dibujar: qué dibujar, color y grosor."""
        barra = ctk.CTkFrame(self, height=44, corner_radius=8, fg_color=tema.BARRA)
        barra.grid(row=2, column=0, sticky="ew", pady=(0, 10))  # mismo sitio que la barra de texto
        barra.pack_propagate(False)
        barra.grid_remove()
        self._barra_dibujo = barra

        self._tipo_dibujo = "lapiz"
        # Cada tipo recuerda su color RGB y grosor (el marcador empieza amarillo y grueso).
        self._ajustes_dibujo = {t: [COLORES_TRAZO["rojo"], "2"] for t, _ in TIPOS_DIBUJO}
        self._ajustes_dibujo["marcador"] = [COLORES_TRAZO["amarillo"], "12"]
        self._ajustes_dibujo["borrador"] = [COLORES_TRAZO["rojo"], "12"]

        self._botones_dibujo = {}
        self._iconos_dibujo = []
        self._ayudas_dibujo = []
        for tipo, texto in TIPOS_DIBUJO:
            icono = graficos.crear_icono(tipo, 18, graficos.COLOR_ICONO)
            self._iconos_dibujo.append(icono)
            boton = ctk.CTkButton(
                barra,
                text="",
                image=icono,
                command=lambda t=tipo: self._elegir_tipo_dibujo(t),
                width=34,
                **self._estilo_btn(),
            )
            boton.pack(side="left", padx=(6, 0), pady=7)
            self._ayudas_dibujo.append(_Tooltip(boton, texto))
            self._botones_dibujo[tipo] = boton

        ctk.CTkFrame(barra, width=1, fg_color=tema.LINEA).pack(side="left", fill="y", padx=10, pady=8)
        self._marco_colores_trazo = ctk.CTkFrame(barra, fg_color="transparent")
        self._marco_colores_trazo.pack(side="left", fill="y")
        self._botones_color_trazo = {}
        for nombre, rgb in COLORES_TRAZO.items():
            boton = ctk.CTkButton(
                self._marco_colores_trazo,
                text="",
                command=lambda c=rgb: self._elegir_color_trazo(c),
                width=22,
                height=22,
                corner_radius=11,
                border_width=0,
                border_color=tema.ACENTO,
                fg_color=self._hex(rgb),
                hover_color=self._hex(rgb),
            )
            boton.pack(side="left", padx=2, pady=11)
            self._botones_color_trazo[nombre] = boton

        self._boton_otro_color_trazo = ctk.CTkButton(
            barra,
            text="Otro…",
            command=self._otro_color_trazo,
            width=56,
            **self._estilo_btn(),
        )
        self._boton_otro_color_trazo.pack(side="left", padx=(6, 0), pady=7)

        self._etiqueta_grosor = ctk.CTkLabel(
            barra, text="Grosor", text_color=tema.TEXTO_SUAVE, font=ctk.CTkFont(size=13)
        )
        self._etiqueta_grosor.pack(
            side="left", padx=(8, 6)
        )
        self._menu_grosor = ctk.CTkOptionMenu(
            barra,
            values=list(GROSORES),
            command=self._elegir_grosor,
            width=66,
            height=30,
            fg_color=tema.BOTON,
            button_color=tema.BOTON_BORDE,
            button_hover_color=tema.BOTON_BORDE,
            text_color=tema.TEXTO,
            dropdown_fg_color=tema.PANEL,
            dropdown_text_color=tema.TEXTO,
            dropdown_hover_color=tema.BOTON_HOVER,
            font=ctk.CTkFont(size=13),
        )
        self._menu_grosor.pack(side="left", pady=7)

    def _actualizar_barra_dibujo(self) -> None:
        color, grosor = self._ajustes_dibujo[self._tipo_dibujo]
        es_goma = self._tipo_dibujo == "borrador"
        for tipo, boton in self._botones_dibujo.items():
            elegido = tipo == self._tipo_dibujo
            boton.configure(
                fg_color=tema.ACENTO_SUAVE if elegido else tema.BOTON,
                border_color=tema.ACENTO if elegido else tema.BOTON_BORDE,
            )
        if es_goma:
            self._marco_colores_trazo.pack_forget()
            self._boton_otro_color_trazo.pack_forget()
        elif not self._marco_colores_trazo.winfo_ismapped():
            self._marco_colores_trazo.pack(side="left", fill="y", before=self._etiqueta_grosor)
            self._boton_otro_color_trazo.pack(
                side="left", padx=(6, 0), pady=7, before=self._etiqueta_grosor
            )
        elif not self._boton_otro_color_trazo.winfo_ismapped():
            self._boton_otro_color_trazo.pack(
                side="left", padx=(6, 0), pady=7, before=self._etiqueta_grosor
            )
        for nombre, boton in self._botones_color_trazo.items():
            seleccionado = self._hex(COLORES_TRAZO[nombre]) == self._hex(color)
            boton.configure(border_width=3 if seleccionado else 0)
        es_color_de_paleta = any(
            self._hex(rgb) == self._hex(color) for rgb in COLORES_TRAZO.values()
        )
        self._boton_otro_color_trazo.configure(
            border_color=tema.ACENTO if not es_color_de_paleta else tema.BOTON_BORDE,
            border_width=2 if not es_color_de_paleta else 1,
        )
        self._etiqueta_grosor.configure(text="Tamaño" if es_goma else "Grosor")
        self._menu_grosor.set(grosor)

    def _elegir_tipo_dibujo(self, tipo) -> None:
        self._tipo_dibujo = self.dibujo.tipo = tipo
        self._actualizar_barra_dibujo()
        self.paginas.focus_set()

    def _elegir_color_trazo(self, rgb) -> None:
        self._ajustes_dibujo[self._tipo_dibujo][0] = tuple(rgb)
        self._actualizar_barra_dibujo()

    def _otro_color_trazo(self) -> None:
        color = self._ajustes_dibujo[self._tipo_dibujo][0]
        _rgb, hexa = colorchooser.askcolor(
            color=self._hex(color),
            parent=self.winfo_toplevel(),
            title="Color del dibujo",
        )
        if hexa:
            rgb = tuple(int(hexa[i:i + 2], 16) / 255 for i in (1, 3, 5))
            self._elegir_color_trazo(rgb)

    def _elegir_grosor(self, valor) -> None:
        self._ajustes_dibujo[self._tipo_dibujo][1] = valor
        self.paginas.focus_set()

    def _estilo_trazo(self) -> EstiloTrazo:
        color, grosor = self._ajustes_dibujo[self._tipo_dibujo]
        return EstiloTrazo(color=color, grosor=float(grosor))

    def _dibujar(self, indice, tipo, puntos, estilo) -> None:
        """Coloca el dibujo en el documento y vuelve a dibujar la página y su miniatura."""
        try:
            self.documento.dibujar(indice, tipo, puntos, estilo)
        except ErrorPDF as error:
            self._error(error)
            return
        self._refrescar_pagina(indice)

    def _buscar_dibujos(self, indice, x, y, radio):
        try:
            return self.documento.dibujos_en(indice, x, y, radio)
        except ErrorPDF:
            return []

    def _borrar_dibujos(self, pares) -> None:
        """Borra todos los dibujos tocados por un gesto y refresca las páginas afectadas."""
        indices = {indice for indice, _xref in pares}
        try:
            self.documento.borrar_dibujos(pares)
        except ErrorPDF as error:
            self._error(error)
            return
        for indice in indices:
            self._refrescar_pagina(indice)
        self.actualizar_historial()

    # ---------------------------------------------------------- imagen

    def _pedir_imagen(self) -> bool:
        """Abre el cuadro para elegir una imagen. True si quedó lista para colocar."""
        ruta = filedialog.askopenfilename(
            parent=self.winfo_toplevel(),
            title="Elegir imagen",
            filetypes=[("Imágenes", "*.png *.jpg *.jpeg *.bmp")],
        )
        if not ruta:
            return False
        try:
            self._imagen_elegida = cargar_imagen(ruta)
        except Exception:
            messagebox.showerror(
                "TMPDF", "No se pudo abrir esa imagen.", parent=self.winfo_toplevel()
            )
            return False
        return True

    def _colocar(self, indice, rect) -> None:
        """Pone la imagen donde marcó el usuario."""
        try:
            objeto = self.documento.insertar_imagen(indice, self._imagen_elegida, rect)
        except ErrorPDF as error:
            self._error(error)
            return
        self._refrescar_pagina(indice)
        if objeto is not None:  # la imagen queda seleccionada, lista para moverla
            self._elegir_herramienta("seleccion")
            self.seleccion.seleccionar(indice, objeto)

    # ---------------------------------------------------------- selección

    def _error(self, error) -> None:
        """Muestra el error. Si un cambio falló, el PDF se restauró: se vuelven a dibujar las páginas."""
        messagebox.showerror("TMPDF", str(error), parent=self.winfo_toplevel())
        self._recargar_paginas()

    def _avisar_error(self, error) -> None:
        mensaje = str(error) if isinstance(error, ErrorPDF) else "No se pudo copiar el texto al portapapeles."
        messagebox.showerror("TMPDF", mensaje, parent=self.winfo_toplevel())

    def _abrir_enlace(self, enlace) -> None:
        tipo, destino = enlace[4], enlace[5]
        if tipo == "pagina":
            self.ir_a_pagina(destino)
            return
        try:
            abierto = webbrowser.open(destino)
        except Exception:
            abierto = False
        if not abierto:
            messagebox.showerror(
                "TMPDF", "No se pudo abrir el enlace en el navegador.", parent=self.winfo_toplevel()
            )

    def _redibujar_todo(self) -> None:
        self.lectura.invalidar()
        self.paginas.refrescar_todo()
        self.miniaturas.refrescar_todo()

    # ------------------------------------------------------------ páginas

    def _recargar_paginas(self, elegidas=()) -> None:
        """Vuelve a leer cuántas páginas hay y su tamaño, y redibuja las dos columnas."""
        arriba = self.paginas.ancla()[0]
        mini_y = self.miniaturas.yview()[0]

        self._total = self.documento.total_paginas
        self.marcado.invalidar()  # las páginas pudieron cambiar de orden o de giro
        self.lectura.invalidar()
        self._tam_pts = [self.documento.tamano_pagina(i) for i in range(self._total)]
        self._etiqueta_total.configure(text=f"/ {self._total}")

        self.miniaturas.seleccion = {i for i in elegidas if i < self._total}
        self.miniaturas.actual = min(self.miniaturas.actual, self._total - 1)
        self.miniaturas.definir_tamanos(self._tams_miniaturas())
        self.miniaturas.yview_moveto(mini_y)
        self.miniaturas.terminar_cambio()

        self.paginas.definir_tamanos(self._tams_principal())
        self.paginas.mover_a_y(self.paginas.y_pagina(min(arriba, self._total - 1)) - MARGEN)
        self.paginas.terminar_cambio()
        if self._ajuste:
            self._ajustar_ancho()
        self._actualizar_indicadores()
        if self._en_organizador:
            self.organizador.recargar(min(elegidas) if elegidas else None)

    def _antes_de_cambiar_paginas(self) -> None:
        self.confirmar_texto_pendiente()
        self.dibujo.cancelar()
        self.insertar.cancelar()
        self.seleccion.deseleccionar()

    def rotar_seleccion(self) -> None:
        """Botón Rotar de la barra lateral: las páginas elegidas, o la que se está viendo."""
        if self._en_organizador:
            elegida = self.organizador.seleccionada()
            if elegida is None:
                messagebox.showinfo(
                    "TMPDF",
                    "Haz clic en una página para elegirla, o usa el botón de girar de cada hoja.",
                    parent=self.winfo_toplevel(),
                )
                return
            self._rotar_paginas([elegida], 90)
            return
        indices = self.seleccion_paginas.seleccionadas() or [self.paginas.pagina_actual()]
        self._rotar_paginas(indices, 90)

    def _rotar_paginas(self, indices, grados) -> None:
        self._antes_de_cambiar_paginas()
        try:
            self.documento.rotar_paginas(indices, grados)
        except ErrorPDF as error:
            self._error(error)
            return
        self._recargar_paginas(indices)

    def _eliminar_paginas(self, indices) -> None:
        self._antes_de_cambiar_paginas()
        if len(indices) >= self._total:
            messagebox.showinfo(
                "TMPDF", "No puedes eliminar todas las páginas.", parent=self.winfo_toplevel()
            )
            return
        cuantas = "esta página" if len(indices) == 1 else f"estas {len(indices)} páginas"
        if not messagebox.askyesno(
            "TMPDF",
            f"¿Eliminar {cuantas}?\nPuedes recuperarlas con Deshacer.",
            parent=self.winfo_toplevel(),
        ):
            return
        try:
            self.documento.eliminar_paginas(indices)
        except ErrorPDF as error:
            self._error(error)
            return
        self._recargar_paginas()

    def _mover_paginas(self, indices, hueco) -> None:
        self._antes_de_cambiar_paginas()
        try:
            nuevas = self.documento.mover_paginas(indices, hueco)
        except ErrorPDF as error:
            self._error(error)
            return
        if nuevas:
            self._recargar_paginas(nuevas)

    def _agregar_pagina_en_blanco(self, hueco) -> None:
        """Agrega una página en blanco en el hueco (0 = antes de la primera, total = al final)."""
        self._antes_de_cambiar_paginas()
        try:
            indice = self.documento.agregar_pagina_en_blanco(hueco)
        except ErrorPDF as error:
            self._error(error)
            return
        self._recargar_paginas([indice])

    # ------------------------------------------------------------ organizador

    def alternar_organizador(self) -> None:
        """Botón de la barra: entra a la pestaña de organizar páginas o vuelve al visor."""
        if self._en_organizador:
            self._volver_al_visor()
        else:
            self._abrir_organizador()

    def _abrir_organizador(self) -> None:
        self._antes_de_cambiar_paginas()  # coloca un texto a medias y suelta herramientas
        self._desactivar_herramienta()
        if self.organizador is None:
            self.organizador = OrganizadorPaginas(
                self,
                self.documento,
                self._volver_al_visor,
                self._rotar_paginas,
                self._eliminar_paginas,
                self._mover_paginas,
                self._agregar_pagina_en_blanco,
            )
        self._barra_herramientas.grid_remove()
        self._cuerpo.grid_remove()
        self.organizador.grid(row=1, column=0, rowspan=3, sticky="nsew")
        self._en_organizador = True
        if self.al_cambiar_organizador:
            self.al_cambiar_organizador(True)
        self.update_idletasks()
        self.organizador.recargar(self.paginas.pagina_actual())  # resalta la página que se veía
        self.organizador.enfocar()

    def _volver_al_visor(self) -> None:
        if not self._en_organizador:
            return
        indice = self.organizador.seleccionada()
        self.organizador.grid_remove()
        self._barra_herramientas.grid()
        self._cuerpo.grid()
        self._en_organizador = False
        if self.al_cambiar_organizador:
            self.al_cambiar_organizador(False)
        self._actualizar_herramientas()
        self.update_idletasks()
        if indice is not None:
            self.ir_a_pagina(indice)  # el visor se queda en la página que se resaltó
        self.paginas.focus_set()

    def _extraer_paginas(self, indices) -> None:
        self.confirmar_texto_pendiente()
        base = os.path.splitext(self.documento.nombre)[0]
        ruta = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(),
            title="Extraer páginas",
            defaultextension=".pdf",
            initialdir=os.path.dirname(self.documento.ruta),
            initialfile=f"{base}_extraido.pdf",
            filetypes=[("Archivos PDF", "*.pdf")],
        )
        if not ruta:
            return
        try:
            self.documento.extraer_paginas(indices, ruta)
        except ErrorPDF as error:
            messagebox.showerror("TMPDF", str(error), parent=self.winfo_toplevel())
            return
        messagebox.showinfo(
            "TMPDF",
            f"Se guardaron {len(indices)} página(s) en:\n{ruta}",
            parent=self.winfo_toplevel(),
        )

    # ------------------------------------------------------ deshacer y rehacer

    def deshacer(self) -> None:
        self._recorrer_historial(self.documento.deshacer)

    def rehacer(self) -> None:
        self._recorrer_historial(self.documento.rehacer)

    def _recorrer_historial(self, operacion) -> None:
        self.confirmar_texto_pendiente()  # un texto a medio escribir se coloca primero
        try:
            operacion()
        except ErrorPDF as error:
            self._error(error)
            return
        self.seleccion.deseleccionar()  # el objeto seleccionado puede haber desaparecido
        afectadas = self.documento.paginas_afectadas
        if (
            afectadas is not None  # solo cambiaron anotaciones, no la estructura
            and not self._en_organizador
            and self.documento.total_paginas == self._total
        ):
            # Camino rápido: se redibujan solo las páginas que cambiaron, no todas.
            for indice in afectadas:
                if indice < self._total:
                    self._refrescar_pagina(indice)
        else:
            self._recargar_paginas()  # deshacer puede cambiar cuántas páginas hay y su orden
        self.actualizar_historial()

    def actualizar_historial(self) -> None:
        """Activa o apaga los botones Deshacer y Rehacer según lo que se pueda hacer."""
        estados = {
            "deshacer": self.documento.puede_deshacer,
            "rehacer": self.documento.puede_rehacer,
        }
        for clave, activo in estados.items():
            normal, apagado = self._iconos_historial[clave]
            self._botones_historial[clave].configure(
                state="normal" if activo else "disabled",
                image=normal if activo else apagado,
            )

    def _refrescar_pagina(self, indice) -> None:
        self.lectura.invalidar()
        self.paginas.refrescar(indice)
        self.miniaturas.refrescar(indice)

    def _buscar_objeto(self, indice, x, y):
        """Qué objeto hay en el punto (x, y) en puntos de la página (None si no hay)."""
        try:
            return self.documento.objeto_en(indice, x, y)
        except ErrorPDF:
            return None

    def _mover_objeto(self, indice, objeto, dx, dy):
        try:
            nuevo = self.documento.mover_objeto(indice, objeto, dx, dy)
        except ErrorPDF as error:
            self._error(error)
            return None
        self._refrescar_pagina(indice)
        return nuevo

    def _redimensionar_objeto(self, indice, objeto, rect):
        try:
            nuevo = self.documento.redimensionar_objeto(indice, objeto, rect)
        except ErrorPDF as error:
            self._error(error)
            return None
        self._refrescar_pagina(indice)
        return nuevo

    def _rotar_imagen(self, indice, objeto):
        try:
            nuevo = self.documento.rotar_imagen(indice, objeto)
        except ErrorPDF as error:
            self._error(error)
            return None
        self._refrescar_pagina(indice)
        return nuevo

    def _borrar_objeto(self, indice, objeto) -> bool:
        try:
            self.documento.borrar_objeto(indice, objeto)
        except ErrorPDF as error:
            self._error(error)
            return False
        self._refrescar_pagina(indice)
        return True

    def _editar_objeto(self, indice, objeto) -> None:
        """Doble clic en un texto: abre la cajita para cambiar lo escrito."""
        try:
            texto, estilo = self.documento.leer_texto_objeto(indice, objeto)
        except ErrorPDF as error:
            self._error(error)
            return
        self.texto.editar(
            indice,
            objeto.rect[0],
            objeto.rect[1],
            texto,
            estilo,
            lambda nuevo: self._reemplazar_objeto(indice, objeto, nuevo, None),
        )

    def _reemplazar_objeto(self, indice, objeto, texto, estilo) -> None:
        """Cambia el texto y/o el estilo de un objeto de texto (None = dejarlo igual)."""
        try:
            nuevo, cambiados = self.documento.editar_texto_objeto(indice, objeto, texto, estilo)
        except ErrorPDF as error:
            self._error(error)
            self.seleccion.redibujar()
            return
        self._refrescar_pagina(indice)
        self.seleccion.seleccionar(indice, nuevo)  # el objeto nuevo reemplaza al anterior
        if cambiados:
            messagebox.showinfo(
                "TMPDF",
                f"{cambiados} carácter(es) no son compatibles con esta fuente "
                "y se cambiaron por «?».",
                parent=self.winfo_toplevel(),
            )

    def _aplicar_estilo_a_seleccion(self) -> None:
        """Si hay un texto seleccionado, le aplica lo que está elegido en la barra de Texto."""
        if not self.seleccion.activa or not self._seleccion_es_texto():
            return
        self._reemplazar_objeto(
            self.seleccion.indice, self.seleccion.objeto, None, self._estilo_texto()
        )

    def _al_cambiar_seleccion(self) -> None:
        """Se eligió (o se soltó) un objeto: la barra de Texto muestra el estilo de ese texto."""
        if self._seleccion_es_texto():
            try:
                _texto, estilo = self.documento.leer_texto_objeto(
                    self.seleccion.indice, self.seleccion.objeto
                )
            except ErrorPDF:
                estilo = None
            if estilo is not None:
                self._menu_fuente.set(estilo.familia)
                self._combo_tamano.set(f"{estilo.tamano:g}")
                self._negrita = estilo.negrita
                self._cursiva = estilo.cursiva
                self._color_texto = estilo.color
        self._actualizar_herramientas()

    # ---------------------------------------------------------- renderizado

    def _imagen(self, indice, escala, ancho, alto, clip=None) -> Image.Image:
        try:
            clip_pts = None
            if clip is not None:
                clip_pts = tuple(v / escala for v in clip)
            return self.documento.renderizar(indice, escala, clip=clip_pts)
        except Exception:
            dimensiones = (clip[2] - clip[0], clip[3] - clip[1]) if clip else (ancho, alto)
            return Image.new("RGB", dimensiones, "white")

    def _renderizar_pagina(self, indice, ancho, alto, clip=None):
        # El zoom se captura en el trabajo mediante la escala actual al encolarlo.
        return self._imagen(indice, self.zoom * PX_POR_PUNTO, ancho, alto, clip)

    def _renderizar_miniatura(self, indice, ancho, alto, clip=None):
        return self._imagen(indice, ancho / self._tam_pts[indice][0], ancho, alto)

    def _tams_principal(self):
        escala = self.zoom * PX_POR_PUNTO
        return [(max(1, round(w * escala)), max(1, round(h * escala))) for w, h in self._tam_pts]

    def _tams_miniaturas(self):
        return [
            (ANCHO_MINIATURA, max(1, round(ANCHO_MINIATURA * h / w))) for w, h in self._tam_pts
        ]

    # ----------------------------------------------------------------- zoom

    def _zoom_ajustado(self) -> float:
        ancho_util = self.paginas.winfo_width() - 2 * MARGEN - 2
        mayor = max(w for w, _ in self._tam_pts)
        return ancho_util / (mayor * PX_POR_PUNTO)

    def _ajustar_ancho(self) -> None:
        self._aplicar_zoom(self._zoom_ajustado(), ajuste=True)

    def _paso_zoom(self, direccion) -> None:
        if direccion > 0:
            siguientes = [p for p in PASOS_ZOOM if p > self.zoom + 0.005]
            self._aplicar_zoom(siguientes[0] if siguientes else ZOOM_MAX)
        else:
            anteriores = [p for p in PASOS_ZOOM if p < self.zoom - 0.005]
            self._aplicar_zoom(anteriores[-1] if anteriores else ZOOM_MIN)

    def _aplicar_zoom(self, nuevo, ajuste=False) -> None:
        self.confirmar_texto_pendiente()  # la cajita de texto no sobrevive al cambio de zoom
        self.dibujo.cancelar()  # un trazo a medias quedaría mal ubicado
        self.insertar.cancelar()
        nuevo = min(max(nuevo, ZOOM_MIN), ZOOM_MAX)
        self._ajuste = ajuste
        if self._listo and abs(nuevo - self.zoom) < 1e-4:
            self._actualizar_indicadores()
            return

        pagina, fraccion = self.paginas.ancla()
        self.zoom = nuevo
        self.paginas._zoom_actual = nuevo
        self.paginas.definir_tamanos(self._tams_principal(), preservar_cache=True)
        self.paginas.restaurar_ancla(pagina, fraccion)
        self.paginas.centrar_horizontal()
        self.paginas.terminar_cambio()
        self._programar_redibujado_superposiciones()
        self._actualizar_indicadores()

    def _programar_redibujado_superposiciones(self) -> None:
        """Agrupa la actualización de selección y lectura en un único ciclo Tk."""
        if self._redibujado_pendiente:
            return
        self._redibujado_pendiente = True

        def actualizar():
            self._redibujado_pendiente = False
            if not self.winfo_exists():
                return
            self.seleccion.redibujar()
            self.lectura.redibujar()

        self.after_idle(actualizar)

    def _al_redimensionar(self) -> None:
        if self.paginas.winfo_width() < 60:
            return
        self._programar_redibujado_superposiciones()
        if not self._listo:
            self._listo = True
            ajustado = self._zoom_ajustado()
            self._aplicar_zoom(
                min(ajustado, ZOOM_INICIAL_MAX), ajuste=ajustado <= ZOOM_INICIAL_MAX
            )
        elif self._ajuste:
            previo = self._trabajos.pop("ajuste", None)
            if previo:
                try:
                    self.after_cancel(previo)
                except tk.TclError:
                    pass
            # Espera a que termine el gesto completo de redimensionamiento.
            self._trabajos["ajuste"] = self.after(240, self._ajustar_ancho)

    # ------------------------------------------------------------ páginas

    def ir_a_pagina(self, indice) -> None:
        indice = min(max(indice, 0), self._total - 1)
        self.paginas.mover_a_y(self.paginas.y_pagina(indice) - MARGEN)
        self._actualizar_indicadores()

    def _ir_a_pagina_escrita(self, _evento=None) -> None:
        try:
            destino = int(self._entrada_pagina.get()) - 1
        except ValueError:
            destino = self.paginas.pagina_actual()
        self.ir_a_pagina(destino)
        self.paginas.focus_set()

    def _cambiar_edicion(self, editando) -> None:
        self._editando_pagina = editando
        if not editando:
            self._actualizar_indicadores()

    def _actualizar_indicadores(self) -> None:
        pagina = self.paginas.pagina_actual()
        if not self._editando_pagina:
            self._entrada_pagina.delete(0, "end")
            self._entrada_pagina.insert(0, str(pagina + 1))
        self._etiqueta_zoom.configure(text=f"{round(self.zoom * 100)} %")
        self.miniaturas.marcar(pagina)
        self.miniaturas.asegurar_visible(pagina)

    # ------------------------------------------------------------- cierre

    def destroy(self) -> None:
        for trabajo in self._trabajos.values():
            try:
                self.after_cancel(trabajo)
            except Exception:
                pass
        self._trabajos.clear()
        for lienzo in (getattr(self, "paginas", None), getattr(self, "miniaturas", None)):
            if lienzo is not None:
                try:
                    lienzo.destroy()
                except tk.TclError:
                    pass
        super().destroy()
