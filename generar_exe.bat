@echo off
setlocal
REM Cambia a la carpeta donde está este archivo, aunque se abra desde otro directorio.
cd /d "%~dp0"

echo Generando dist\TmPDF.exe...
echo.

if not exist ".venv\Scripts\python.exe" (
    echo ERROR: No se encontro .venv\Scripts\python.exe.
    echo Crea el entorno con: python -m venv .venv
    goto error
)

".venv\Scripts\python.exe" -m pip install --upgrade pyinstaller
if errorlevel 1 goto error

".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean tmpdf.spec
if errorlevel 1 goto error

if not exist "dist\TmPDF.exe" (
    echo ERROR: PyInstaller termino, pero no se encontro dist\TmPDF.exe.
    goto error
)

echo.
echo Compilacion completada: dist\TmPDF.exe
pause
exit /b 0

:error
echo.
echo La compilacion fallo. Revisa el mensaje de error anterior.
pause
exit /b 1
