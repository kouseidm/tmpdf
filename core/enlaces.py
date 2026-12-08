try:
    import pymupdf as fitz
except ImportError:
    import fitz

ESQUEMAS_PERMITIDOS = ("http", "https", "mailto")


def _pagina_de_uri(pagina, uri):
    if not uri:
        return -1
    try:
        destino = pagina.parent.resolve_link(uri)
    except Exception:
        return -1
    if not destino:
        return -1
    return destino[0]


def enlaces_visibles(pagina):
    resultado = []
    for enlace in pagina.get_links():
        rect = enlace.get("from")
        if rect is None:
            continue
        visible = fitz.Rect(rect)
        visible.normalize()
        caja = (visible.x0, visible.y0, visible.x1, visible.y1)
        tipo = enlace.get("kind")
        if tipo == fitz.LINK_URI:
            uri = (enlace.get("uri") or "").strip()
            if uri.split(":", 1)[0].lower() in ESQUEMAS_PERMITIDOS:
                resultado.append(caja + ("web", uri))
        elif tipo == fitz.LINK_GOTO:
            destino = enlace.get("page", -1)
            if destino is None or destino < 0:
                destino = _pagina_de_uri(pagina, enlace.get("uri"))
            if destino >= 0:
                resultado.append(caja + ("pagina", destino))
    return resultado


def enlace_en(enlaces, x, y):
    for enlace in enlaces:
        if enlace[0] <= x <= enlace[2] and enlace[1] <= y <= enlace[3]:
            return enlace
    return None
