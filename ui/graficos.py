"""Recursos gráficos dibujados con Pillow: iconos y borde punteado.

Todo se dibuja en código. Así no hace falta descargar iconos ni leer
archivos de disco, y funciona igual dentro del .exe.
"""
import math

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageFont

from ui import tema

ESCALA = 4



def __getattr__(nombre):
    """graficos.COLOR_ICONO siempre devuelve el color del modo activo (claro u oscuro)."""
    if nombre == "COLOR_ICONO":
        return tema.ICONO
    if nombre == "COLOR_ICONO_DESACTIVADO":
        return tema.ICONO_DESACTIVADO
    raise AttributeError(nombre)



class _Pincel:
    """Dibuja sobre una cuadrícula de 24 x 24 unidades, como los iconos Lucide."""

    def __init__(self, tam, color, grosor):
        self.px = tam * ESCALA
        self.u = self.px / 24
        self.color = color
        self.w = max(1, round(grosor * self.u))
        self.img = Image.new("RGBA", (self.px, self.px), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)

    def _escala(self, puntos):
        return [(x * self.u, y * self.u) for x, y in puntos]

    def _punta(self, x, y):
        r = self.w / 2
        self.d.ellipse([x - r, y - r, x + r, y + r], fill=self.color)

    def linea(self, puntos):
        pts = self._escala(puntos)
        self.d.line(pts, fill=self.color, width=self.w, joint="curve")
        for x, y in (pts[0], pts[-1]):
            self._punta(x, y)

    def circulo(self, cx, cy, r):
        u = self.u
        self.d.ellipse(
            [(cx - r) * u, (cy - r) * u, (cx + r) * u, (cy + r) * u],
            outline=self.color,
            width=self.w,
        )

    def rectangulo(self, x0, y0, x1, y1, radio):
        u = self.u
        self.d.rounded_rectangle(
            [x0 * u, y0 * u, x1 * u, y1 * u],
            radius=radio * u,
            outline=self.color,
            width=self.w,
        )

    def arco(self, cx, cy, r, inicio, fin):
        u = self.u
        self.d.arc(
            [(cx - r) * u, (cy - r) * u, (cx + r) * u, (cy + r) * u],
            start=inicio,
            end=fin,
            fill=self.color,
            width=self.w,
        )
        for ang in (inicio, fin):
            a = math.radians(ang)
            self._punta((cx + r * math.cos(a)) * u, (cy + r * math.sin(a)) * u)

    def flecha(self, x, y, direccion, largo=3.6):
        """Punta de flecha en (x, y) apuntando hacia `direccion` (radianes)."""
        atras = direccion + math.pi
        for desvio in (0.75, -0.75):
            a = atras + desvio
            self.linea([(x, y), (x + largo * math.cos(a), y + largo * math.sin(a))])


def _carpeta(p):
    p.rectangulo(3, 8, 21, 19, 2)
    p.linea([(3, 8), (3, 6.6), (4.4, 5), (9, 5), (11, 8)])


def _unir(p):
    p.linea([(6, 3), (6, 15)])
    p.circulo(6, 18, 3)
    p.circulo(18, 6, 3)
    p.linea([(18, 9), (18, 11), (16.6, 13), (14, 14.1), (9, 14.7), (6, 15)])


def _dividir(p):
    p.linea([(12, 4), (12, 20)])
    p.linea([(4, 8), (8, 12), (4, 16)])
    p.linea([(20, 8), (16, 12), (20, 16)])


def _rotar(p):
    cx, cy, r = 12, 12, 8
    fin = 262
    p.arco(cx, cy, r, -30, fin)
    a = math.radians(fin)
    tangente = a + math.pi / 2
    # La punta se adelanta un poco sobre el arco para que se lea como flecha.
    x = cx + r * math.cos(a) + 1.2 * math.cos(tangente)
    y = cy + r * math.sin(a) + 1.2 * math.sin(tangente)
    p.flecha(x, y, tangente, largo=4.4)


