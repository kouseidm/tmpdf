"""Scroll con rueda del mouse y gesto de 2 dedos del touchpad (Windows).

Por qué existe este módulo
--------------------------
* Tk 9.0 (el que trae Python 3.15) ya NO envía <MouseWheel> para el gesto de
  dos dedos del touchpad: envía <TouchpadScroll>. Si solo se escucha
  <MouseWheel>, el touchpad "no hace nada".
* En Windows, Tk entrega la rueda al widget con el FOCO y no al que está bajo
  el puntero.

Este módulo captura ambos eventos a nivel de toda la aplicación y mueve el
primer lienzo (Canvas) desplazable que haya bajo el puntero.

Uso (una sola vez, en main.py):
    from ui.rueda import instalar
    instalar(app)
"""
import tkinter as tk

# Cuántos píxeles se mueve el contenido por cada unidad del gesto del touchpad.
# Súbelo si lo sientes lento, bájalo si lo sientes muy rápido.
FACTOR_TOUCHPAD = 1.5


def _desempaquetar(valor: int) -> tuple[int, int]:
    """%D de <TouchpadScroll> trae dos enteros de 16 bits: X (alto) e Y (bajo)."""
    dx = (valor >> 16) & 0xFFFF
    dy = valor & 0xFFFF
    if dx >= 0x8000:
        dx -= 0x10000
    if dy >= 0x8000:
        dy -= 0x10000
    return dx, dy


def _desplazar_pixeles(lienzo: tk.Canvas, dx: float, dy: float) -> bool:
    """Mueve un Canvas en píxeles. Devuelve False si no es desplazable."""
    try:
        region = lienzo.tk.splitlist(lienzo.cget("scrollregion"))
        if len(region) != 4:
            return False  # lienzo decorativo (botones, etc.), no desplazable
        x0, y0, x1, y1 = (float(v) for v in region)
        if dy and y1 - y0 > 0:
            lienzo.yview_moveto((lienzo.canvasy(0) - dy * FACTOR_TOUCHPAD - y0) / (y1 - y0))
        if dx and x1 - x0 > 0:
            lienzo.xview_moveto((lienzo.canvasx(0) - dx * FACTOR_TOUCHPAD - x0) / (x1 - x0))
        return True
    except (tk.TclError, ValueError):
        return False


def _widget_bajo_puntero(raiz: tk.Misc, evento):
    try:
        return raiz.winfo_containing(evento.x_root, evento.y_root)
    except Exception:  # menús emergentes de customtkinter, ventanas cerrándose...
        return None


def instalar(raiz: tk.Misc) -> None:
    def _al_rueda(evento):
        # Rueda del mouse: se la entregamos al widget que tenga un método `_rueda`.
        widget = _widget_bajo_puntero(raiz, evento)
        while widget is not None:
            manejador = getattr(widget, "_rueda", None)
            if callable(manejador):
                return manejador(evento)
            widget = getattr(widget, "master", None)
        return None

    def _al_touchpad(evento):
        # Gesto de 2 dedos (Tk 9): movimiento en píxeles del lienzo bajo el puntero.
        try:
            dx, dy = _desempaquetar(int(evento.delta))
        except (TypeError, ValueError):
            return None
        widget = _widget_bajo_puntero(raiz, evento)
        while widget is not None:
            manejador = getattr(widget, "_touchpad", None)
            if callable(manejador):
                manejador(dx, dy, evento)
                return "break"
            if isinstance(widget, tk.Canvas) and _desplazar_pixeles(widget, dx, dy):
                return "break"
            widget = getattr(widget, "master", None)
        return None

    raiz.bind_all("<MouseWheel>", _al_rueda, add="+")
    try:
        raiz.bind_all("<TouchpadScroll>", _al_touchpad, add="+")
    except tk.TclError:
        pass  # Tk 8.6 no tiene este evento: el touchpad llega como <MouseWheel>
