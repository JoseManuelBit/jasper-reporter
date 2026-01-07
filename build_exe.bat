@echo off
REM Script para compilar jasper_reporter.py a ejecutable (.exe)
REM Genera un solo archivo .exe sin dependencias externas

echo ============================================
echo  JasperReporter - Compilador a EXE
echo ============================================
echo.

REM Verificar si Python está instalado
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python no esta instalado o no esta en el PATH
    pause
    exit /b 1
)

echo [1/4] Instalando dependencias...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

if errorlevel 1 (
    echo [ERROR] No se pudieron instalar las dependencias
    pause
    exit /b 1
)

echo.
echo [2/4] Limpiando compilaciones anteriores...
if exist "build" rmdir /s /q build
if exist "dist" rmdir /s /q dist
if exist "jasper_reporter.spec" del /q jasper_reporter.spec

echo.
echo [3/4] Compilando con PyInstaller...
pyinstaller --onefile ^
    --name jasper_reporter ^
    --console ^
    --clean ^
    --noupx ^
    jasper_reporter.py

if errorlevel 1 (
    echo [ERROR] La compilacion fallo
    pause
    exit /b 1
)

echo.
echo [4/4] Verificando resultado...
if exist "dist\jasper_reporter.exe" (
    echo.
    echo ============================================
    echo  COMPILACION EXITOSA!
    echo ============================================
    echo.
    echo El ejecutable esta en: dist\jasper_reporter.exe
    echo.
    echo Uso: jasper_reporter.exe script.ps1
    echo.
    echo Puedes copiar este .exe a cualquier ubicacion
    echo y ejecutarlo sin necesidad de Python instalado.
    echo.
) else (
    echo [ERROR] No se genero el ejecutable
    pause
    exit /b 1
)

pause