def _guardar(p):
    p.rectangulo(4, 4, 20, 20, 2)
    p.linea([(8, 4), (8, 8.5), (15, 8.5), (15, 4)])
    p.rectangulo(7, 14, 17, 20, 1)


def _guardar_como(p):
    p.rectangulo(3, 3, 16, 16, 2)
    p.linea([(6.5, 3), (6.5, 6.5), (12.5, 6.5), (12.5, 3)])
    p.rectangulo(6, 10.5, 13, 16, 1)
    p.linea([(19, 16.5), (19, 21.5)])
    p.linea([(16.5, 19), (21.5, 19)])


def _archivo_mas(p):
    p.linea([(14, 3), (7, 3), (5, 5), (5, 19), (7, 21), (12, 21)])
    p.linea([(14, 3), (19, 8), (19, 12)])
    p.linea([(14, 3), (14, 8), (19, 8)])
    p.linea([(18, 15), (18, 21)])
    p.linea([(15, 18), (21, 18)])


def _resaltar(p):
    # marcador: cuerpo inclinado y base
    p.linea([(14, 4), (20, 10), (11, 19), (5, 19), (5, 13), (14, 4)])
    p.linea([(9, 15), (13, 19)])
    p.linea([(3, 22), (21, 22)])


def _subrayar(p):
    # letra U con línea abajo
    p.linea([(7, 3), (7, 11), (8, 14.5), (12, 16.5), (16, 14.5), (17, 11), (17, 3)])
    p.linea([(4, 21), (20, 21)])


def _tachar(p):
    # letra T con línea en medio
    p.linea([(6, 4), (18, 4)])
    p.linea([(12, 4), (12, 9)])
    p.linea([(12, 16), (12, 20)])
    p.linea([(3, 12.5), (21, 12.5)])


def _texto(p):
    # letra A
    p.linea([(5, 20), (12, 4), (19, 20)])
    p.linea([(8, 14), (16, 14)])


def _seleccion(p):
    # flecha de cursor
    p.linea([(5, 3), (5, 18.5), (9, 15), (12, 21), (14.5, 19.8), (11.5, 14), (17, 14), (5, 3)])


def _flecha_curva(p, espejo):
    # flecha que da la vuelta: punta arriba a la izquierda y cuerpo curvo hacia la derecha
    def f(pts):
        return [(24 - x if espejo else x, y) for x, y in pts]
    p.linea(f([(9, 5), (4, 10), (9, 15)]))
    p.linea(f([(4, 10), (13, 10), (17.5, 11.5), (19.5, 15), (17.5, 18.5), (13, 20), (8, 20)]))


def _deshacer(p):
    _flecha_curva(p, espejo=False)


def _rehacer(p):
    _flecha_curva(p, espejo=True)


def _dibujo(p):
    # lápiz inclinado
    p.linea([(4, 20), (5, 15), (16, 4), (20, 8), (9, 19), (4, 20)])
    p.linea([(14, 6), (18, 10)])


def _lapiz(p):
    _dibujo(p)


def _marcador(p):
    p.linea([(6, 18), (16, 8), (20, 12), (10, 22), (5, 22), (6, 18)])
    p.linea([(14, 10), (18, 14)])


def _rectangulo(p):
    p.rectangulo(4, 5, 20, 19, 1)


def _circulo(p):
    p.circulo(12, 12, 8)


def _triangulo(p):
    p.linea([(12, 4), (21, 20), (3, 20), (12, 4)])


def _linea(p):
    p.linea([(4, 20), (20, 4)])


def _goma(p):
    p.linea([(5, 15), (14, 6), (21, 13), (12, 22), (5, 15)])
    p.linea([(9, 11), (16, 18)])


def _flecha(p):
    p.linea([(4, 20), (19, 5)])
    p.flecha(19, 5, math.radians(-45), largo=6)


