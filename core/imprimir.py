"""Imprimir un PDF en Windows (PyMuPDF + Pillow + ctypes).

No importa nada de ui/.

Cómo funciona, sin librerías extra:
- Cada página se dibuja como imagen con PyMuPDF (hasta 300 ppp).
- La imagen se envía a la impresora con GDI, la API de impresión de Windows.
  Se llama con `ctypes` (viene con Python) y con `ImageWin` de Pillow.
- Se imprime una copia del PDF «tal como está ahora»: incluye los cambios que
  todavía no se han guardado, y el archivo original no se toca.

Probar sin gastar papel: la impresora «Microsoft Print to PDF» de Windows.
"""
import ctypes
import sys
import types

try:
    import pymupdf as fitz  # nombre nuevo (PyMuPDF >= 1.24.3)
except ImportError:  # pragma: no cover
    import fitz  # nombre clásico

from PIL import Image

from core.dividir import leer_rangos
from core.errores import ErrorPDF

DPI_MAX = 300      # más resolución casi no se nota en papel y gasta mucha memoria
MAX_COPIAS = 99
MODOS_TAMANO = ("ajustar", "real")   # ajustar a la hoja / tamaño real (100 %)

# Códigos de la API de Windows (GetDeviceCaps)
_HORZRES, _VERTRES = 8, 10
_LOGPIXELSX, _LOGPIXELSY = 88, 90
_HALFTONE = 4
_ENUM_LOCAL, _ENUM_CONEXIONES = 2, 4


class _DocInfo(ctypes.Structure):
    """DOCINFOW: datos del trabajo de impresión."""
    _fields_ = [
        ("cbSize", ctypes.c_int),
        ("lpszDocName", ctypes.c_wchar_p),
        ("lpszOutput", ctypes.c_wchar_p),
        ("lpszDatatype", ctypes.c_wchar_p),
        ("fwType", ctypes.c_uint32),
    ]


class _InfoImpresora4(ctypes.Structure):
    """PRINTER_INFO_4W: nombre de una impresora."""
    _fields_ = [
        ("nombre", ctypes.c_wchar_p),
        ("servidor", ctypes.c_wchar_p),
        ("atributos", ctypes.c_uint32),
    ]


def disponible() -> bool:
    """True si se puede imprimir (solo en Windows)."""
    return sys.platform == "win32"


# ------------------------------------------------------------ API de Windows

_API = None


