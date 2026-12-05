# -*- mode: python ; coding: utf-8 -*-
# Receta de PyInstaller para generar TmPDF.exe (un solo archivo, sin consola).
from PyInstaller.utils.hooks import collect_data_files

datos = [("assets", "assets")]
datos += collect_data_files("customtkinter")  # temas y fuentes de CustomTkinter

a = Analysis(
    ["main.py"],
    pathex=["."],
    datas=datos,
    hiddenimports=[],
    excludes=["numpy", "matplotlib", "scipy", "pandas"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="TmPDF",
    icon="assets/icono.ico",  # icono del .exe en el explorador
    console=False,            # sin ventana negra
    upx=False,
)