def _imagen(p):
    p.rectangulo(3, 4, 21, 20, 2)
    p.circulo(8.5, 9.5, 1.8)
    p.linea([(4, 19), (10, 13), (14, 17), (17, 14), (21, 18)])


def _blanco(p):
    # recuadro con una X: tapar una zona
    p.rectangulo(3, 5, 21, 19, 1)
    p.linea([(9, 9), (15, 15)])
    p.linea([(15, 9), (9, 15)])


def _luna(p):
    # media luna: modo oscuro
    p.arco(16.5, 7.5, 6.36, 45, 225)
    p.arco(12, 12, 9, 0, 270)


def _sol(p):
    # circulo con rayos: modo claro
    p.circulo(12, 12, 4)
    for i in range(8):
        a = math.radians(i * 45)
        p.linea([(12 + 7.2 * math.cos(a), 12 + 7.2 * math.sin(a)),
                 (12 + 9.6 * math.cos(a), 12 + 9.6 * math.sin(a))])


def _lupa(p):
    p.circulo(10.5, 10.5, 6.5)
    p.linea([(15.5, 15.5), (20, 20)])


def _papelera(p):
    p.linea([(4, 6.5), (20, 6.5)])
    p.linea([(9, 6.5), (9, 4), (15, 4), (15, 6.5)])
    p.linea([(6, 6.5), (7, 20), (17, 20), (18, 6.5)])
    p.linea([(10, 10.5), (10, 16)])
    p.linea([(14, 10.5), (14, 16)])


def _pagina_mas(p):
    # hoja con esquina doblada y un "+" (agregar página en blanco)
    p.linea([(14, 3), (7, 3), (5, 5), (5, 19), (7, 21), (11, 21)])
    p.linea([(14, 3), (19, 8), (19, 11)])
    p.linea([(14, 3), (14, 8), (19, 8)])
    p.linea([(17.5, 14), (17.5, 20.5)])
    p.linea([(14.25, 17.25), (20.75, 17.25)])


def _organizar(p):
    # cuadrícula de 2 x 2: organizar páginas
    p.rectangulo(4, 4, 10.5, 10.5, 1.2)
    p.rectangulo(13.5, 4, 20, 10.5, 1.2)
    p.rectangulo(4, 13.5, 10.5, 20, 1.2)
    p.rectangulo(13.5, 13.5, 20, 20, 1.2)


def _mas(p):
    p.linea([(12, 5), (12, 19)])
    p.linea([(5, 12), (19, 12)])


def _cerrar(p):
    p.linea([(6, 6), (18, 18)])
    p.linea([(18, 6), (6, 18)])


def _orden_az(p):
    # flecha hacia abajo y las letras A y Z: ordenar por nombre
    p.linea([(6, 4), (6, 20)])
    p.linea([(3, 16.5), (6, 20), (9, 16.5)])
    p.linea([(12, 10), (15, 4), (18, 10)])
    p.linea([(13, 8), (17, 8)])
    p.linea([(12.5, 14), (18, 14), (12.5, 21), (18, 21)])


def _convertir(p):
    # dos flechas en sentidos opuestos: convertir de un formato a otro
    p.linea([(4, 8), (19, 8)])
    p.linea([(15, 4), (19, 8), (15, 12)])
    p.linea([(20, 16), (5, 16)])
    p.linea([(9, 12), (5, 16), (9, 20)])


def _comprimir(p):
    # dos flechas que se juntan hacia una línea central: reducir el peso
    p.linea([(12, 3), (12, 9)])
    p.linea([(9, 6), (12, 9), (15, 6)])
    p.linea([(12, 21), (12, 15)])
    p.linea([(9, 18), (12, 15), (15, 18)])
    p.linea([(4, 12), (20, 12)])


