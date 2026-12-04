"""Escritura segura de archivos en disco.

No importa nada de ui/. Lo usan el guardado del documento y la unión de PDF.
"""
import os
import tempfile
import time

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
