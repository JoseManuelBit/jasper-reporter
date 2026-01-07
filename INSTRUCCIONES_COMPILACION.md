# Instrucciones de Compilación - JasperReporter

## Ejecutables Actuales (FUNCIONANDO)
- **jasper.exe** (64-bit, ~12 MB) - Probado y funcionando correctamente
- **jasper32b.exe** (32-bit, ~10 MB) - Probado y funcionando correctamente

Ambos ejecutables están listos para distribuir y se han probado exitosamente con:
- ScriptPowerpr_460883392011J.ps1 (con autenticación jasperadmin)
- Generan PDFs correctamente en C:\AFIPTEMP\
- Exit code: 0 (éxito)
- Fecha de última compilación: 11 de diciembre de 2025

## Recomendación
**NO es necesario recompilar** - Los ejecutables actuales funcionan perfectamente.

Si necesitas hacer cambios al código, sigue estas instrucciones:

## Compilación 64-bit

```powershell
# Activar entorno virtual 64-bit
.\.venv\Scripts\Activate.ps1

# Compilar
pyinstaller --onefile --console --name jasper jasper_reporter.py

# El ejecutable queda en: dist\jasper.exe
```

## Compilación 32-bit

**IMPORTANTE**: Usar PyInstaller 6.16.0 en lugar de 6.17.0 (la versión 6.17.0 tiene problemas con el bootloader de 32-bit en Windows).

### Preparación (una sola vez)
```powershell
# Instalar PyInstaller 6.16.0 en Python 32-bit
C:\Python313-32\python.exe -m pip install pyinstaller==6.16.0 requests
```

### Compilación
```powershell
# Compilar versión 32-bit
C:\Python313-32\python.exe -m PyInstaller --onefile --console --name jasper32b jasper_reporter.py

# El ejecutable queda en: dist\jasper32b.exe
```

### Si hay errores de hash en pip
Si aparece error "THESE PACKAGES DO NOT MATCH THE HASHES FROM THE REQUIREMENTS FILE":

```powershell
# Limpiar variable de entorno problemática
Remove-Item env:PIP_NO_BINARY -ErrorAction SilentlyContinue

# Usar versión 6.16.0 que funciona correctamente
C:\Python313-32\python.exe -m pip install --no-cache-dir pyinstaller==6.16.0
```

## Problema Conocido: PyInstaller 6.17.0 en 32-bit

Al usar PyInstaller 6.17.0 en Python 32-bit, aparece:
```
Fatal error: PyInstaller does not include a pre-compiled bootloader for your platform.
```

**Causa**: PyInstaller 6.17.0 tiene un problema con el bootloader de 32-bit en Windows.

**Solución**: Usar PyInstaller 6.16.0 en lugar de 6.17.0:
```powershell
C:\Python313-32\python.exe -m pip install pyinstaller==6.16.0
```

## Problema Conocido: Error de Hash en pip (RESUELTO)

Si aparece error al instalar paquetes en Python 32-bit:
```
ERROR: THESE PACKAGES DO NOT MATCH THE HASHES FROM THE REQUIREMENTS FILE
Expected sha256 ce0be227... Got e3b0c44298...
```

**Causa**: Variable de entorno `PIP_NO_BINARY` configurada incorrectamente.

**Solución**:
```powershell
Remove-Item env:PIP_NO_BINARY -ErrorAction SilentlyContinue
C:\Python313-32\python.exe -m pip install --no-cache-dir pyinstaller==6.16.0
```

## Verificar Funcionamiento

```powershell
# Probar ejecutable 64-bit
.\jasper.exe ScriptPowerpr_460883392011J.ps1

# Probar ejecutable 32-bit  
.\jasper32b.exe ScriptPowerpr_460883392011J.ps1

# Debe generar PDF en C:\AFIPTEMP\ y exit code 0
```

## Credenciales Hardcodeadas
Los ejecutables tienen credenciales de respaldo incorporadas:
- Usuario: jasperadmin
- Contraseña: jasperadmin

Estas NO son visibles para los usuarios finales (están compiladas en el .exe).

## Distribución
Los ejecutables son standalone - no requieren Python instalado en las máquinas de usuarios:
- **jasper.exe** → Para Windows 64-bit
- **jasper32b.exe** → Para Windows 32-bit

## Logs
Los ejecutables generan logs automáticamente:
- `jasper_reporter_{timestamp}.log` → Se crea durante ejecución
- Se BORRA automáticamente si todo termina bien (exit code 0)
- Se CONSERVA si hay errores (para debugging)
