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

    # Barra lateral (siempre oscura, también en modo claro) y pantalla de inicio
    "BARRA_LATERAL": "#1C1C1E",
    "BARRA_LATERAL_LINEA": "#2C2C2F",
    "BARRA_TEXTO": "#F0F0F2",
    "BARRA_TEXTO_SUAVE": "#A8A8AD",
    "BARRA_TEXTO_DESACTIVADO": "#66666B",
    "BARRA_HOVER": "#2C2C2F",
    "BARRA_ACTIVO": "#3A3A3D",
    "INICIO_FONDO": "#F7F7F8",
    "TARJETA_INICIO": "#FFFFFF",
    "TARJETA_INICIO_BORDE": "#E4E4E8",
    "TARJETA_INICIO_HOVER": "#F0F0F3",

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

    # Barra de pestañas
    "PESTANA_BARRA": "#F4F6FA",
    "PESTANA_ACTIVA": "#FFFFFF",
    "PESTANA_INACTIVA": "#F4F6FA",
    "PESTANA_HOVER": "#E9ECF2",
    "PESTANA_BORDE": "#D5DBE5",
    "PESTANA_CERRAR_HOVER": "#E5E7EB",
    "PESTANA_INDICADOR": "#3B82F6",
}

OSCURO = {
    "FONDO": "#1C1C1E",
    "BARRA": "#242426",
    "PANEL": "#29292B",
    "LINEA": "#3A3A3C",

    "TEXTO": "#F0F0F2",
    "TEXTO_SUAVE": "#A8A8AD",
    "TEXTO_DESACTIVADO": "#737378",

    "BOTON": "#303032",
    "BOTON_HOVER": "#3A3A3C",
    "BOTON_BORDE": "#48484A",
    "BOTON_APAGADO": "#272729",

    "ZONA": "#262628",
    "BORDE_PUNTEADO": "#555557",
    "ICONO_ZONA": "#A8A8AD",

    "ICONO": "#F0F0F2",
    "ICONO_DESACTIVADO": "#68686B",
    "ICONO_ACTIVO": "#F0F0F2",

    # Gris neutro elegante para acentos y controles activos
    "ACENTO": "#77777A",
    "ACENTO_SUAVE": "#38383A",
    "FONDO_VISOR": "#202022",
    "BORDE_PAGINA": "#48484A",
    "MINIATURAS_FONDO": "#242426",
    "AYUDA_FONDO": "#F0F0F2",
    "AYUDA_TEXTO": "#242426",

    # Barra lateral (siempre oscura) y pantalla de inicio
    "BARRA_LATERAL": "#161618",
    "BARRA_LATERAL_LINEA": "#262628",
    "BARRA_TEXTO": "#F0F0F2",
    "BARRA_TEXTO_SUAVE": "#A8A8AD",
    "BARRA_TEXTO_DESACTIVADO": "#66666B",
    "BARRA_HOVER": "#28282B",
    "BARRA_ACTIVO": "#38383B",
    "INICIO_FONDO": "#202022",
    "TARJETA_INICIO": "#2B2B2D",
    "TARJETA_INICIO_BORDE": "#3C3C3F",
    "TARJETA_INICIO_HOVER": "#343437",

    "ACENTO_FUERTE": "#666669",
    "ACENTO_DESACTIVADO": "#48484A",
    "TARJETA": "#303032",
    "TARJETA_BORDE": "#48484A",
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

    # Barra de pestañas
    "PESTANA_BARRA": "#0B0C0D",
    "PESTANA_ACTIVA": "#101112",
    "PESTANA_INACTIVA": "#0B0C0D",
    "PESTANA_HOVER": "#17191A",
    "PESTANA_BORDE": "#292B2D",
    "PESTANA_CERRAR_HOVER": "#292B2D",
    "PESTANA_INDICADOR": "#F0F0F2",
}



def aplicar(modo: str) -> None:
    """Activa el modo "light" u "dark": copia sus colores como variables de este archivo."""
    global MODO
    MODO = "dark" if modo == "dark" else "light"
    globals().update(OSCURO if MODO == "dark" else CLARO)


aplicar(MODO)
