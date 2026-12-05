"""Colores de la interfaz de TMPDF (tema claro y tema oscuro).

El modo se lee de los ajustes al arrancar. Los demás archivos siguen usando
`tema.FONDO`, `tema.TEXTO`, etc. sin saber qué modo hay activo.
"""
from core import ajustes

MODO = ajustes.leer_modo()  # "light" o "dark"

CLARO = {
    "FONDO": "#F4F6FA",
    "BARRA": "#FBFCFE",
    "PANEL": "#FFFFFF",
    "LINEA": "#E3E6EC",

    "TEXTO": "#1F2937",
    "TEXTO_SUAVE": "#6B7280",
    "TEXTO_DESACTIVADO": "#9AA1AD",

    "BOTON": "#FFFFFF",
    "BOTON_HOVER": "#EEF0F8",
    "BOTON_BORDE": "#D9DDE3",
    "BOTON_APAGADO": "#F3F4F6",

    "ZONA": "#F7F8F8",
    "BORDE_PUNTEADO": "#B4BAC4",
    "ICONO_ZONA": "#6B7280",

    # Iconos dibujados con Pillow
    "ICONO": "#1F2937",
    "ICONO_DESACTIVADO": "#B5BAC4",
    "ICONO_ACTIVO": "#3B82F6",   # icono resaltado (al pasar el mouse)

    # Visor de documentos
    "ACENTO": "#3B82F6",
    "ACENTO_SUAVE": "#DBEAFE",
    "FONDO_VISOR": "#E9ECF2",
    "BORDE_PAGINA": "#CBD0D8",
    "MINIATURAS_FONDO": "#F1F3F8",
    "AYUDA_FONDO": "#1F2937",   # globo de ayuda de los botones
    "AYUDA_TEXTO": "#FFFFFF",

    # Pantalla de unir PDF
    "ACENTO_FUERTE": "#2563EB",        # botón principal (hover)
    "ACENTO_DESACTIVADO": "#BFD3F8",   # botón principal sin poder usarse
    "TARJETA": "#FFFFFF",
    "TARJETA_BORDE": "#D9DDE3",
    "PELIGRO": "#DC2626",
    "PELIGRO_SUAVE": "#FEE2E2",
    "BLANCO": "#FFFFFF",               # siempre blanco (texto sobre el color de acento)
    "CAMPO": "#FFFFFF",                # fondo de cajas de texto y menús

    # Pantalla de dividir PDF: un color por cada archivo nuevo (borde, fondo suave)
    "COLORES_ARCHIVO": (
        ("#3B82F6", "#DBEAFE"),  # azul
        ("#10B981", "#D1FAE5"),  # verde
        ("#F59E0B", "#FEF3C7"),  # ámbar
        ("#8B5CF6", "#EDE9FE"),  # violeta
        ("#EC4899", "#FCE7F3"),  # rosa
        ("#14B8A6", "#CCFBF1"),  # turquesa
    ),
    "PAGINA_APAGADA": "#EEF0F4",       # página que no entra en ningún archivo

    # Pantalla de convertir: tipo -> (color fuerte, color suave)
    "ETIQUETAS": {
        "word": ("#2563EB", "#DBEAFE"),
        "ppt": ("#EA580C", "#FFEDD5"),
        "excel": ("#16A34A", "#DCFCE7"),
        "imagen": ("#7C3AED", "#EDE9FE"),
    },
}

OSCURO = {
    "FONDO": "#14171C",
    "BARRA": "#1A1E25",
    "PANEL": "#1F242C",
    "LINEA": "#2E343E",

    "TEXTO": "#E5E7EB",
    "TEXTO_SUAVE": "#9CA3AF",
    "TEXTO_DESACTIVADO": "#6B7280",

    "BOTON": "#262B34",
    "BOTON_HOVER": "#313845",
    "BOTON_BORDE": "#3A414D",
    "BOTON_APAGADO": "#20252C",

    "ZONA": "#232830",
    "BORDE_PUNTEADO": "#4B5563",
    "ICONO_ZONA": "#9CA3AF",

    "ICONO": "#E5E7EB",
    "ICONO_DESACTIVADO": "#5B6472",
    "ICONO_ACTIVO": "#E5E7EB",

    # En el modo oscuro el acento es gris (no azul)
    "ACENTO": "#6E7787",
    "ACENTO_SUAVE": "#363D49",
    "FONDO_VISOR": "#181B21",
    "BORDE_PAGINA": "#3A414D",
    "MINIATURAS_FONDO": "#1A1E25",
    "AYUDA_FONDO": "#E5E7EB",
    "AYUDA_TEXTO": "#1F2937",

    "ACENTO_FUERTE": "#5F6878",
    "ACENTO_DESACTIVADO": "#3A414D",
    "TARJETA": "#262B34",
    "TARJETA_BORDE": "#3A414D",
    "PELIGRO": "#F87171",
    "PELIGRO_SUAVE": "#4A1F24",
    "BLANCO": "#FFFFFF",
    "CAMPO": "#1A1E25",

    "COLORES_ARCHIVO": (
        ("#60A5FA", "#1E3A5F"),  # azul
        ("#34D399", "#0F3D2E"),  # verde
        ("#FBBF24", "#4A3A0F"),  # ámbar
        ("#A78BFA", "#2E2457"),  # violeta
        ("#F472B6", "#4D1F3A"),  # rosa
        ("#2DD4BF", "#0F3F3B"),  # turquesa
    ),
    "PAGINA_APAGADA": "#262B34",

    "ETIQUETAS": {
        "word": ("#60A5FA", "#1E3A5F"),
        "ppt": ("#FB923C", "#4A2A12"),
        "excel": ("#4ADE80", "#12402A"),
        "imagen": ("#A78BFA", "#2E2457"),
    },
}



def aplicar(modo: str) -> None:
    """Activa el modo "light" u "dark": copia sus colores como variables de este archivo."""
    global MODO
    MODO = "dark" if modo == "dark" else "light"
    globals().update(OSCURO if MODO == "dark" else CLARO)


aplicar(MODO)
