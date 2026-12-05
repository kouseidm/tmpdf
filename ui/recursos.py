"""Rutas a los archivos de assets/ (funciona en desarrollo y dentro del .exe)."""

import os
import sys


def ruta_recurso(*partes: str) -> str:
    """Devuelve la ruta absoluta de un archivo dentro del proyecto.

    Con PyInstaller los archivos se descomprimen en sys._MEIPASS;
    en desarrollo se usa la carpeta raíz del proyecto.
    """
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    else:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, *partes)
