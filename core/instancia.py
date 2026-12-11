"""Coordinación de instancia única para abrir archivos en la ventana ya abierta.

Cuando el usuario abre otro PDF desde el Explorador de Windows ("Abrir con..."),
el segundo proceso envía la ruta a la instancia activa por un socket local
autenticado y se cierra sin crear una segunda ventana.
"""
import hmac
import json
import os
import queue
import secrets
import socket
import tempfile
import threading


def ruta_estado_instancia() -> str:
    """Ruta del archivo temporal donde se anuncia la instancia activa."""
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "TmPDF", "instancia.json")


def _leer_estado(ruta_estado: str) -> dict | None:
    try:
        with open(ruta_estado, "r", encoding="utf-8") as archivo:
            datos = json.load(archivo)
        if not isinstance(datos, dict):
            return None
        puerto = datos.get("puerto")
        token = datos.get("token")
        if isinstance(puerto, int) and 0 < puerto < 65536 and isinstance(token, str) and token:
            return datos
    except Exception:
        pass
    return None


def _escribir_estado(ruta_estado: str, datos: dict) -> None:
    os.makedirs(os.path.dirname(ruta_estado), exist_ok=True)
    descriptor, temporal = tempfile.mkstemp(dir=os.path.dirname(ruta_estado), suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as archivo:
            json.dump(datos, archivo)
        os.replace(temporal, ruta_estado)
    except Exception:
        try:
            os.remove(temporal)
        except OSError:
            pass
        raise


def _eliminar_si_token(ruta_estado: str, token: str) -> None:
    actual = _leer_estado(ruta_estado)
    if actual is not None and actual.get("token") == token:
        try:
            os.remove(ruta_estado)
        except OSError:
            pass


def enviar_a_instancia_activa(
    ruta: str | None = None,
    ruta_estado: str | None = None,
    timeout: float = 0.8,
) -> bool:
    """Envía una solicitud a la instancia activa si existe. Devuelve True si respondió."""
    estado_path = ruta_estado or ruta_estado_instancia()
    datos = _leer_estado(estado_path)
    if datos is None:
        return False

    mensaje = {
        "token": datos["token"],
        "accion": "abrir" if ruta else "enfocar",
        "ruta": os.path.abspath(ruta) if ruta else None,
    }
    carga = (json.dumps(mensaje) + "\n").encode("utf-8")

    try:
        with socket.create_connection(("127.0.0.1", datos["puerto"]), timeout=timeout) as sock:
            sock.settimeout(timeout)
            sock.sendall(carga)
            respuesta = sock.recv(64)
            return respuesta.strip() == b"OK"
    except OSError:
        # Si la instancia anterior murió de forma inesperada, limpiamos su archivo huérfano.
        _eliminar_si_token(estado_path, datos["token"])
        return False


class ServidorInstancia:
    """Escucha rutas enviadas por procesos secundarios en localhost."""

    def __init__(self, ruta_estado: str | None = None) -> None:
        self._ruta_estado = ruta_estado or ruta_estado_instancia()
        self._token = secrets.token_hex(16)
        self._cola: queue.SimpleQueue[tuple[str, str | None]] = queue.SimpleQueue()
        self._socket: socket.socket | None = None
        self._hilo: threading.Thread | None = None
        self._activo = False
        self.puerto: int | None = None

    def iniciar(self) -> bool:
        """Abre el socket local y anuncia el puerto. Devuelve False si no se pudo iniciar."""
        try:
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            srv.bind(("127.0.0.1", 0))
            srv.listen(8)
            srv.settimeout(0.5)
            puerto = int(srv.getsockname()[1])
            _escribir_estado(
                self._ruta_estado,
                {"pid": os.getpid(), "puerto": puerto, "token": self._token},
            )
        except OSError:
            try:
                srv.close()
            except Exception:
                pass
            return False

        self._socket = srv
        self.puerto = puerto
        self._activo = True
        self._hilo = threading.Thread(
            target=self._bucle, name="tmpdf-instancia", daemon=True
        )
        self._hilo.start()
        return True

    def pendientes(self) -> list[tuple[str, str | None]]:
        """Extrae todas las solicitudes acumuladas sin bloquear."""
        elementos: list[tuple[str, str | None]] = []
        while True:
            try:
                elementos.append(self._cola.get_nowait())
            except queue.Empty:
                break
        return elementos

    def _bucle(self) -> None:
        while self._activo and self._socket is not None:
            try:
                conn, _ = self._socket.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            self._atender(conn)

    def _atender(self, conn: socket.socket) -> None:
        try:
            with conn:
                conn.settimeout(1.0)
                buffer = bytearray()
                while len(buffer) < 16384:
                    trozo = conn.recv(4096)
                    if not trozo:
                        break
                    buffer.extend(trozo)
                    if b"\n" in trozo:
                        break
                linea = bytes(buffer).splitlines()[0] if buffer else b""
                datos = json.loads(linea.decode("utf-8"))
                if not isinstance(datos, dict):
                    conn.sendall(b"ERR\n")
                    return
                token = datos.get("token")
                if not isinstance(token, str) or not hmac.compare_digest(token, self._token):
                    conn.sendall(b"ERR\n")
                    return
                accion = datos.get("accion")
                ruta = datos.get("ruta")
                if accion == "abrir" and isinstance(ruta, str) and ruta.strip():
                    self._cola.put(("abrir", ruta))
                    conn.sendall(b"OK\n")
                elif accion == "enfocar":
                    self._cola.put(("enfocar", None))
                    conn.sendall(b"OK\n")
                else:
                    conn.sendall(b"ERR\n")
        except Exception:
            try:
                conn.sendall(b"ERR\n")
            except OSError:
                pass

    def cerrar(self) -> None:
        """Detiene el servidor y borra el archivo de estado si pertenece a esta instancia."""
        self._activo = False
        if self._socket is not None:
            try:
                self._socket.close()
            except OSError:
                pass
            self._socket = None
        _eliminar_si_token(self._ruta_estado, self._token)
