# Contexto del proyecto

Completa este archivo en la raíz de cada repositorio. No adivines los datos desconocidos: márcalos como `Por definir` y actualízalos cuando el proyecto los aclare.

## Propósito

- Qué hace el proyecto: Aplicación web local para buscar películas, series y documentales mediante una instancia de Prowlarr: agrupa releases de la misma obra, obtiene metadatos y pósters de TMDB, busca y descarga subtítulos (OpenSubtitles), estima la calidad técnica de cada release y permite enviar magnets o `.torrent` a Deluge. Incluye filtros por categoría/calidad/idioma, caché y rate-limiting (Redis opcional) y API REST (`/api/search`, `/api/subtitles/*`, `/api/deluge/add`).
- Quién lo usa: Uso personal/local del propietario (delegado a los agentes y al usuario del repositorio). No hay definidos usuarios finales multiusuario; la descarga de torrents queda bajo responsabilidad del usuario (README.md).
- Estado actual: Aplicación funcional en desarrollo activo sobre la rama `main`, con CI (`.github/workflows/ci.yml`) que ejecuta validación de sintaxis del frontend y pytest con cobertura mínima del 70%. Hay artefactos de distribución (PyInstaller `dist/`, Docker) y documentación viva (`spec.md`, `session_log.md`, `plan.md`).

## Stack

- Lenguajes: Python (backend y tests), JavaScript / HTML / CSS (frontend, sin framework: `static/js/app.js` y `templates/index.html`).
- Frameworks y versiones: Flask 3.1.3, Flask-Caching 2.3.1, Flask-Limiter 3.8.0, Requests 2.33.0, python-dotenv 1.2.2, parse-torrent-title 2.8.2, Waitress 3.0.2, redis>=5.0.0 (opcional); pytest 8.3.3, pytest-mock 3.14.0, pytest-cov 7.1.0 (tests).
- Gestor de paquetes o dependencias: `pip` con `requirements.txt` (entorno virtual `venv` recomendado). No hay `pyproject.toml` ni `package.json`.
- Base de datos, servicios o herramientas externas: Prowlarr (obligatorio para buscar), FlareSolverr (opcional, proxy anti-Cloudflare), TMDB, OpenSubtitles v3, Deluge Web UI, Redis (opcional: caché y rate-limiting persistentes); Docker / Docker Compose y PyInstaller para distribución.

## Estructura y convenciones

- Directorios importantes: `app.py` (arranque de Flask/extensiones y cabeceras), `config.py` (configuración), `extensions.py` (extensiones Flask); `routes/` (blueprints HTTP), `services/` (integraciones y procesamiento), `utils/` (validadores y lógica compartida); `templates/` (interfaz, `index.html`), `static/` (JS/CSS del navegador, `static/js/app.js`); `tests/` (pytest, con `conftest.py`); `assets/` (imágenes); `flaresolverr/` (binario de FlareSolverr); `.github/workflows/ci.yml` (CI).
- Dónde agregar código nuevo: endpoints nuevos en un blueprint dentro de `routes/`; lógica de integraciones/procesamiento en `services/`; validadores en `utils/`; cambios de UI en `templates/index.html` y `static/js/app.js`. Configuración nueva por variable de entorno en `config.py` y documentar su nombre en `.env.example`.
- Convenciones de estilo o arquitectura: documentadas en `spec.md` (arquitectura, configuración y comportamiento vigentes). Blueprints Flask, respuestas de error en JSON con `error` / `error_detail.code`, cabeceras de seguridad (CSP y demás) configuradas en `app.py`, doc y comentarios mayormente en español. Verificación habitual: `python -m pytest` y `node --check static/js/app.js`. No hay configuración de linter/formatter en el repositorio.
- Archivos generados que no se deben editar: `dist/`, `dist-diagnostico/`, `dist-fix/`, `build/`, `build_log.txt` (salidas de PyInstaller), `__pycache__/`, `tests/__pycache__/`, `.pytest_cache/`, `.coverage`, `coverage.xml`, `test_output.txt.bak`. No editar `.env` (solo `.env.example` como referencia; nunca pegar secretos).

## Comandos del proyecto

- Instalar dependencias: `python -m venv venv`, activar el entorno (`venv\Scripts\activate` en Windows) y `pip install -r requirements.txt`.
- Ejecutar localmente: `python app.py` (escucha en `127.0.0.1:5000`; `HOST`, `PORT` y `FLASK_ENV` lo ajustan; con `FLASK_ENV=production` usa Waitress). Alternativas documentadas: `docker compose up -d --build` (app + Redis) o doble clic en `iniciar-media-tracker.bat` con `dist/app.exe`.
- Build: ejecutable Windows: `python -m PyInstaller app.spec --noconfirm` (genera `dist/app.exe`, requiere `pip install pyinstaller`); imagen Docker: `docker compose up -d --build` (o `docker compose build`).
- Lint o formato: Por definir (el repositorio no define linter, formatter ni comando asociado).
- Pruebas (ejecutar solo si el usuario lo solicita): `python -m pytest`. Con cobertura (como en CI): `python -m pytest --cov=. --cov-report=term-missing --cov-fail-under=70`. Validación de sintaxis del frontend: `node --check static/js/app.js`.

## Límites y entorno

- Versiones mínimas necesarias: Python 3.10 o superior (CI prueba 3.10 y 3.12; Docker usa `python:3.12-slim`); Node.js 24 solo para validar la sintaxis de `static/js/app.js` en CI; Docker opcional para el despliegue con compose.
- Variables de entorno necesarias (nombres, nunca valores secretos): `PROWLARR_URL`, `PROWLARR_API_KEY` (obligatoria para buscar), `PROWLARR_SEARCH_LIMIT`, `PROWLARR_TIMEOUT`, `TMDB_API_KEY`, `TMDB_MAX_RESOLUTIONS`, `DELUGE_URL`, `DELUGE_PASSWORD`, `OPENSUBTITLES_API_KEY`, `OPENSUBTITLES_USER`, `OPENSUBTITLES_PASSWORD`, `REDIS_URL`, `SECRET_KEY`, `API_SECRET_TOKEN`, `SSRF_ALLOW_PRIVATE_TARGETS`, `HOST`, `PORT`, `FLASK_ENV`. Detalle y valores por defecto en `.env.example`.
- Restricciones conocidas: sin Prowlarr en marcha la búsqueda no funciona; sin Redis la caché y los rate limits viven en memoria y no se comparten entre procesos ni sobreviven a reinicios; `SECRET_KEY` y `API_SECRET_TOKEN` deben configurarse antes de exponer la app en una red; el lock de búsquedas duplicadas es por proceso (no coordina Redis); el `.exe` de `dist/` lee `.env` desde el directorio de trabajo; no publicar secretos ni editar los artefactos generados.
- Documentación de referencia: `README.md` (instalación, uso, API), `spec.md` (especificación técnica vigente), `.env.example` (variables de entorno), `AGENTS.md` (reglas para agentes), `WORKFLOW.md` (flujo de trabajo VS Code / Copilot / OpenCode), `session_log.md` y `plan.md` (historial y planes).

## Preferencia de colaboración

- Modo habitual: `aprender paso a paso`, `desarrollar con autonomía` o `depende de la tarea`: Por definir (mientras tanto, aplica lo indicado en `WORKFLOW.md`: definir el modo en cada tarea).
- Nivel de explicación esperado: Por definir.
- Cómo prefiero recibir propuestas de cambios grandes: Por definir (siguiendo `WORKFLOW.md`, presentar primero un plan breve y esperar confirmación antes de editar).
