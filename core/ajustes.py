"""Ajustes del usuario (por ahora solo el modo claro / oscuro).

No importa nada de ui/. Se guardan en un archivo JSON dentro de la carpeta
de datos del usuario (en Windows: %APPDATA%\\TmPDF\\ajustes.json), así que
funcionan igual dentro del .exe.
"""
import json
import os
import tempfile

MODOS = ("light", "dark")


def _ruta() -> str:
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "TmPDF", "ajustes.json")


def _leer() -> dict:
    try:
        with open(_ruta(), "r", encoding="utf-8") as archivo:
            datos = json.load(archivo)
        return datos if isinstance(datos, dict) else {}
    except Exception:
        return {}  # sin archivo o dañado: se usan los valores por defecto


def leer_modo() -> str:
    """Devuelve "light" u "dark" (por defecto "light")."""
    modo = _leer().get("modo")
    return modo if modo in MODOS else "light"


def guardar_modo(modo: str) -> None:
    """Guarda el modo elegido. Lanza OSError si no se puede escribir."""
    if modo not in MODOS:
        raise ValueError(f"Modo no válido: {modo}")
    datos = _leer()
    datos["modo"] = modo
    ruta = _ruta()
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    # guardado seguro: archivo temporal y luego reemplazar
    descriptor, temporal = tempfile.mkstemp(dir=os.path.dirname(ruta), suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as archivo:
            json.dump(datos, archivo, indent=2)
        os.replace(temporal, ruta)
    except Exception:
        try:
            os.remove(temporal)
        except OSError:
            pass
        raise
