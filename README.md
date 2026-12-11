<div align="center">

<img src="assets/logo_horizontal_oscuro.png" alt="TmPDF" width="300">

# TmPDF

**Editor y gestor de documentos PDF para escritorio**

Una herramienta de escritorio para visualizar, editar y organizar archivos PDF desde un mismo lugar. El procesamiento de documentos se realiza localmente en el equipo, sin necesidad de subirlos a un servicio externo.

[**Descargar la última versión**](https://github.com/kouseidm/tmpdf/releases/latest)

</div>

---

## Descripción

TmPDF es una aplicación de escritorio desarrollada en Python que reúne herramientas habituales para trabajar con documentos PDF. Permite abrir y visualizar documentos, realizar modificaciones sobre su contenido, reorganizar páginas y ejecutar operaciones como unir, dividir, convertir y comprimir archivos.

La aplicación cuenta con una interfaz gráfica de escritorio, opciones de apariencia clara y oscura, historial de cambios y gestión de archivos recientes. Está pensada para ofrecer un flujo de trabajo sencillo sin depender de una plataforma web.

## Descarga

1. Entra a la página de [Releases](https://github.com/kouseidm/tmpdf/releases/latest).
2. Descarga `TmPDF.exe`.
3. Ejecútalo. No requiere instalación ni Python.

> Windows SmartScreen puede mostrar un aviso porque el ejecutable no está firmado.
> Pulsa **Más información → Ejecutar de todas formas**.

## Funcionalidades

### Visualización y edición
- Abrir y visualizar documentos PDF.
- Abrir un PDF directamente desde "Abrir con...".
- Navegar entre páginas mediante miniaturas y controles de zoom.
- Desplazarse con el gesto de dos dedos del touchpad.
- Seleccionar y copiar texto del documento.
- Abrir los enlaces incluidos en el PDF.
- Insertar y editar texto.
- Resaltar, subrayar y tachar texto.
- Dibujar trazos, líneas, flechas y figuras.
- Insertar imágenes en el documento.
- Seleccionar, mover, redimensionar y rotar objetos compatibles.
- Deshacer y rehacer cambios.

### Gestión de páginas
- Unir varios archivos PDF en un único documento.
- Dividir un PDF por rangos, cantidad de páginas o selección manual.
- Reordenar páginas mediante una interfaz visual.
- Rotar y eliminar páginas.
- Insertar páginas en blanco.
- Extraer páginas en un nuevo archivo PDF.

### Conversión y optimización
- Convertir imágenes a PDF.
- Convertir documentos de Word, PowerPoint y Excel a PDF.
- Comprimir archivos PDF con distintos niveles de compresión.
- Consultar el tamaño original y el resultado de la compresión.

### Herramientas adicionales
- Imprimir documentos y seleccionar páginas o rangos.
- Guardar los cambios en el archivo actual o en una nueva ubicación.
- Consultar archivos abiertos recientemente.
- Usar el menú lateral en modo compacto, solo con íconos.
- Cambiar entre modo claro y modo oscuro.

## Privacidad y archivos

TmPDF procesa los documentos directamente en el equipo. No incorpora un flujo de subida de archivos a servidores externos para realizar las operaciones descritas en esta aplicación.

En las operaciones de unión, división, conversión y compresión, los archivos de origen se conservan; los resultados se generan como archivos nuevos. Al editar un documento abierto, los cambios se mantienen en memoria hasta que el usuario decide guardarlos.

## Tecnologías

| Tecnología | Uso |
| --- | --- |
| Python | Lenguaje principal |
| CustomTkinter | Interfaz gráfica |
| Tkinter | Componentes y diálogos del sistema |
| PyMuPDF | Lectura, renderizado y modificación de PDF |
| Pillow | Procesamiento de imágenes |

## Requisitos

Para usar el ejecutable:

- Windows 11 como entorno de uso previsto.

Para ejecutar desde el código fuente:

- Python instalado.
- Dependencias de Python indicadas en `requirements.txt`.

Para convertir documentos de Word, PowerPoint y Excel también se necesita tener instalado **Microsoft Office** o **LibreOffice**. TmPDF utiliza el motor disponible en el equipo.

La función de impresión está implementada para Windows.

## Instalación y ejecución desde el código

1. Clona el repositorio o descarga el código fuente.

   ```bash
   git clone https://github.com/kouseidm/tmpdf
   cd tmpdf
   ```

2. Crea y activa un entorno virtual.

   ```bash
   python -m venv .venv
   ```

   En Windows:

   ```powershell
   .venv\Scripts\Activate.ps1
   ```

3. Instala las dependencias.

   ```bash
   python -m pip install -r requirements.txt
   ```

4. Ejecuta la aplicación.

   ```bash
   python main.py
   ```

## Estructura del proyecto

```text
TmPDF/
├── assets/                  # Logotipos e iconos de la aplicación
├── core/                    # Lógica de procesamiento de documentos
│   ├── ajustes.py           # Preferencias y archivos recientes
│   ├── anotaciones.py       # Marcado y anotaciones de texto
│   ├── archivos.py          # Operaciones auxiliares con archivos
│   ├── comprimir.py         # Compresión de PDF
│   ├── convertir.py         # Conversión de archivos a PDF
│   ├── dibujo.py            # Elementos de dibujo
│   ├── dividir.py           # División y extracción de páginas
│   ├── documento.py         # Gestión y edición del documento PDF
│   ├── enlaces.py           # Enlaces del documento
│   ├── errores.py           # Manejo de errores
│   ├── geometria.py         # Cálculos geométricos
│   ├── imagenes.py          # Inserción y edición de imágenes
│   ├── imprimir.py          # Impresión en Windows
│   ├── objetos.py           # Gestión de objetos del PDF
│   ├── paginas.py           # Operaciones sobre páginas
│   ├── texto.py             # Inserción y formato de texto
│   └── unir.py              # Unión de documentos PDF
├── ui/                      # Interfaz gráfica y herramientas visuales
│   ├── app.py               # Ventana y coordinación principal
│   ├── herramienta_lectura.py  # Herramienta de lectura
│   ├── vista_documento.py   # Visor y herramientas de edición
│   ├── inicio.py            # Pantalla de inicio y archivos recientes
│   ├── tema.py              # Apariencia visual
│   └── ...                  # Vistas y controles de cada herramienta
├── main.py                  # Punto de entrada
├── requirements.txt         # Dependencias
└── tmpdf.spec               # Configuración para generar el .exe
```

La separación entre `core/` y `ui/` permite mantener diferenciada la lógica de procesamiento de PDF de los componentes de interfaz.

## Estado del proyecto

TmPDF cuenta con funcionalidades implementadas para visualización, edición, organización, conversión, compresión e impresión de documentos PDF. El alcance disponible corresponde al código incluido en este repositorio y puede evolucionar con futuras mejoras.

---

<div align="center">

**TmPDF** · Herramientas PDF de escritorio

</div>