def _imprimir(p):
    # impresora: hoja que sale arriba, cuerpo con esquinas cortadas y hoja que sale abajo
    p.linea([(6, 9), (6, 3), (18, 3), (18, 9)])
    p.linea([(6, 18), (4, 18), (2, 16), (2, 11), (4, 9), (20, 9), (22, 11), (22, 16), (20, 18), (18, 18)])
    p.rectangulo(6, 14, 18, 21, 1)


def _reloj(p):
    p.circulo(12, 12, 9)
    p.linea([(12, 6.5), (12, 12), (15.8, 14.2)])


def _puntos(p):
    # tres puntos horizontales (menú «⋯»)
    r = 1.7 * p.u
    for cx in (5, 12, 19):
        x, y = cx * p.u, 12 * p.u
        p.d.ellipse([x - r, y - r, x + r, y + r], fill=p.color)


def _flecha_derecha(p):
    p.linea([(4, 12), (20, 12)])
    p.flecha(20, 12, 0, largo=6)


def _flecha_izquierda(p):
    p.linea([(20, 12), (4, 12)])
    p.flecha(4, 12, math.pi, largo=6)


def _chevron_izquierda(p):
    p.linea([(15, 6), (9, 12), (15, 18)])


def _chevron_derecha(p):
    p.linea([(9, 6), (15, 12), (9, 18)])


def _casa(p):
    # techo, paredes y puerta
    p.linea([(3, 10.5), (12, 3), (21, 10.5)])
    p.linea([(5, 9), (5, 21), (19, 21), (19, 9)])
    p.linea([(9.5, 21), (9.5, 14), (14.5, 14), (14.5, 21)])


_ICONOS = {
    "imagen": _imagen,
    "blanco": _blanco,
    "dibujo": _dibujo,
    "carpeta": _carpeta,
    "unir": _unir,
    "dividir": _dividir,
    "convertir": _convertir,
    "comprimir": _comprimir,
    "imprimir": _imprimir,
    "rotar": _rotar,
    "guardar": _guardar,
    "guardar_como": _guardar_como,
    "archivo_mas": _archivo_mas,
    "resaltar": _resaltar,
    "subrayar": _subrayar,
    "tachar": _tachar,
    "texto": _texto,
    "seleccion": _seleccion,
    "deshacer": _deshacer,
    "rehacer": _rehacer,
    "lapiz": _lapiz,
    "marcador": _marcador,
    "rectangulo": _rectangulo,
    "circulo": _circulo,
    "triangulo": _triangulo,
    "flecha": _flecha,
    "linea": _linea,
    "borrador": _goma,
    "lupa": _lupa,
    "papelera": _papelera,
    "pagina_mas": _pagina_mas,
    "organizar": _organizar,
    "mas": _mas,
    "cerrar": _cerrar,
    "orden_az": _orden_az,
    "luna": _luna,
    "sol": _sol,
    "reloj": _reloj,
    "casa": _casa,
    "puntos": _puntos,
    "flecha_derecha": _flecha_derecha,
    "flecha_izquierda": _flecha_izquierda,
    "chevron_izquierda": _chevron_izquierda,
    "chevron_derecha": _chevron_derecha,
}


def _fuente_negrita(tam_px):
    """Fuente en negrita para la etiqueta «PDF» (si no hay ninguna, usa la de Pillow)."""
    for nombre in ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(nombre, max(1, int(tam_px)))
        except OSError:
            continue
    return ImageFont.load_default()


