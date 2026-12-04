"""Insertar imágenes (por ejemplo una firma) y tapar zonas con un recuadro blanco (PyMuPDF).

No importa nada de ui/. Las coordenadas son las de la página tal como se ve
(con la rotación aplicada), en puntos (1 pt = 1/72 pulgada).

Las dos cosas se guardan como anotaciones, así se pueden mover y borrar.
OJO: el recuadro blanco solo tapa. Lo que hay debajo sigue dentro del PDF.
"""
import io

try:
    import pymupdf as fitz  # nombre nuevo (PyMuPDF >= 1.24.3)
except ImportError:  # pragma: no cover
    import fitz  # nombre clásico

from PIL import Image, ImageOps

from core import geometria

MARCA_IMAGEN = "TmPDF|imagen"
MARCA_BLANCO = "TmPDF|blanco"
LADO_MAXIMO = 2000     # píxeles: las fotos más grandes se reducen para que el PDF no pese tanto
ANCHO_POR_CLIC = 160   # puntos: ancho de la imagen si solo se hace clic


def tipo_de(anotacion):
    """"imagen", "blanco" o None."""
    asunto = anotacion.info.get("subject", "")
    return {MARCA_IMAGEN: "imagen", MARCA_BLANCO: "blanco"}.get(asunto)


def cargar_imagen(ruta: str) -> Image.Image:
    """Abre la imagen, la endereza (fotos de celular) y la reduce si es enorme."""
    with Image.open(ruta) as original:
        imagen = ImageOps.exif_transpose(original).convert("RGBA")  # conserva la transparencia
    imagen.thumbnail((LADO_MAXIMO, LADO_MAXIMO))
    return imagen


def calcular_rect(pagina, imagen, rect):
    """Dónde va la imagen, sin deformarla y sin salirse de la página.

    `rect` es lo que marcó el usuario. Si mide casi nada (fue un clic), se usa
    un tamaño por defecto con la esquina superior izquierda en ese punto.
    """
    limite = pagina.rect
    x0, y0, x1, y1 = rect
    proporcion = imagen.height / imagen.width
    if x1 - x0 < 5 or y1 - y0 < 5:
        ancho = min(ANCHO_POR_CLIC, limite.width, limite.height / proporcion)
    else:
        ancho = min(x1 - x0, (y1 - y0) / proporcion)
    alto = ancho * proporcion
    x0 = max(limite.x0, min(x0, limite.x1 - ancho))
    y0 = max(limite.y0, min(y0, limite.y1 - alto))
    return fitz.Rect(x0, y0, x0 + ancho, y0 + alto)


def insertar_imagen(pagina, imagen, rect):
    """Coloca la imagen y devuelve la anotación."""
    destino = calcular_rect(pagina, imagen, rect)
    if pagina.rotation:  # se gira al revés que la página para que se vea derecha
        imagen = imagen.rotate(pagina.rotation, expand=True)
    datos = io.BytesIO()
    imagen.save(datos, "PNG")
    anotacion = pagina.add_stamp_annot(geometria.a_pdf(pagina, destino), stamp=datos.getvalue())
    anotacion.set_info(subject=MARCA_IMAGEN)  # sin update(): redibujaría y perdería la imagen
    return anotacion


def tapar_area(pagina, rect):
    """Pone un recuadro blanco, sin borde, sobre la zona."""
    zona = fitz.Rect(rect)
    zona.normalize()
    zona &= pagina.rect  # solo lo que cae dentro de la página
    anotacion = pagina.add_rect_annot(geometria.a_pdf(pagina, zona))
    anotacion.set_border(width=0)
    anotacion.set_colors(stroke=(1, 1, 1), fill=(1, 1, 1))
    anotacion.set_info(subject=MARCA_BLANCO)
    anotacion.update()
    return anotacion


def mover(pagina, anotacion, dx, dy):
    """Desplaza la imagen o el recuadro `dx`, `dy` puntos, sin salirse de la página."""
    actual = geometria.a_visible(pagina, anotacion.rect)
    limite = pagina.rect
    dx = max(limite.x0 - actual.x0, min(dx, limite.x1 - actual.x1))
    dy = max(limite.y0 - actual.y0, min(dy, limite.y1 - actual.y1))
    anotacion.set_rect(geometria.a_pdf(pagina, actual + (dx, dy, dx, dy)))


def redimensionar(pagina, anotacion, rect):
    """Cambia el tamaño de la imagen o del recuadro a `rect` (página como se ve)."""
    anotacion.set_rect(geometria.a_pdf(pagina, rect))
    if tipo_de(anotacion) == "blanco":
        anotacion.update()  # en una imagen no se llama: se perdería


def _imagen_guardada(doc, xref):
    """Recupera los píxeles (con su transparencia) de una imagen ya insertada."""
    def referencia(objeto, clave):
        tipo, valor = doc.xref_get_key(objeto, clave)
        return int(valor.split()[0]) if tipo == "xref" else None

    forma = referencia(xref, "AP/N")
    numero = referencia(forma, "Resources/XObject/I") if forma else None
    if numero is None:
        raise ValueError("No se pudo recuperar la imagen para rotarla.")

    pix = fitz.Pixmap(doc, numero)
    if pix.colorspace is None or pix.colorspace.n != 3:
        pix = fitz.Pixmap(fitz.csRGB, pix)
    imagen = Image.frombytes("RGB", (pix.width, pix.height), pix.samples).convert("RGBA")
    mascara = referencia(numero, "SMask")
    if mascara:
        alfa = fitz.Pixmap(doc, mascara)
        imagen.putalpha(Image.frombytes("L", (alfa.width, alfa.height), alfa.samples))
    return imagen


def rotar(pagina, anotacion):
    """Crea una copia de la imagen girada 90° a la derecha, con el mismo centro.

    Los píxeles solo se reacomodan, así que no pierde calidad. No borra el original.
    """
    imagen = _imagen_guardada(pagina.parent, anotacion.xref).transpose(Image.Transpose.ROTATE_270)
    actual = geometria.a_visible(pagina, anotacion.rect)
    limite = pagina.rect
    ancho, alto = actual.height, actual.width  # girada: se intercambian
    factor = min(1.0, limite.width / ancho, limite.height / alto)
    ancho, alto = ancho * factor, alto * factor
    x = max(limite.x0, min((actual.x0 + actual.x1 - ancho) / 2, limite.x1 - ancho))
    y = max(limite.y0, min((actual.y0 + actual.y1 - alto) / 2, limite.y1 - alto))

    datos = io.BytesIO()
    imagen.save(datos, "PNG")
    destino = geometria.a_pdf(pagina, fitz.Rect(x, y, x + ancho, y + alto))
    nueva = pagina.add_stamp_annot(destino, stamp=datos.getvalue())
    nueva.set_info(subject=MARCA_IMAGEN)
    return nueva
