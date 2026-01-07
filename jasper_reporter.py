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
import requests
import logging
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
    
    def __init__(self, uri, method, headers, body, outfile, username=None, password=None):
        self.uri = uri
        self.method = method
        self.headers = headers
        self.body = body
        self.outfile = Path(outfile)
        self.username = username
        self.password = password
    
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
        
        # Generar reporte
        print("Generando reporte...")
        logger.info("Iniciando generación de reporte...")
        reporter = JasperReporter(
            uri=parser.uri,
            method=parser.method,
            headers=parser.headers,
            body=parser.body,
            outfile=parser.outfile,
            username=parser.username,
            password=parser.password
        )
        
        exit_code = reporter.generate_report()
        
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
