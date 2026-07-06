# JasperServer Report Generator

Ejecutable Python para generar reportes PDF desde JasperServer sin usar PowerShell.

## ¿Qué hace?

Lee archivos `.ps1` (scripts PowerShell) que contienen configuraciones de reportes JasperServer, extrae los parámetros automáticamente y ejecuta la petición HTTP para generar y descargar el PDF.

## Ventajas

✅ **No requiere PowerShell** - Evita problemas de políticas de ejecución  
✅ **Portátil** - El .exe se puede ejecutar sin Python instalado  
✅ **Compatible** - Lee tus scripts .ps1 existentes sin modificarlos  
✅ **Múltiples reportes** - Funciona con cualquier script .ps1 que sigas el formato estándar  
✅ **Códigos de retorno** - Mantiene la compatibilidad con el script PowerShell original  

## Instalación

### Opción 1: Usar ejecutable pre-compilado (recomendado)

Descarga el ejecutable desde [Releases](../../releases) y úsalo directamente:
- `jasper_reporter_x64.exe` - Windows 64-bit
- `jasper_reporter_x86.exe` - Windows 32-bit

No requiere Python instalado.

### Opción 2: Compilar desde código fuente

```powershell
# Clonar repositorio
git clone https://github.com/tu-usuario/jasper-reporter.git
cd jasper-reporter

# Instalar dependencias
pip install -r requirements.txt

# Compilar ejecutable
.\build_exe.bat
```

El ejecutable se generará en: `dist\jasper_reporter.exe`

## Uso

### Básico

```powershell
jasper_reporter.exe C:\ruta\al\script.ps1
```

### Ejemplo con tu script actual

```powershell
jasper_reporter.exe C:\scripts\reporte_cheque.ps1
```

## Códigos de Retorno

| Código | Significado |
|--------|-------------|
| 0      | Éxito - PDF generado correctamente |
| 100    | Error al escribir el archivo PDF |
| 200    | Content-Type incorrecto (no es PDF) |
| 300    | Error HTTP o de conexión |

## Formato del Script PowerShell

El programa espera que tu script .ps1 contenga estas variables:

```powershell
$uri = 'http://servidor:puerto/jasperserver/flow.html'
$method = 'GET'
$headers = @{pp = 'tu_token_aqui'}
$body.Add("_flowId", "viewReportFlow")
$body.Add("ParamName", "valor")
# ... más parámetros ...
$outfile = 'C:\ruta\salida.pdf'
$ncopias = 1
```

`$ncopias` es opcional. Si es mayor a 0, el programa envía el PDF a impresión:

- Si existe impresora predeterminada, imprime directamente allí.
- Si no existe impresora predeterminada, solicita seleccionar una entre las disponibles.
- Usa `prnpdf.exe` como método preferente de impresión (si está disponible, compatible con Clarion).
- Luego intenta con `SumatraPDF.exe` si está disponible.
- Si ninguno está disponible o falla, usa método de respaldo de Windows.
- Para evitar bloqueos, las impresoras virtuales (PDF/XPS/OneNote/Fax, etc.) se omiten por defecto y se priorizan impresoras físicas.

## Estructura del Proyecto

```
jasper-reporter/
├── jasper_reporter.py         # Script principal
├── requirements.txt           # Dependencias Python
├── build_exe.bat             # Script de compilación simple
├── build_both.bat            # Compilación 32 y 64 bits
├── README.md                 # Esta documentación
├── LICENSE                   # Licencia MIT
├── COMPILACION_EXITOSA.md    # Reporte de compilación
├── INSTRUCCIONES_COMPILACION.md  # Guía detallada de compilación
└── GIT_SETUP.md              # Instrucciones para Git
```

## Distribución

Una vez compilado, puedes copiar `jasper_reporter.exe` a cualquier máquina Windows y ejecutarlo directamente, **sin necesidad de tener Python instalado**.

## Ejemplo de Salida

```
JasperServer Report Generator
==================================================
Leyendo script: C:\scripts\reporte.ps1

URI:     http://10.15.113.133:8080/jasperserver/flow.html
Method:  GET
Headers: 1 header(s)
Body:    6 parámetro(s)
Output:  C:\AFIPTEMP\IMP_CHEQUE001_20250806_0013.pdf

Generando reporte, por favor espere...
✓ Reporte generado exitosamente: C:\AFIPTEMP\IMP_CHEQUE001_20250806_0013.pdf

Código de salida: 0
```

## Notas Técnicas

- **Parser inteligente**: Extrae automáticamente variables de PowerShell usando expresiones regulares
- **Manejo robusto de errores**: Valida parámetros y captura excepciones
- **Timeout configurable**: 5 minutos por defecto para reportes grandes
- **Creación de directorios**: Crea automáticamente carpetas de salida si no existen
- **Mensaje de progreso**: Muestra aviso en pantalla mientras se genera el reporte
- **Manejo de Spooler**: Si la cola de impresión está detenida, informa y omite impresión sin cerrar el programa

## Autenticación

El programa intenta 3 métodos de autenticación en orden:

1. **Header PP** - Token de autenticación en el header (si existe en el script)
2. **Credenciales del script** - Variables `$username` y `$password` del .ps1
3. **Credenciales de respaldo** - `jasperadmin/jasperadmin` (hardcodeadas)

Esto asegura máxima compatibilidad con diferentes configuraciones de JasperServer.

## Soporte

Para problemas o preguntas, revisa que:
1. El script .ps1 tenga el formato correcto
2. El servidor JasperServer esté accesible
3. Las credenciales sean válidas
4. La ruta de salida tenga permisos de escritura

## Contribuciones

Las contribuciones son bienvenidas. Por favor:
1. Fork el proyecto
2. Crea una rama para tu feature (`git checkout -b feature/AmazingFeature`)
3. Commit tus cambios (`git commit -m 'Add some AmazingFeature'`)
4. Push a la rama (`git push origin feature/AmazingFeature`)
5. Abre un Pull Request

## Licencia

Este proyecto está bajo la Licencia MIT. Ver archivo [LICENSE](LICENSE) para más detalles.
