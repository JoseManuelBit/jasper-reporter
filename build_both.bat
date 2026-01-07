@echo off
REM Script para compilar versiones de 32 y 64 bits

echo ============================================
echo  Compilando JasperReporter - Ambas versiones
echo ============================================
echo.

REM Verificar Python 64-bit
echo [1/4] Verificando Python 64-bit...
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python 64-bit no encontrado
) else (
    echo [OK] Python 64-bit encontrado
)

REM Compilar versión 64-bit
echo.
echo [2/4] Compilando version 64-bit...
C:/DEVPY/Jaspy/.venv/Scripts/python.exe -m PyInstaller --onefile --console --name jasper_reporter_x64 --clean jasper_reporter.py

if errorlevel 1 (
    echo [ERROR] Compilacion 64-bit fallo
) else (
    echo [OK] Version 64-bit compilada: dist\jasper_reporter_x64.exe
)

REM Verificar si existe Python 32-bit
echo.
echo [3/4] Buscando Python 32-bit...
set PYTHON32=C:\Python313-32\python.exe

if exist "%PYTHON32%" (
    echo [OK] Python 32-bit encontrado en %PYTHON32%
    
    echo.
    echo [4/4] Compilando version 32-bit...
    
    REM NOTA: Usar PyInstaller 6.16.0 para 32-bit (6.17.0 tiene problemas con bootloader)
    REM Instalar si es necesario: %PYTHON32% -m pip install pyinstaller==6.16.0
    %PYTHON32% -m PyInstaller --onefile --console --name jasper_reporter_x86 --clean jasper_reporter.py
    
    if errorlevel 1 (
        echo [ERROR] Compilacion 32-bit fallo
    ) else (
        echo [OK] Version 32-bit compilada: dist\jasper_reporter_x86.exe
    )
) else (
    echo [ADVERTENCIA] Python 32-bit no encontrado en %PYTHON32%
    echo.
    echo Para compilar la version 32-bit:
    echo   1. Descarga Python 32-bit de https://www.python.org/downloads/
    echo   2. Instalalo en C:\Python313-32\
    echo   3. Ejecuta este script nuevamente
    echo.
    echo O modifica la variable PYTHON32 en este script con la ruta correcta.
)

echo.
echo ============================================
echo  Compilacion completada
echo ============================================
echo.

if exist "dist\jasper_reporter_x64.exe" (
    echo   * jasper_reporter_x64.exe - Para sistemas de 64 bits
)

if exist "dist\jasper_reporter_x86.exe" (
    echo   * jasper_reporter_x86.exe - Para sistemas de 32 bits (funciona en ambos)
)

echo.
pause
