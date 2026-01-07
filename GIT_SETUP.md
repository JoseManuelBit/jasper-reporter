# Instrucciones para Git

## Inicializar repositorio (primera vez)

```bash
git init
git add .
git commit -m "Initial commit: JasperReporter v1.0"
```

## Crear repositorio en GitHub/GitLab

1. Crea un nuevo repositorio en GitHub/GitLab
2. NO inicialices con README, .gitignore o LICENSE (ya los tenemos)

## Conectar y subir

```bash
# Agregar remote (reemplaza URL con tu repositorio)
git remote add origin https://github.com/tu-usuario/jasper-reporter.git

# Subir al repositorio
git branch -M main
git push -u origin main
```

## Comandos útiles

```bash
# Ver estado
git status

# Agregar cambios
git add .

# Commit
git commit -m "Descripción del cambio"

# Subir cambios
git push

# Ver historial
git log --oneline
```

## Notas importantes

- Los archivos `.exe` NO se subirán (están en .gitignore)
- Los archivos `.spec` NO se subirán (se regeneran al compilar)
- Los scripts de prueba `.ps1` NO se subirán
- Las carpetas `build/`, `dist/`, `.venv/` NO se subirán
- Para compartir ejecutables, usa GitHub Releases

## Crear Release con ejecutables

1. Compila los ejecutables:
   ```bash
   build_both.bat
   ```

2. En GitHub: Go to Releases → Create new release
3. Tag: v1.0.0
4. Adjunta los archivos:
   - `jasper_32bit.exe`
   - `jasper_64bit.exe`
5. Publica el release
