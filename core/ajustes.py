"""Ajustes del usuario: modo claro / oscuro y archivos recientes.

No importa nada de ui/. Se guardan en un archivo JSON dentro de la carpeta
de datos del usuario (en Windows: %APPDATA%\\TmPDF\\ajustes.json), así que
funcionan igual dentro del .exe.

Regla importante: cada cambio lee el JSON completo, modifica SOLO su clave
y vuelve a guardar. Así "modo" y "recientes" no se pisan entre sí.
"""
import json
import os
import tempfile
from datetime import datetime

MODOS = ("light", "dark")
MAX_RECIENTES = 10  # cuántos archivos recientes se recuerdan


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


def _escribir(datos: dict) -> None:
    """Guarda `datos` completos con guardado seguro. Lanza OSError si no se puede."""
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


def _guardar_clave(clave: str, valor) -> None:
    """Lee todo el JSON, cambia solo `clave` y lo guarda."""
    datos = _leer()
    datos[clave] = valor
    _escribir(datos)


# ---------------------------------------------------------------- modo

def leer_modo() -> str:
    """Devuelve "light" u "dark" (por defecto "light")."""
    modo = _leer().get("modo")
    return modo if modo in MODOS else "light"


def guardar_modo(modo: str) -> None:
    """Guarda el modo elegido. Lanza OSError si no se puede escribir."""
    if modo not in MODOS:
        raise ValueError(f"Modo no válido: {modo}")
    _guardar_clave("modo", modo)


# ------------------------------------------------------------ recientes

def _clave_ruta(ruta: str) -> str:
    """Forma para comparar rutas en Windows (sin distinguir mayúsculas)."""
    return os.path.normcase(os.path.abspath(ruta))


def leer_recientes() -> list[dict]:
    """Devuelve los PDF recientes, el más nuevo primero.

    Cada elemento es {"ruta": str, "fecha": str ISO}. Si el JSON está dañado o la
    clave no tiene el formato esperado, devuelve una lista vacía (sin errores).
    """
    crudo = _leer().get("recientes")
    if not isinstance(crudo, list):
        return []
    lista = []
    vistas = set()
    for elemento in crudo:
        if not isinstance(elemento, dict):
            continue
        ruta = elemento.get("ruta")
        if not isinstance(ruta, str) or not ruta.strip():
            continue
        clave = _clave_ruta(ruta)
        if clave in vistas:  # sin duplicados
            continue
        vistas.add(clave)
        fecha = elemento.get("fecha")
        lista.append({"ruta": ruta, "fecha": fecha if isinstance(fecha, str) else ""})
    return lista[:MAX_RECIENTES]


def _guardar_recientes(lista: list[dict]) -> None:
    """Guarda la lista. Si no se puede escribir, la app sigue sin recordar (sin error)."""
    try:
        _guardar_clave("recientes", lista)
    except OSError:
        pass


def agregar_reciente(ruta: str) -> None:
    """Pone `ruta` de primera en la lista (sin duplicados, máximo MAX_RECIENTES)."""
    try:
        ruta = os.path.abspath(ruta)
    except (OSError, ValueError):
        return
    clave = _clave_ruta(ruta)
    lista = [r for r in leer_recientes() if _clave_ruta(r["ruta"]) != clave]
    lista.insert(0, {"ruta": ruta, "fecha": datetime.now().isoformat(timespec="seconds")})
    _guardar_recientes(lista[:MAX_RECIENTES])


def quitar_reciente(ruta: str) -> None:
    """Quita `ruta` de la lista (si estaba)."""
    clave = _clave_ruta(ruta)
    lista = leer_recientes()
    nueva = [r for r in lista if _clave_ruta(r["ruta"]) != clave]
    if len(nueva) != len(lista):
        _guardar_recientes(nueva)


def borrar_recientes() -> None:
    """Vacía toda la lista de recientes."""
    _guardar_recientes([])
