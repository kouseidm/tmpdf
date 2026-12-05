"""Archivos en disco: escritura segura, tiempo relativo y «mostrar en el explorador».

No importa nada de ui/. Lo usan el guardado del documento, la unión de PDF
y la lista de archivos recientes de la pantalla de inicio.
"""
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime

from core.errores import ErrorPDF


def escribir_seguro(datos: bytes, destino: str) -> None:
    """Escribe un temporal completo y solo después reemplaza a `destino`.

    Si algo falla, el archivo que ya existía en `destino` queda intacto.
    """
    destino = os.path.abspath(destino)
    temporal = None
    try:
        descriptor, temporal = tempfile.mkstemp(
            prefix=".tmpdf_", suffix=".tmp", dir=os.path.dirname(destino)
        )
        with os.fdopen(descriptor, "wb") as archivo:
            archivo.write(datos)
            archivo.flush()
            os.fsync(archivo.fileno())
        _reemplazar(temporal, destino)
        temporal = None
    except OSError as error:
        raise ErrorPDF(
            "No se pudo guardar el archivo. Revisa que tengas permiso en esa carpeta "
            "y que el PDF no esté abierto en otro programa."
        ) from error
    finally:
        if temporal and os.path.exists(temporal):
            try:
                os.remove(temporal)
            except OSError:
                pass


def _reemplazar(origen: str, destino: str) -> None:
    """os.replace con reintentos: OneDrive o el antivirus a veces bloquean el archivo un instante."""
    for intento in range(5):
        try:
            os.replace(origen, destino)
            return
        except PermissionError:
            if intento == 4:
                raise
            time.sleep(0.25)


MESES = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")


def texto_tiempo(fecha_iso: str, ahora: datetime | None = None) -> str:
    """Tiempo transcurrido desde `fecha_iso`: "Hace 2 horas", "Ayer", "Hace 3 días"...

    Pasadas unas 4 semanas devuelve la fecha ("12 nov 2026"). Si la fecha no es
    válida devuelve "" (sin errores).
    """
    try:
        antes = datetime.fromisoformat(fecha_iso)
    except (ValueError, TypeError):
        return ""
    ahora = ahora or datetime.now()
    if antes.tzinfo is not None:  # por si alguna vez se guardó con zona horaria
        antes = antes.replace(tzinfo=None)

    segundos = (ahora - antes).total_seconds()
    if segundos < 60:  # también cubre relojes cambiados hacia atrás
        return "Hace un momento"
    if segundos < 3600:
        minutos = int(segundos // 60)
        return f"Hace {minutos} min"
    if segundos < 86400:
        horas = int(segundos // 3600)
        return "Hace 1 hora" if horas == 1 else f"Hace {horas} horas"

    dias = (ahora.date() - antes.date()).days
    if dias <= 1:
        return "Ayer"
    if dias < 7:
        return f"Hace {dias} días"
    if dias < 14:
        return "Hace 1 semana"
    if dias < 28:
        return f"Hace {dias // 7} semanas"
    dia = antes.date()
    return f"{dia.day} {MESES[dia.month - 1]} {dia.year}"


def mostrar_en_explorador(ruta: str) -> None:
    """Abre el explorador de archivos con `ruta` seleccionada (o su carpeta).

    Lanza OSError si ni el archivo ni su carpeta existen.
    """
    ruta = os.path.normpath(os.path.abspath(ruta))
    existe = os.path.exists(ruta)
    carpeta = ruta if os.path.isdir(ruta) else os.path.dirname(ruta)
    if not existe and not os.path.isdir(carpeta):
        raise OSError("La carpeta del archivo ya no existe.")

    if sys.platform == "win32":
        if existe:
            subprocess.Popen(f'explorer /select,"{ruta}"')  # resalta el archivo
        else:
            os.startfile(carpeta)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", ruta] if existe else ["open", carpeta])
    else:
        subprocess.Popen(["xdg-open", carpeta])
