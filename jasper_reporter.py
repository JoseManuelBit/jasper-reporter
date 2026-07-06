#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
JasperServer Report Generator
Lee archivos PowerShell (.ps1) y ejecuta las peticiones HTTP a JasperServer
para generar reportes PDF sin necesidad de ejecutar PowerShell.

Uso: jasper_reporter.exe script.ps1
"""

import re
import sys
import os
import json
import time
import requests
import logging
import ctypes
import subprocess
from pathlib import Path
from datetime import datetime


def setup_logger(log_file='jasper_reporter.log'):
    """Configura el sistema de logging a archivo y consola"""
    
    # Crear directorio de logs si no existe
    log_path = Path(log_file)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    
    # Configurar formato del log
    log_format = '%(asctime)s - %(levelname)s - %(message)s'
    date_format = '%Y-%m-%d %H:%M:%S'
    
    # Configurar logging con modo 'w' para sobrescribir el log anterior
    # Esto evita que el archivo crezca indefinidamente
    logging.basicConfig(
        level=logging.INFO,
        format=log_format,
        datefmt=date_format,
        handlers=[
            logging.FileHandler(log_file, encoding='utf-8', mode='w'),  # mode='w' sobrescribe
            logging.StreamHandler(sys.stdout)
        ]
    )
    
    return logging.getLogger(__name__), log_file


logger, LOG_FILE = setup_logger()


class PowerShellParser:
    """Parser para extraer variables de scripts PowerShell"""
    
    def __init__(self, ps1_file):
        self.ps1_file = Path(ps1_file)
        self.uri = None
        self.method = 'GET'
        self.headers = {}
        self.body = {}
        self.outfile = None
        self.ncopias = 0
        self.username = None
        self.password = None
        
    def parse(self):
        """Lee y parsea el archivo PowerShell"""
        logger.info(f"Parseando archivo: {self.ps1_file}")
        
        if not self.ps1_file.exists():
            logger.error(f"Archivo no encontrado: {self.ps1_file}")
            raise FileNotFoundError(f"No se encuentra el archivo: {self.ps1_file}")
        
        content = self.ps1_file.read_text(encoding='utf-8')
        logger.debug(f"Archivo leído, tamaño: {len(content)} caracteres")
        
        # Extraer $uri
        uri_match = re.search(r"\$uri\s*=\s*['\"](.+?)['\"]", content)
        if uri_match:
            self.uri = uri_match.group(1)
            logger.info(f"URI encontrada: {self.uri}")
        
        # Extraer $method
        method_match = re.search(r"\$method\s*=\s*['\"](.+?)['\"]", content)
        if method_match:
            self.method = method_match.group(1)
            logger.info(f"Método HTTP: {self.method}")
        
        # Extraer $headers (formato @{key = 'value'})
        headers_match = re.search(r"\$headers\s*=\s*@\{(.+?)\}", content, re.DOTALL)
        if headers_match:
            headers_content = headers_match.group(1)
            for line in headers_content.split('\n'):
                header_item = re.search(r"(\w+)\s*=\s*['\"](.+?)['\"]", line)
                if header_item:
                    self.headers[header_item.group(1)] = header_item.group(2)
            logger.info(f"Headers extraídos: {len(self.headers)} header(s)")
        
        # Extraer $body.Add() statements
        body_adds = re.findall(r'\$body\.Add\(["\'](.+?)["\']\s*,\s*["\'](.+?)["\']\)', content)
        for key, value in body_adds:
            self.body[key] = value
        logger.info(f"Parámetros del body extraídos: {len(self.body)} parámetro(s)")
        logger.debug(f"Body params: {self.body}")
        
        # Extraer $outfile
        outfile_match = re.search(r"\$outfile\s*=\s*['\"](.+?)['\"]", content)
        if outfile_match:
            self.outfile = outfile_match.group(1)
            logger.info(f"Archivo de salida: {self.outfile}")

        # Extraer $ncopias (opcional)
        ncopias_match = re.search(r"\$ncopias\s*=\s*['\"]?(-?\d+)['\"]?", content)
        if ncopias_match:
            self.ncopias = int(ncopias_match.group(1))
            logger.info(f"Número de copias configurado: {self.ncopias}")
        
        # Extraer credenciales (si existen)
        username_match = re.search(r"\$username\s*=\s*['\"](.+?)['\"]", content)
        if username_match:
            self.username = username_match.group(1)
            logger.info(f"Usuario encontrado: {self.username}")
        
        password_match = re.search(r"\$password\s*=\s*['\"](.+?)['\"]", content)
        if password_match:
            self.password = password_match.group(1)
            logger.info("Contraseña encontrada: ***")
        
        return self
    
    def validate(self):
        """Valida que se hayan extraído los parámetros mínimos"""
        logger.info("Validando parámetros extraídos...")
        
        if not self.uri:
            logger.error("No se encontró la variable $uri en el script")
            raise ValueError("No se encontró la variable $uri en el script")
        if not self.outfile:
            logger.error("No se encontró la variable $outfile en el script")
            raise ValueError("No se encontró la variable $outfile en el script")
        
        logger.info("Validación exitosa")
        return True


def get_printers_info():
    """Obtiene impresoras físicas disponibles y la impresora predeterminada desde Windows"""
    command = (
        "Get-CimInstance Win32_Printer | "
        "Select-Object Name,Default,PortName | ConvertTo-Json -Compress"
    )

    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", command],
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='ignore',
            timeout=20,
            check=False
        )
    except Exception as e:
        logger.error(f"No se pudo consultar impresoras: {e}")
        return [], None

    if result.returncode != 0 or not result.stdout.strip():
        logger.warning("No se pudo obtener listado de impresoras")
        return [], None

    try:
        data = json.loads(result.stdout.strip())
    except Exception as e:
        logger.error(f"Error parseando listado de impresoras: {e}")
        return [], None

    if isinstance(data, dict):
        data = [data]

    physical_printers = []
    default_printer = None
    for item in data:
        name = item.get('Name')
        if not name:
            continue
        if item.get('Default'):
            default_printer = name
        if is_physical_printer(name, item.get('PortName')):
            physical_printers.append(name)

    return physical_printers, default_printer


def is_spooler_running():
    """Verifica si el servicio de cola de impresión de Windows está en ejecución"""
    command = "(Get-Service -Name Spooler).Status"

    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", command],
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='ignore',
            timeout=10,
            check=False
        )
    except Exception as e:
        logger.error(f"No se pudo consultar estado de Spooler: {e}")
        return False

    if result.returncode != 0:
        logger.warning("No se pudo determinar estado del servicio Spooler")
        return False

    status = (result.stdout or "").strip().lower()
    return status == 'running'


VIRTUAL_PRINTER_KEYWORDS = [
    'microsoft print to pdf',
    'microsoft xps document writer',
    'onenote',
    'fax',
    'nitro pdf',
    'snagit',
    'pdf',
    'xps',
    'print to file',
    'pdfcreator',
    'bullzip',
    'cutepdf',
    'dopdf',
    'adobe pdf',
    'virtual',
    'redirected',
]

VIRTUAL_PRINTER_PORT_KEYWORDS = [
    'portprompt:',
    'file:',
    'nul:',
    'xpsport:',
    'pdf:',
    'adobe',
    'send to onenote',
]


def is_virtual_printer_name(printer_name):
    """Detecta impresoras virtuales por nombre"""
    if not printer_name:
        return False
    normalized = printer_name.strip().lower()
    return any(keyword in normalized for keyword in VIRTUAL_PRINTER_KEYWORDS)


def is_virtual_printer_port(port_name):
    """Detecta impresoras virtuales por puerto de Windows"""
    if not port_name:
        return False
    normalized = str(port_name).strip().lower()
    return any(keyword in normalized for keyword in VIRTUAL_PRINTER_PORT_KEYWORDS)


def is_physical_printer(printer_name, port_name=None):
    """Indica si la impresora parece ser física y usable para imprimir"""
    return not is_virtual_printer_name(printer_name) and not is_virtual_printer_port(port_name)


def filter_physical_printers(printers):
    """Devuelve solo impresoras no virtuales (por nombre)"""
    return [printer for printer in printers if not is_virtual_printer_name(printer)]


def build_virtual_printer_skip_message(printer_name, pdf_path=None):
    """Construye un mensaje claro cuando la impresora objetivo es virtual"""
    lines = [
        f'La impresora "{printer_name}" es virtual.',
        "",
        "No se puede imprimir en impresoras virtuales (PDF, XPS, OneNote, Fax, etc.) "
        "porque pueden bloquear la aplicación.",
        "",
        "Configure una impresora física como predeterminada en Windows e intente nuevamente.",
    ]
    if pdf_path:
        lines.insert(
            0,
            f"El reporte se generó correctamente en:\n{pdf_path}\n"
        )
    return "\n".join(lines)


def build_printing_skipped_message(reporter, pdf_path):
    """Construye el mensaje final cuando la impresión fue omitida"""
    if reporter.virtual_printer_name:
        return build_virtual_printer_skip_message(reporter.virtual_printer_name, pdf_path)

    lines = [f"Reporte generado correctamente en la ruta:\n{pdf_path}\n"]
    if reporter.printing_skipped_reason:
        lines.append(reporter.printing_skipped_reason)
    else:
        lines.append("La impresión fue omitida.")
    return "\n".join(lines)


class ProgressNotifier:
    """Muestra una ventanita de estado usando PowerShell/WinForms sin bloquear el proceso principal"""

    def __init__(self, message, height=120):
        self.message = message
        self.height = height
        self.process = None

    def start(self):
        ps_script = (
            "Add-Type -AssemblyName System.Windows.Forms;"
            "Add-Type -AssemblyName System.Drawing;"
            "$form = New-Object System.Windows.Forms.Form;"
            "$form.Text = 'JasperReporter';"
            "$form.StartPosition = 'CenterScreen';"
            "$form.Size = New-Object System.Drawing.Size(420,"
            + str(self.height)
            + ");"
            "$form.TopMost = $true;"
            "$form.FormBorderStyle = 'FixedDialog';"
            "$form.MaximizeBox = $false;"
            "$form.MinimizeBox = $false;"
            "$label = New-Object System.Windows.Forms.Label;"
            "$label.Text = '" + self.message.replace("'", "''") + "';"
            "$label.AutoSize = $false;"
            "$label.TextAlign = 'MiddleCenter';"
            "$label.Dock = 'Fill';"
            "$label.Font = New-Object System.Drawing.Font('Segoe UI',11);"
            "$form.Controls.Add($label);"
            "[void]$form.ShowDialog();"
        )

        try:
            self.process = subprocess.Popen(
                [
                    "powershell",
                    "-NoProfile",
                    "-WindowStyle",
                    "Hidden",
                    "-Command",
                    ps_script
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
            time.sleep(0.2)
        except Exception as e:
            logger.warning(f"No se pudo mostrar ventanita de progreso: {e}")
            self.process = None

    def stop(self):
        if not self.process:
            return
        try:
            self.process.terminate()
            self.process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=2)
        except Exception:
            try:
                self.process.kill()
            except Exception:
                pass
        finally:
            self.process = None
            time.sleep(0.3)


def show_info_message(message, title="JasperReporter", icon="Information"):
    """Muestra un mensaje modal usando WinForms"""
    icon_names = {"Information", "Warning", "Error"}
    icon_type = icon if icon in icon_names else "Information"
    ps_script = (
        "Add-Type -AssemblyName System.Windows.Forms;"
        "[System.Windows.Forms.MessageBox]::Show('"
        + message.replace("'", "''")
        + "','"
        + title.replace("'", "''")
        + "',[System.Windows.Forms.MessageBoxButtons]::OK,[System.Windows.Forms.MessageBoxIcon]::"
        + icon_type
        + ") | Out-Null"
    )
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='ignore',
            timeout=30,
            check=False
        )
    except Exception as e:
        logger.warning(f"No se pudo mostrar mensaje informativo: {e}")


def run_powershell_dialog(ps_script, timeout=120):
    """Ejecuta un script PowerShell modal y devuelve la salida estándar"""
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='ignore',
            timeout=timeout,
            check=False
        )
        return (result.stdout or "").strip()
    except Exception as e:
        logger.warning(f"Error ejecutando diálogo PowerShell: {e}")
        return ""


def get_default_printer_status_text():
    """Devuelve texto descriptivo de la impresora predeterminada para mostrar al usuario"""
    _, default_printer = get_printers_info()
    if not default_printer:
        return "Impresora predeterminada: (ninguna configurada)"
    if is_virtual_printer_name(default_printer):
        return (
            f'Impresora predeterminada: "{default_printer}" '
            "(virtual - al imprimir deberá elegir otra)"
        )
    return f'Impresora predeterminada: "{default_printer}"'


def ask_print_or_preview(printer_status_text=None):
    """
    Pregunta al usuario si desea imprimir o ver el documento.
    Retorna 'print', 'preview' o None si cancela.
    """
    if not printer_status_text:
        printer_status_text = get_default_printer_status_text()

    question_text = "¿Qué desea hacer con el documento?".replace("'", "''")
    printer_text = printer_status_text.replace("'", "''")
    ps_script = (
        "Add-Type -AssemblyName System.Windows.Forms;"
        "Add-Type -AssemblyName System.Drawing;"
        "$form = New-Object System.Windows.Forms.Form;"
        "$form.Text = 'JasperReporter';"
        "$form.FormBorderStyle = 'FixedDialog';"
        "$form.MaximizeBox = $false;"
        "$form.MinimizeBox = $false;"
        "$form.StartPosition = 'CenterScreen';"
        "$form.ClientSize = New-Object System.Drawing.Size(520, 190);"
        "$label = New-Object System.Windows.Forms.Label;"
        f"$label.Text = '{question_text}';"
        "$label.AutoSize = $false;"
        "$label.Width = 480;"
        "$label.Height = 30;"
        "$label.Location = New-Object System.Drawing.Point(20, 15);"
        "$label.TextAlign = 'MiddleCenter';"
        "$label.Font = New-Object System.Drawing.Font('Segoe UI',11,[System.Drawing.FontStyle]::Bold);"
        "$form.Controls.Add($label);"
        "$printerLabel = New-Object System.Windows.Forms.Label;"
        f"$printerLabel.Text = '{printer_text}';"
        "$printerLabel.AutoSize = $false;"
        "$printerLabel.Width = 480;"
        "$printerLabel.Height = 45;"
        "$printerLabel.Location = New-Object System.Drawing.Point(20, 50);"
        "$printerLabel.TextAlign = 'MiddleCenter';"
        "$printerLabel.Font = New-Object System.Drawing.Font('Segoe UI',10);"
        "$form.Controls.Add($printerLabel);"
        "$btnPrint = New-Object System.Windows.Forms.Button;"
        "$btnPrint.Text = 'Imprimir';"
        "$btnPrint.Width = 110;"
        "$btnPrint.Location = New-Object System.Drawing.Point(50, 115);"
        "$btnPrint.Add_Click({ $form.Tag = 'print'; $form.Close(); });"
        "$form.Controls.Add($btnPrint);"
        "$btnView = New-Object System.Windows.Forms.Button;"
        "$btnView.Text = 'Ver documento';"
        "$btnView.Width = 110;"
        "$btnView.Location = New-Object System.Drawing.Point(180, 115);"
        "$btnView.Add_Click({ $form.Tag = 'preview'; $form.Close(); });"
        "$form.Controls.Add($btnView);"
        "$btnCancel = New-Object System.Windows.Forms.Button;"
        "$btnCancel.Text = 'Cancelar';"
        "$btnCancel.Width = 110;"
        "$btnCancel.Location = New-Object System.Drawing.Point(310, 115);"
        "$btnCancel.Add_Click({ $form.Tag = 'cancel'; $form.Close(); });"
        "$form.Controls.Add($btnCancel);"
        "$form.CancelButton = $btnCancel;"
        "[void]$form.ShowDialog();"
        "Write-Output $form.Tag"
    )
    choice = run_powershell_dialog(ps_script)
    if choice in ('print', 'preview'):
        return choice
    return None


def ask_user_for_printer_gui(physical_printers, virtual_printer_name=None):
    """Muestra un diálogo WinForms para elegir una impresora física"""
    physical_printers = filter_physical_printers(list(physical_printers or []))
    if not physical_printers:
        return None

    printers_json = json.dumps(physical_printers, ensure_ascii=False).replace("'", "''")
    if virtual_printer_name:
        label_text = (
            f'La impresora predeterminada "{virtual_printer_name}" es virtual '
            "y no puede usarse. Seleccione una impresora física:"
        ).replace("'", "''")
    else:
        label_text = "Seleccione la impresora:".replace("'", "''")

    ps_script = (
        "Add-Type -AssemblyName System.Windows.Forms;"
        "Add-Type -AssemblyName System.Drawing;"
        f"$printers = '{printers_json}' | ConvertFrom-Json;"
        "$form = New-Object System.Windows.Forms.Form;"
        "$form.Text = 'Seleccionar impresora';"
        "$form.FormBorderStyle = 'FixedDialog';"
        "$form.MaximizeBox = $false;"
        "$form.MinimizeBox = $false;"
        "$form.StartPosition = 'CenterScreen';"
        "$form.ClientSize = New-Object System.Drawing.Size(480, 210);"
        "$label = New-Object System.Windows.Forms.Label;"
        f"$label.Text = '{label_text}';"
        "$label.AutoSize = $false;"
        "$label.Width = 440;"
        "$label.Height = 60;"
        "$label.Location = New-Object System.Drawing.Point(20, 15);"
        "$form.Controls.Add($label);"
        "$combo = New-Object System.Windows.Forms.ComboBox;"
        "$combo.DropDownStyle = 'DropDownList';"
        "$combo.Width = 440;"
        "$combo.Location = New-Object System.Drawing.Point(20, 85);"
        "foreach ($printer in $printers) { [void]$combo.Items.Add($printer) };"
        "if ($combo.Items.Count -gt 0) { $combo.SelectedIndex = 0 };"
        "$form.Controls.Add($combo);"
        "$btnOk = New-Object System.Windows.Forms.Button;"
        "$btnOk.Text = 'Imprimir';"
        "$btnOk.Width = 100;"
        "$btnOk.Location = New-Object System.Drawing.Point(240, 140);"
        "$btnOk.Add_Click({ if ($combo.SelectedItem) { $form.Tag = $combo.SelectedItem.ToString(); $form.Close() } });"
        "$form.Controls.Add($btnOk);"
        "$btnCancel = New-Object System.Windows.Forms.Button;"
        "$btnCancel.Text = 'Cancelar';"
        "$btnCancel.Width = 100;"
        "$btnCancel.Location = New-Object System.Drawing.Point(360, 140);"
        "$btnCancel.Add_Click({ $form.Close() });"
        "$form.Controls.Add($btnCancel);"
        "$form.AcceptButton = $btnOk;"
        "[void]$form.ShowDialog();"
        "Write-Output $form.Tag"
    )
    selected = run_powershell_dialog(ps_script)
    return selected or None


def open_pdf_document(pdf_path):
    """Abre el PDF con la aplicación predeterminada de Windows"""
    abs_pdf_path = str(Path(pdf_path).resolve())
    if not Path(abs_pdf_path).exists():
        logger.error(f"No existe el archivo PDF para abrir: {abs_pdf_path}")
        print(f"✗ No se encontró el archivo PDF: {abs_pdf_path}")
        return False

    try:
        os.startfile(abs_pdf_path)
        logger.info(f"Documento abierto en visor predeterminado: {abs_pdf_path}")
        print(f"✓ Documento abierto: {abs_pdf_path}")
        return True
    except Exception as e:
        logger.error(f"Error al abrir el documento: {e}", exc_info=True)
        print(f"✗ No se pudo abrir el documento: {e}")
        return False


def resolve_printer_for_printing(reporter):
    """
    Determina la impresora física a usar.
    Si la predeterminada es virtual, solicita selección mediante diálogo.
    """
    if not is_spooler_running():
        reporter.printing_skipped_reason = (
            "El servicio Cola de impresión (Spooler) está detenido."
        )
        print("⚠ El servicio Cola de impresión (Spooler) está detenido. Se omite la impresión.")
        logger.warning("Spooler detenido. Se omite impresión.")
        return None

    physical_printers, default_printer = get_printers_info()

    if not physical_printers:
        reporter.no_physical_printers = True
        reporter.printing_skipped_reason = "No se encontraron impresoras físicas disponibles."
        print("✗ No hay impresoras físicas disponibles. Se omite la impresión.")
        logger.warning("No hay impresoras físicas disponibles para imprimir")
        return None

    if default_printer and not is_virtual_printer_name(default_printer):
        print(f"Impresora predeterminada detectada: {default_printer}")
        logger.info(f"Impresora predeterminada: {default_printer}")
        return default_printer

    if default_printer and is_virtual_printer_name(default_printer):
        reporter.virtual_printer_name = default_printer
        print(f"⚠ La impresora predeterminada \"{default_printer}\" es virtual.")
        logger.warning(f"Impresora predeterminada virtual: {default_printer}")
        selected = ask_user_for_printer_gui(physical_printers, default_printer)
        if selected:
            reporter.virtual_printer_name = None
            reporter.printing_skipped_reason = None
        else:
            reporter.printing_skipped_reason = (
                f'No se seleccionó impresora física. '
                f'La predeterminada "{default_printer}" es virtual.'
            )
        return selected

    print("No se detectó impresora predeterminada. Se solicitará selección.")
    selected = ask_user_for_printer_gui(physical_printers)
    if not selected:
        reporter.printing_skipped_reason = "No se seleccionó impresora física."
    return selected


def process_document_after_generation(reporter):
    """Pregunta imprimir o ver, y ejecuta la acción elegida por el usuario"""
    printer_status = get_default_printer_status_text()
    choice = ask_print_or_preview(printer_status)
    if choice is None:
        print("Operación cancelada por el usuario.")
        logger.info("Usuario canceló la acción post-generación")
        return

    if choice == 'preview':
        open_pdf_document(reporter.outfile)
        return

    reporter.user_chose_print = True
    copies = reporter.ncopias if reporter.ncopias > 0 else 1
    logger.info(f"Usuario eligió imprimir {copies} copia(s)")

    selected_printer = resolve_printer_for_printing(reporter)
    if not selected_printer:
        print("✗ No se seleccionó impresora. Se omite la impresión.")
        logger.warning("Impresión omitida: no hay impresora seleccionada")
        return

    print(f"Enviando {copies} copia(s) a impresora: {selected_printer}")
    printing_notifier = ProgressNotifier(
        f"Imprimiendo...\n\nImpresora:\n{selected_printer}",
        height=150
    )
    printing_notifier.start()
    try:
        printed_ok = print_pdf_windows(
            pdf_path=reporter.outfile,
            copies=copies,
            printer_name=selected_printer
        )
    finally:
        printing_notifier.stop()

    if printed_ok:
        reporter.printing_skipped_reason = None
        print("✓ Documento enviado a impresión")
        logger.info("Documento enviado a impresión correctamente")
    else:
        reporter.printing_skipped_reason = "No se pudo enviar el documento a impresión."
        print("✗ No se pudo enviar el documento a impresión")
        logger.error("Falló el envío del documento a impresión")


def looks_like_missing_report(status_code, response_text, response_headers=None):
    """Detecta si la respuesta sugiere que el reporte/plantilla no existe"""
    if status_code == 404:
        return True

    if response_headers:
        jasper_error = str(response_headers.get('JasperServerError', '')).strip().lower()
        if jasper_error == 'true':
            return True

    if not response_text:
        return False

    lowered = response_text.lower()
    patterns = [
        'resource not found',
        'report unit',
        'reportunit',
        'not found',
        'does not exist',
        'no existe',
        'jasperservererrorpage',
        'jasperreports server error page',
        'jasperserver error page',
        'resource is not available',
        'could not find',
        'unable to locate'
    ]

    return any(pattern in lowered for pattern in patterns)


def find_sumatra_exe():
    """Busca SumatraPDF.exe en ubicaciones comunes"""
    candidates = []

    # 1) Misma carpeta del ejecutable/script
    current_exe_dir = Path(sys.executable).resolve().parent
    current_script_dir = Path(__file__).resolve().parent
    candidates.append(current_exe_dir / 'SumatraPDF.exe')
    candidates.append(current_script_dir / 'SumatraPDF.exe')

    # 2) Ubicaciones típicas de instalación
    candidates.extend([
        Path(r"C:\Program Files\SumatraPDF\SumatraPDF.exe"),
        Path(r"C:\Program Files (x86)\SumatraPDF\SumatraPDF.exe")
    ])

    for candidate in candidates:
        if candidate.exists():
            return str(candidate)

    return None


def find_prnpdf_exe():
    """Busca prnpdf.exe en ubicaciones comunes"""
    candidates = []

    current_exe_dir = Path(sys.executable).resolve().parent
    current_script_dir = Path(__file__).resolve().parent
    current_working_dir = Path.cwd().resolve()

    candidates.append(current_exe_dir / 'prnpdf.exe')
    candidates.append(current_script_dir / 'prnpdf.exe')
    candidates.append(current_working_dir / 'prnpdf.exe')

    clarion_root = os.environ.get('CLARION_ROOT')
    if clarion_root:
        candidates.append(Path(clarion_root) / 'prnpdf.exe')

    for candidate in candidates:
        if candidate.exists():
            return str(candidate)

    return None


def print_pdf_with_prnpdf(pdf_path, copies=1, printer_name=None):
    """Imprime PDF usando prnpdf.exe (compatibilidad con entornos Clarion)"""
    prnpdf_exe = find_prnpdf_exe()
    if not prnpdf_exe:
        logger.info("prnpdf.exe no encontrado.")
        return False

    command = [prnpdf_exe]
    if printer_name:
        command.extend(["-print-to", printer_name])
    command.extend(["-print-settings", f"{copies}x", "-silent", str(pdf_path)])

    logger.info(f"Imprimiendo con prnpdf.exe: {prnpdf_exe}")
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='ignore',
            timeout=120,
            check=False
        )
        if result.returncode == 0:
            logger.info("prnpdf.exe envió el trabajo de impresión correctamente")
            return True

        logger.error(
            f"prnpdf.exe devolvió código {result.returncode}. "
            f"stdout='{(result.stdout or '').strip()}', stderr='{(result.stderr or '').strip()}'"
        )
        return False
    except Exception as e:
        logger.error(f"Error ejecutando prnpdf.exe: {e}", exc_info=True)
        return False


def print_pdf_with_sumatra(pdf_path, copies=1, printer_name=None):
    """Imprime PDF usando SumatraPDF (más estable en entornos RDP)"""
    sumatra_exe = find_sumatra_exe()
    if not sumatra_exe:
        logger.info("SumatraPDF no encontrado. Se usará fallback de Windows.")
        return False

    command = [sumatra_exe]
    if printer_name:
        command.extend(["-print-to", printer_name])
    command.extend(["-print-settings", f"{copies}x", "-silent", str(pdf_path)])

    logger.info(f"Imprimiendo con SumatraPDF: {sumatra_exe}")
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='ignore',
            timeout=120,
            check=False
        )
        if result.returncode == 0:
            logger.info("SumatraPDF envió el trabajo de impresión correctamente")
            return True

        logger.error(
            f"SumatraPDF devolvió código {result.returncode}. "
            f"stdout='{(result.stdout or '').strip()}', stderr='{(result.stderr or '').strip()}'"
        )
        return False
    except Exception as e:
        logger.error(f"Error ejecutando SumatraPDF: {e}", exc_info=True)
        return False


def print_pdf_windows(pdf_path, copies=1, printer_name=None):
    """Envía un PDF a impresión (prnpdf -> SumatraPDF -> ShellExecute)"""
    if copies <= 0:
        return True

    abs_pdf_path = str(Path(pdf_path).resolve())
    if not Path(abs_pdf_path).exists():
        logger.error(f"No existe el archivo PDF para imprimir: {abs_pdf_path}")
        return False

    if printer_name and is_virtual_printer_name(printer_name):
        logger.warning(f"Impresora virtual detectada y omitida: {printer_name}")
        print(f"✗ La impresora \"{printer_name}\" es virtual. No se puede imprimir en ella.")
        return False

    # Intento preferente 1: prnpdf.exe
    if print_pdf_with_prnpdf(abs_pdf_path, copies=copies, printer_name=printer_name):
        return True

    # Intento preferente 2: SumatraPDF
    if print_pdf_with_sumatra(abs_pdf_path, copies=copies, printer_name=printer_name):
        return True

    verb = "printto" if printer_name else "print"
    params = f'"{printer_name}"' if printer_name else None

    for _ in range(copies):
        try:
            result = ctypes.windll.shell32.ShellExecuteW(None, verb, abs_pdf_path, params, None, 0)
            if result <= 32:
                logger.error(f"Error al enviar a impresión. Código ShellExecute: {result}")
                return False
            time.sleep(1)
        except Exception as e:
            logger.error(f"Excepción al enviar a impresión: {e}", exc_info=True)
            return False

    return True


class JasperReporter:
    """Cliente para generar reportes desde JasperServer"""
    
    # Códigos de retorno (compatibles con el script PowerShell original)
    SUCCESS = 0
    FILE_WRITE_ERROR = 100
    WRONG_CONTENT_TYPE = 200
    HTTP_ERROR = 300
    
    # Credenciales de respaldo (hardcodeadas en el ejecutable)
    FALLBACK_USERNAME = 'jasperadmin'
    FALLBACK_PASSWORD = 'jasperadmin'
    
    def __init__(self, uri, method, headers, body, outfile, username=None, password=None, ncopias=0):
        self.uri = uri
        self.method = method
        self.headers = headers
        self.body = body
        self.outfile = Path(outfile)
        self.username = username
        self.password = password
        self.ncopias = ncopias
        self.no_physical_printers = False
        self.printing_skipped_reason = None
        self.virtual_printer_name = None
        self.user_chose_print = False
        self.missing_report_detected = False
        report_unit = str(self.body.get('reportUnit', '')).strip()
        parent_folder = str(self.body.get('ParentFolderUri', '')).strip()
        requested_target = report_unit if report_unit else '(no informado en el script)'

        self.missing_report_message = (
            "La plantilla o el reporte no existe o no está configurado.\n\n"
            f"Plantilla solicitada: {requested_target}\n"
            f"Carpeta: {parent_folder if parent_folder else '(no informada)'}\n\n"
            "Verifica reportUnit y ParentFolderUri en JasperStudio/JasperServer."
        )
    
    def generate_report(self):
        """
        Ejecuta la petición HTTP y guarda el reporte
        Retorna códigos de estado compatibles con PowerShell
        """
        logger.info("=" * 60)
        logger.info("Iniciando generación de reporte")
        logger.info(f"URI: {self.uri}")
        logger.info(f"Método: {self.method}")
        logger.info(f"Timeout: 300 segundos")
        
        # Intentar primero con header pp, luego con credenciales
        attempts = []
        
        # INTENTO 1: Con header pp (si existe)
        if self.headers:
            attempts.append({
                'name': 'Header PP',
                'use_auth': False,
                'username': None,
                'password': None
            })
        
        # INTENTO 2: Con credenciales del script (si existen)
        if self.username and self.password:
            attempts.append({
                'name': 'Credenciales del script',
                'use_auth': True,
                'username': self.username,
                'password': self.password
            })
        
        # INTENTO 3: Con credenciales de respaldo hardcodeadas (siempre disponible)
        attempts.append({
            'name': 'Credenciales de respaldo (hardcodeadas)',
            'use_auth': True,
            'username': self.FALLBACK_USERNAME,
            'password': self.FALLBACK_PASSWORD
        })
        
        # Intentar cada método
        for attempt_num, attempt in enumerate(attempts, 1):
            logger.info(f"\n{'='*60}")
            logger.info(f"INTENTO {attempt_num}/{len(attempts)}: {attempt['name']}")
            logger.info(f"{'='*60}")
            
            result = self._try_generate_report(
                use_auth=attempt['use_auth'],
                username=attempt.get('username'),
                password=attempt.get('password')
            )
            
            if result == self.SUCCESS:
                logger.info(f"✓ Éxito con: {attempt['name']}")
                return result
            else:
                logger.warning(f"✗ Falló con: {attempt['name']} (código: {result})")
                if attempt_num < len(attempts):
                    logger.info("Intentando siguiente método...")
        
        logger.error("Todos los métodos de autenticación fallaron")
        print("✗ No se pudo generar el reporte con ningún método de autenticación")
        return result  # Retorna el último código de error
    
    def _try_generate_report(self, use_auth=False, username=None, password=None):
        """Intenta generar el reporte con o sin autenticación básica"""
        
        try:
            # Crear sesión para manejar cookies y redirects
            session = requests.Session()
            
            # Configurar autenticación básica si se solicita
            if use_auth and username and password:
                logger.info(f"Usando autenticación HTTP básica con usuario: {username}")
                session.auth = (username, password)
            else:
                logger.info("Usando solo headers (sin autenticación básica)")
            
            # PASO 1: Obtener el flow execution key inicial (si es necesario)
            logger.info("PASO 1: Obteniendo flow execution key...")
            logger.debug(f"Headers que se enviarán: {self.headers}")
            
            initial_response = session.get(
                url=self.uri,
                headers=self.headers,
                timeout=30,
                allow_redirects=True
            )
            
            logger.info(f"Respuesta inicial - HTTP Status: {initial_response.status_code}")
            logger.info(f"URL después de redirect: {initial_response.url}")
            
            # Si el PASO 1 falla, registrar el error
            if initial_response.status_code >= 400:
                logger.error(f"ERROR {initial_response.status_code} en PASO 1: JasperServer rechazó la petición inicial")
                if initial_response.status_code == 401:
                    logger.error("Error 401: Autenticación requerida o credenciales inválidas")
                elif initial_response.status_code == 403:
                    logger.error("Error 403: Acceso prohibido - el usuario no tiene permisos")
                elif initial_response.status_code == 500:
                    logger.error("Error 500: Error interno del servidor JasperServer")
                # No retornar aún, continuar para guardar el debug
                # return self.HTTP_ERROR
            
            # Intentar extraer flowExecutionKey de la respuesta
            flow_key_match = re.search(r'_flowExecutionKey["\']?\s*[:=]\s*["\']?([^"\'>\s]+)', initial_response.text)
            if flow_key_match:
                flow_execution_key = flow_key_match.group(1)
                logger.info(f"Flow execution key obtenido: {flow_execution_key}")
                self.body['_flowExecutionKey'] = flow_execution_key
            else:
                logger.warning("No se pudo extraer _flowExecutionKey, continuando sin él")
            
            # PASO 2: Realizar petición con los parámetros del reporte
            logger.info("PASO 2: Solicitando generación del reporte...")
            logger.debug(f"Headers: {self.headers}")
            logger.debug(f"Body/Params completo: {self.body}")
            
            response = session.post(
                url=self.uri,
                headers=self.headers,
                data=self.body,  # form-encoded data
                timeout=300,
                allow_redirects=True
            )
            
            status_code = response.status_code
            logger.info(f"URL final (después de redirects): {response.url}")
            logger.info(f"Respuesta recibida - HTTP Status: {status_code}")
            logger.info(f"Headers de respuesta: {dict(response.headers)}")
            
            # Verificar si hubo error HTTP antes de continuar
            if status_code >= 400:
                logger.error(f"Error HTTP {status_code} en PASO 2")
                if status_code == 401:
                    logger.error("Autenticación fallida - credenciales incorrectas")
                elif status_code == 403:
                    logger.error("Acceso denegado - usuario sin permisos")
                elif status_code == 404:
                    logger.error("No encontrado - verifica la ruta del reporte")
                elif status_code == 500:
                    logger.error("Error interno del servidor JasperServer")

                if looks_like_missing_report(status_code, response.text, response.headers):
                    self.missing_report_detected = True
                    logger.error("La plantilla o el reporte no existe o no está configurado")
                    print("✗ La plantilla o el reporte no existe o no está configurado.")
                    print(f"✗ Plantilla solicitada: {self.body.get('reportUnit', '(no informada)')}")
                    print("✗ Verifica reportUnit y ParentFolderUri en JasperStudio/JasperServer.")
            
            # SIEMPRE guardar la respuesta para análisis (temporal para debug)
            debug_file = self.outfile.parent / f"response_debug_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html"
            try:
                self.outfile.parent.mkdir(parents=True, exist_ok=True)
                debug_file.write_bytes(response.content)
                logger.info(f"Respuesta completa guardada en: {debug_file}")
                # print(f"ℹ Debug: Respuesta guardada en: {debug_file}")
            except Exception as e:
                logger.warning(f"No se pudo guardar archivo debug: {e}")
            
            if status_code == 200:
                # Verificar Content-Type
                content_type = response.headers.get('Content-Type', '')
                logger.info(f"Content-Type: {content_type}")
                
                # Vista previa del contenido
                try:
                    if 'text' in content_type or 'html' in content_type:
                        preview = response.text[:1000]
                        logger.info(f"Vista previa (primeros 1000 chars):\n{preview}\n{'='*60}")
                except:
                    pass
                
                if 'application/pdf' in content_type:
                    try:
                        # Crear directorio si no existe
                        self.outfile.parent.mkdir(parents=True, exist_ok=True)
                        logger.info(f"Directorio de salida verificado: {self.outfile.parent}")
                        
                        # Escribir archivo PDF
                        file_size = len(response.content)
                        logger.info(f"Escribiendo archivo PDF ({file_size} bytes)...")
                        self.outfile.write_bytes(response.content)
                        
                        logger.info(f"✓ Reporte generado exitosamente: {self.outfile}")
                        print(f"✓ Reporte generado exitosamente: {self.outfile}")
                        
                        # Eliminar TODOS los archivos debug si el PDF se generó correctamente
                        try:
                            # Eliminar archivos response_debug_*.html
                            for debug in self.outfile.parent.glob('response_debug_*.html'):
                                debug.unlink()
                                logger.info(f"Archivo debug eliminado: {debug.name}")
                            
                            # Eliminar archivos error_response_*.html
                            for error in self.outfile.parent.glob('error_response_*.html'):
                                error.unlink()
                                logger.info(f"Archivo de error eliminado: {error.name}")
                        except Exception as e:
                            logger.warning(f"No se pudieron eliminar archivos temporales: {e}")
                        
                        return self.SUCCESS
                    
                    except Exception as e:
                        logger.error(f"Error al escribir el archivo: {e}", exc_info=True)
                        print(f"✗ Error al escribir el archivo: {e}")
                        return self.FILE_WRITE_ERROR
                else:
                    # Guardar respuesta para análisis
                    error_file = self.outfile.parent / f"error_response_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html"
                    try:
                        error_file.write_bytes(response.content)
                        logger.warning(f"Respuesta guardada en: {error_file}")
                        print(f"ℹ Respuesta del servidor guardada en: {error_file}")
                    except:
                        pass

                    if looks_like_missing_report(status_code, response.text, response.headers):
                        self.missing_report_detected = True
                        logger.error("La plantilla o el reporte no existe o no está configurado")
                        print("✗ La plantilla o el reporte no existe o no está configurado.")
                        print(f"✗ Plantilla solicitada: {self.body.get('reportUnit', '(no informada)')}")
                        print("✗ Verifica reportUnit y ParentFolderUri en JasperStudio/JasperServer.")
                        return self.HTTP_ERROR
                    
                    logger.warning(f"Content-Type incorrecto: '{content_type}' (se esperaba 'application/pdf')")
                    logger.warning(f"Tamaño de respuesta: {len(response.content)} bytes")
                    
                    # Intentar mostrar primeras líneas si es texto
                    try:
                        preview = response.text[:500]
                        logger.warning(f"Vista previa de la respuesta:\n{preview}")
                    except:
                        pass
                    
                    print(f"✗ Content-Type incorrecto: '{content_type}' (se esperaba 'application/pdf')")
                    print(f"✗ El servidor no devolvió un PDF. Revisa el archivo de error guardado.")
                    return self.WRONG_CONTENT_TYPE
            else:
                if looks_like_missing_report(status_code, response.text, response.headers):
                    self.missing_report_detected = True
                    logger.error("La plantilla o el reporte no existe o no está configurado")
                    print("✗ La plantilla o el reporte no existe o no está configurado.")
                    print(f"✗ Plantilla solicitada: {self.body.get('reportUnit', '(no informada)')}")
                    print("✗ Verifica reportUnit y ParentFolderUri en JasperStudio/JasperServer.")
                    return self.HTTP_ERROR

                logger.error(f"Error HTTP {status_code}: {response.reason}")
                print(f"✗ Error HTTP {status_code}: {response.reason}")
                return self.HTTP_ERROR
        
        except requests.exceptions.Timeout as e:
            logger.error(f"Timeout: La petición excedió los 300 segundos - {e}")
            print(f"✗ Timeout: La petición excedió los 300 segundos")
            return self.HTTP_ERROR
        
        except requests.exceptions.ConnectionError as e:
            logger.error(f"Error de conexión: No se pudo conectar al servidor - {e}")
            print(f"✗ Error de conexión: No se pudo conectar al servidor")
            return self.HTTP_ERROR
        
        except requests.exceptions.RequestException as e:
            logger.error(f"Error de petición HTTP: {e}", exc_info=True)
            print(f"✗ Error de conexión: {e}")
            return self.HTTP_ERROR
        
        except Exception as e:
            logger.error(f"Error inesperado: {e}", exc_info=True)
            print(f"✗ Error inesperado: {e}")
            return self.HTTP_ERROR


def main():
    """Función principal"""
    
    logger.info("=" * 70)
    logger.info("JasperServer Report Generator - Iniciando")
    logger.info(f"Fecha/Hora: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("=" * 70)
    
    # Verificar argumentos
    if len(sys.argv) < 2:
        logger.warning("No se proporcionó archivo .ps1 como argumento")
        print("Uso: jasper_reporter.exe <archivo.ps1>")
        print("\nEjemplo:")
        print("  jasper_reporter.exe C:\\scripts\\reporte.ps1")
        return 1
    
    ps1_file = sys.argv[1]
    logger.info(f"Argumento recibido: {ps1_file}")
    
    print(f"JasperServer Report Generator")
    print(f"{'=' * 50}")
    print(f"Leyendo script: {ps1_file}\n")
    
    try:
        # Parsear archivo PowerShell
        logger.info("Iniciando parser de PowerShell...")
        parser = PowerShellParser(ps1_file)
        parser.parse()
        parser.validate()
        
        print(f"URI:     {parser.uri}")
        print(f"Method:  {parser.method}")
        print(f"Headers: {len(parser.headers)} header(s)")
        print(f"Body:    {len(parser.body)} parámetro(s)")
        print(f"Output:  {parser.outfile}\n")
        print(f"Copias:  {parser.ncopias}\n")
        
        # Generar reporte
        print("Generando reporte, por favor espere...")
        logger.info("Iniciando generación de reporte...")

        notifier = ProgressNotifier("Generando reporte, por favor espere...")
        notifier.start()

        reporter = JasperReporter(
            uri=parser.uri,
            method=parser.method,
            headers=parser.headers,
            body=parser.body,
            outfile=parser.outfile,
            username=parser.username,
            password=parser.password,
            ncopias=parser.ncopias
        )

        try:
            exit_code = reporter.generate_report()
        finally:
            notifier.stop()

        if exit_code == 0:
            try:
                process_document_after_generation(reporter)
            except Exception as e:
                print("✗ Ocurrió un error al procesar el documento, pero el PDF se generó correctamente.")
                logger.error(f"Error inesperado post-generación: {e}", exc_info=True)

        if exit_code != 0 and reporter.missing_report_detected:
            show_info_message(reporter.missing_report_message)

        if exit_code == 0 and reporter.user_chose_print and (
            reporter.no_physical_printers or reporter.printing_skipped_reason
        ):
            show_info_message(
                build_printing_skipped_message(reporter, parser.outfile),
                title="Impresión no realizada",
                icon="Warning" if reporter.virtual_printer_name else "Information",
            )
        
        logger.info(f"Proceso finalizado con código: {exit_code}")
        logger.info("=" * 70)
        
        # Si todo salió bien, eliminar el archivo de log
        if exit_code == 0:
            try:
                # Cerrar y remover todos los handlers del logger
                logging.shutdown()
                
                # Eliminar archivo de log
                log_path = Path(LOG_FILE)
                if log_path.exists():
                    log_path.unlink()
                    print("✓ Archivos temporales eliminados")
            except Exception as e:
                # Silenciar el error - no es crítico
                pass
        
        print(f"\nCódigo de salida: {exit_code}")
        return exit_code
    
    except FileNotFoundError as e:
        logger.error(f"Archivo no encontrado: {e}")
        print(f"✗ Error: {e}")
        return 1
    
    except ValueError as e:
        logger.error(f"Error de validación: {e}")
        print(f"✗ Error de parsing: {e}")
        return 1
    
    except Exception as e:
        logger.error(f"Error inesperado en main: {e}", exc_info=True)
        print(f"✗ Error inesperado: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
