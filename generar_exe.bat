@echo off
REM Genera dist\TmPDF.exe (ejecutar desde la carpeta del proyecto)
call .venv\Scripts\activate
python -m pip install --upgrade pyinstaller
python -m PyInstaller --noconfirm --clean tmpdf.spec
echo.
echo Listo: dist\TmPDF.exe
pause