def imagen_icono_pdf(tam=44, color=None, color_texto="#FFFFFF", grosor=1.7):
    """Icono de documento PDF: hoja con esquina doblada y una etiqueta «PDF».

    `color` pinta la hoja y la etiqueta; `color_texto` es el de las letras
    (conviene que sea el fondo de la tarjeta donde se coloca).
    """
    p = _Pincel(tam, color or tema.ICONO, grosor)
    u = p.u
    # hoja (arriba y abajo de la etiqueta) y esquina doblada
    p.linea([(5, 12.5), (5, 4.5), (7, 2.5), (14, 2.5), (19, 7.5), (19, 12.5)])
    p.linea([(14, 2.5), (14, 7.5), (19, 7.5)])
    p.linea([(5, 19.5), (5, 20), (6.5, 21.5), (17.5, 21.5), (19, 20), (19, 19.5)])
    # etiqueta con las letras PDF
    p.d.rounded_rectangle([2 * u, 12 * u, 22 * u, 19.5 * u], radius=1.8 * u, fill=p.color)
    fuente = _fuente_negrita(5.4 * u)
    caja = p.d.textbbox((0, 0), "PDF", font=fuente)
    ancho, alto = caja[2] - caja[0], caja[3] - caja[1]
    p.d.text(
        (12 * u - ancho / 2 - caja[0], 15.75 * u - alto / 2 - caja[1]),
        "PDF", font=fuente, fill=color_texto,
    )
    return p.img


def crear_icono_pdf(tam=44, color=None, color_texto="#FFFFFF"):
    """Icono PDF listo para un widget de CustomTkinter."""
    img = imagen_icono_pdf(tam, color, color_texto)
    return ctk.CTkImage(light_image=img, size=(tam, tam))


def imagen_icono(nombre, tam=20, color=None, grosor=2.0):
    """Devuelve el icono como imagen de Pillow (con transparencia)."""
    pincel = _Pincel(tam, color or tema.ICONO, grosor)
    _ICONOS[nombre](pincel)
    return pincel.img


def crear_icono(nombre, tam=20, color=None, grosor=2.0):
    """Devuelve el icono listo para usar en un widget de CustomTkinter."""
    img = imagen_icono(nombre, tam, color, grosor)
    return ctk.CTkImage(light_image=img, size=(tam, tam))


# --------------------------------------------------------- borde punteado

def _camino_rect_redondeado(x0, y0, x1, y1, r, paso):
    pts = []

    def recta(ax, ay, bx, by):
        n = max(1, int(math.hypot(bx - ax, by - ay) / paso))
        for i in range(n):
            t = i / n
            pts.append((ax + (bx - ax) * t, ay + (by - ay) * t))

    def arco(cx, cy, a0, a1):
        n = max(1, int(r * math.pi / 2 / paso))
        for i in range(n):
            a = math.radians(a0 + (a1 - a0) * i / n)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))

    recta(x0 + r, y0, x1 - r, y0)
    arco(x1 - r, y0 + r, -90, 0)
    recta(x1, y0 + r, x1, y1 - r)
    arco(x1 - r, y1 - r, 0, 90)
    recta(x1 - r, y1, x0 + r, y1)
    arco(x0 + r, y1 - r, 90, 180)
    recta(x0, y1 - r, x0, y0 + r)
    arco(x0 + r, y0 + r, 180, 270)
    pts.append(pts[0])
    return pts


def borde_punteado(ancho, alto, radio=16, color=None, grosor=1.5, trazo=6, hueco=5):
    """Borde punteado con esquinas redondeadas (fondo transparente)."""
    color = color or tema.BORDE_PUNTEADO
    s = ESCALA
    W, H = ancho * s, alto * s
    margen = grosor * s
    pts = _camino_rect_redondeado(margen, margen, W - margen, H - margen, radio * s, paso=s)

    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    ancho_linea = max(1, round(grosor * s))
    periodo = (trazo + hueco) * s
    acumulado = 0.0
    previo = pts[0]
    for p in pts[1:]:
        if (acumulado % periodo) < trazo * s:
            d.line([previo, p], fill=color, width=ancho_linea)
            r = ancho_linea / 2
            d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=color)
        acumulado += math.hypot(p[0] - previo[0], p[1] - previo[1])
        previo = p
    return ctk.CTkImage(light_image=img, size=(ancho, alto))