def _cargar_api():
    """Carga gdi32 y winspool una sola vez, con los tipos de cada función (así los handles no se cortan en 64 bits)."""
    global _API
    if _API is None:
        from ctypes import wintypes

        gdi = ctypes.WinDLL("gdi32", use_last_error=True)
        spool = ctypes.WinDLL("winspool.drv", use_last_error=True)
        ptr = ctypes.c_void_p

        gdi.CreateDCW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR, ptr]
        gdi.CreateDCW.restype = ptr
        gdi.DeleteDC.argtypes = [ptr]
        gdi.DeleteDC.restype = wintypes.BOOL
        gdi.GetDeviceCaps.argtypes = [ptr, ctypes.c_int]
        gdi.GetDeviceCaps.restype = ctypes.c_int
        gdi.SetStretchBltMode.argtypes = [ptr, ctypes.c_int]
        gdi.SetStretchBltMode.restype = ctypes.c_int
        gdi.StartDocW.argtypes = [ptr, ctypes.POINTER(_DocInfo)]
        gdi.StartDocW.restype = ctypes.c_int
        for nombre in ("StartPage", "EndPage", "EndDoc", "AbortDoc"):
            funcion = getattr(gdi, nombre)
            funcion.argtypes = [ptr]
            funcion.restype = ctypes.c_int

        spool.EnumPrintersW.argtypes = [
            wintypes.DWORD, wintypes.LPWSTR, wintypes.DWORD, ptr, wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD),
        ]
        spool.EnumPrintersW.restype = wintypes.BOOL
        spool.GetDefaultPrinterW.argtypes = [wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        spool.GetDefaultPrinterW.restype = wintypes.BOOL

        _API = types.SimpleNamespace(gdi=gdi, spool=spool, wintypes=wintypes)
    return _API


def listar_impresoras():
    """Devuelve (nombres, predeterminada). La predeterminada va primera; si no hay, el texto va vacío."""
    if not disponible():
        return [], ""
    try:
        api = _cargar_api()
        dword = api.wintypes.DWORD

        # Impresora predeterminada
        tam = dword(0)
        api.spool.GetDefaultPrinterW(None, ctypes.byref(tam))
        predeterminada = ""
        if tam.value:
            texto = ctypes.create_unicode_buffer(tam.value)
            if api.spool.GetDefaultPrinterW(texto, ctypes.byref(tam)):
                predeterminada = texto.value

        # Todas las impresoras (se llama dos veces: la primera solo pide el tamaño del buffer)
        flags = _ENUM_LOCAL | _ENUM_CONEXIONES
        necesario, cantidad = dword(0), dword(0)
        api.spool.EnumPrintersW(flags, None, 4, None, 0, ctypes.byref(necesario), ctypes.byref(cantidad))
        nombres = []
        if necesario.value:
            buffer = ctypes.create_string_buffer(necesario.value)
            ok = api.spool.EnumPrintersW(
                flags, None, 4, buffer, necesario, ctypes.byref(necesario), ctypes.byref(cantidad)
            )
            if ok and cantidad.value:
                lista = (_InfoImpresora4 * cantidad.value).from_buffer(buffer)
                nombres = [str(p.nombre) for p in lista if p.nombre]
    except Exception:
        return [], ""

    nombres = sorted(set(nombres), key=str.lower)
    if predeterminada in nombres:
        nombres.remove(predeterminada)
        nombres.insert(0, predeterminada)
    else:
        predeterminada = ""
    return nombres, predeterminada


# ---------------------------------------------------------- qué y cómo

def indices_paginas(modo: str, texto: str, total: int, actual: int):
    """Índices (desde 0) de las páginas a imprimir, en el orden en que se escribieron.

    modo: «todas», «actual» o «rango» (con `texto` como «1-3, 5»). Lanza ValueError con un mensaje claro.
    """
    if modo == "todas":
        return list(range(total))
    if modo == "actual":
        return [min(max(actual, 0), total - 1)]
    indices = [i for grupo in leer_rangos(texto, total) for i in grupo]
    if not indices:
        raise ValueError("Escribe al menos una página. Ejemplo: 1-3, 5.")
    return indices


def debe_girar(pagina_pt, area_px) -> bool:
    """True si la página es horizontal y la hoja vertical (o al revés): se gira para aprovechar la hoja."""
    ancho, alto = pagina_pt
    area_ancho, area_alto = area_px
    return (ancho > alto) != (area_ancho > area_alto) and ancho != alto


def calcular_caja(modo: str, pagina_pt, area_px, dpi):
    """Dónde va la página en la hoja: (x, y, ancho, alto) en píxeles de la impresora, centrada.

    pagina_pt: (ancho, alto) de la página en puntos (1 pt = 1/72 pulgada), ya girada si hacía falta.
    area_px:   (ancho, alto) del área imprimible, en píxeles.
    dpi:       (ppp horizontal, ppp vertical) de la impresora.
    """
    ancho_pulg, alto_pulg = pagina_pt[0] / 72, pagina_pt[1] / 72
    if modo == "ajustar":
        disponible_ancho, disponible_alto = area_px[0] / dpi[0], area_px[1] / dpi[1]
        factor = min(disponible_ancho / ancho_pulg, disponible_alto / alto_pulg)
        ancho_pulg, alto_pulg = ancho_pulg * factor, alto_pulg * factor
    ancho = max(1, round(ancho_pulg * dpi[0]))
    alto = max(1, round(alto_pulg * dpi[1]))
    return round((area_px[0] - ancho) / 2), round((area_px[1] - alto) / 2), ancho, alto


def _dibujar(hdc, imagen, caja) -> None:
    """Dibuja la imagen en la impresora (ImageWin viene con Pillow, solo en Windows)."""
    from PIL import ImageWin

    x, y, ancho, alto = caja
    ImageWin.Dib(imagen).draw(hdc, (x, y, x + ancho, y + alto))


def _pagina_a_imagen(pagina, dpi_dibujo: int, grises: bool) -> Image.Image:
    escala = dpi_dibujo / 72
    pix = pagina.get_pixmap(
        matrix=fitz.Matrix(escala, escala), alpha=False,
        colorspace=fitz.csGRAY if grises else fitz.csRGB,
    )
    return Image.frombytes("L" if grises else "RGB", (pix.width, pix.height), pix.samples)


# ------------------------------------------------------------- imprimir

def imprimir(datos: bytes, impresora: str, indices, copias: int = 1, modo: str = "ajustar",
             grises: bool = False, nombre: str = "TMPDF", progreso=None, cancelado=None) -> bool:
    """Envía las páginas `indices` del PDF (`datos`, en bytes) a `impresora`.

    copias:     cuántas veces se imprime todo el grupo de páginas.
    modo:       «ajustar» (cabe en la hoja) o «real» (100 %).
    grises:     imprimir en escala de grises.
    progreso:   función opcional (texto, fraccion); fraccion va de 0 a 1.
    cancelado:  función opcional que devuelve True si la persona canceló.

    Devuelve True si se envió todo y False si se canceló. Lanza ErrorPDF si algo falla.
    """
    if not disponible():
        raise ErrorPDF("Imprimir solo está disponible en Windows.")
    indices = list(indices)
    if not indices:
        raise ErrorPDF("No hay páginas para imprimir.")
    if not impresora:
        raise ErrorPDF("Elige una impresora.")
    if not 1 <= copias <= MAX_COPIAS:
        raise ErrorPDF(f"Las copias deben estar entre 1 y {MAX_COPIAS}.")
    if modo not in MODOS_TAMANO:
        raise ErrorPDF("El tamaño de impresión elegido no existe.")

    def avisar(texto, fraccion):
        if progreso:
            progreso(texto, fraccion)

    def esta_cancelado():
        return bool(cancelado and cancelado())

    api = _cargar_api()
    gdi = api.gdi

    try:
        doc = fitz.open(stream=datos, filetype="pdf")
    except Exception as error:
        raise ErrorPDF("No se pudo preparar el PDF para imprimirlo.") from error

    hdc = None
    iniciado = False
    try:
        if max(indices) >= doc.page_count or min(indices) < 0:
            raise ErrorPDF("Alguna de las páginas elegidas ya no existe en el PDF.")

        avisar("Conectando con la impresora…", 0.0)
        hdc = gdi.CreateDCW("WINSPOOL", impresora, None, None)
        if not hdc:
            raise ErrorPDF(
                f"No se pudo conectar con la impresora «{impresora}». Revisa que esté encendida y conectada."
            )

        area = (gdi.GetDeviceCaps(hdc, _HORZRES), gdi.GetDeviceCaps(hdc, _VERTRES))
        dpi = (gdi.GetDeviceCaps(hdc, _LOGPIXELSX) or 300, gdi.GetDeviceCaps(hdc, _LOGPIXELSY) or 300)
        if area[0] <= 0 or area[1] <= 0:
            raise ErrorPDF(f"La impresora «{impresora}» no indicó el tamaño de la hoja.")
        dpi_dibujo = max(72, min(max(dpi), DPI_MAX))
        gdi.SetStretchBltMode(hdc, _HALFTONE)

        info = _DocInfo(ctypes.sizeof(_DocInfo), nombre, None, None, 0)
        if gdi.StartDocW(hdc, ctypes.byref(info)) <= 0:
            raise ErrorPDF(f"La impresora «{impresora}» no aceptó el trabajo de impresión.")
        iniciado = True

        total = len(indices) * copias
        enviadas = 0
        for _ in range(copias):
            for indice in indices:
                if esta_cancelado():
                    gdi.AbortDoc(hdc)
                    iniciado = False
                    avisar("Cancelado", enviadas / total)
                    return False
                avisar(f"Enviando la página {indice + 1}  ({enviadas + 1} de {total})", enviadas / total)

                pagina = doc[indice]
                ancho, alto = pagina.rect.width, pagina.rect.height
                imagen = _pagina_a_imagen(pagina, dpi_dibujo, grises)
                if debe_girar((ancho, alto), area):
                    imagen = imagen.rotate(90, expand=True)
                    ancho, alto = alto, ancho
                caja = calcular_caja(modo, (ancho, alto), area, dpi)

                if gdi.StartPage(hdc) <= 0:
                    raise ErrorPDF("La impresora dejó de responder.")
                try:
                    _dibujar(hdc, imagen, caja)
                finally:
                    gdi.EndPage(hdc)
                enviadas += 1

        gdi.EndDoc(hdc)
        iniciado = False
        avisar("Listo", 1.0)
        return True
    except ErrorPDF:
        raise
    except Exception as error:
        raise ErrorPDF("No se pudo imprimir el PDF. Revisa la impresora e inténtalo otra vez.") from error
    finally:
        if hdc:
            if iniciado:
                try:
                    gdi.AbortDoc(hdc)  # que no quede un trabajo a medias en la cola
                except Exception:
                    pass
            gdi.DeleteDC(hdc)
        doc.close()
