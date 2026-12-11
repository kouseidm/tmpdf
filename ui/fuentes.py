"""Configuración común de tipografías de la interfaz."""
import tkinter as tk
import tkinter.font as tkfont

FAMILIA = "Segoe UI"


def preparar_customtkinter() -> None:
    """Hace que CTkFont use la familia elegida cuando no se especifica otra."""
    import customtkinter as ctk

    ctk.ThemeManager.theme["CTkFont"]["family"] = FAMILIA


def aplicar_fuentes_tk(raiz) -> None:
    """Actualiza las fuentes con nombre de Tk usadas por controles nativos."""
    nombres = (
        "TkDefaultFont",
        "TkTextFont",
        "TkFixedFont",
        "TkMenuFont",
        "TkHeadingFont",
        "TkCaptionFont",
        "TkSmallCaptionFont",
        "TkIconFont",
        "TkTooltipFont",
    )
    for nombre in nombres:
        try:
            tkfont.nametofont(nombre, root=raiz).configure(family=FAMILIA)
        except tk.TclError:
            # Algunos nombres no están definidos en todas las versiones de Tk.
            continue
