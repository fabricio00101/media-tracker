# Media Tracker - Buscador de Alta Fidelidad

Una aplicación web para buscar películas, series y documentales mediante una instancia de [Prowlarr](https://github.com/Prowlarr/Prowlarr). Agrupa releases, obtiene metadatos de TMDB y permite enviar magnets o archivos `.torrent` a Deluge.

## ✨ Características Principales

- **Filtros Avanzados**: Búsqueda exclusiva por categorías (Películas, Series, Documentales o Todos) y filtro visual rápido por calidad gráfica (1080p, 4K UHD, REMUX, WEBRip).
- **Agrupación Inteligente**: En lugar de mostrar cientos de torrents desordenados, la aplicación (gracias a `parse-torrent-title`) agrupa todas las variantes de una misma obra bajo una única tarjeta expandible.
- **Integración con TMDB**: Automáticamente obtiene el póster oficial, año de lanzamiento y sinopsis en español de la base de datos de TMDB para presentar las obras.
- **Temporadas Completas Destacadas**: Detección de packs de temporada (`is_full_season`) y prioridad dentro de cada grupo.
- **Copiar Magnet con un Clic**: Interfaz sin fricciones. Un solo botón para abrir el Torrent o un botón dedicado para copiar el Magnet al portapapeles y pasarlo por WhatsApp/Telegram.
- **Envío múltiple a Deluge (Fase 4)**: selecciona varios releases (solo torrents aceptables y accesibles) y envíalos en lote. Confirmación antes de enviar; la selección se conserva durante la confirmación sin cambios destructivos; duplicados por magnet/infohash no se cuentan ni se envían dos veces; separación por obra/temporada; resultado individual por torrent (enviado / ya existente o duplicado / rechazado por validación / error del servicio) y los fallos parciales no hacen parecer exitoso todo el lote. Conserva `API_SECRET_TOKEN` + token por sesión y todas las validaciones SSRF/magnet/`.torrent`.
- **Soporte para FlareSolverr**: Prowlarr puede usar FlareSolverr como proxy para indexadores que lo requieran. El timeout de búsqueda de Prowlarr es configurable y su valor predeterminado es 300 segundos.
- **Indicadores de Idioma**: Detección inteligente si el archivo contiene audio "Latino", "Castellano" o "Subtitulado".
- **Estimación Técnica por Release**: A partir del nombre del torrent y de la duración real de TMDB se estiman fuente (REMUX/BluRay/WEB-DL), códec, bits de color, HDR, formato de audio, bitrate y **bits por píxel (bpp)**, con un veredicto de calidad (Excelente / Muy buena / Correcta / Floja). Permite filtrar por calidad mínima, excluir HDR y ordenar por mejor calidad sin descargar nada.
- **Comparación clara + vista compacta/detallada (Fase 2)**: dentro de cada grupo se pueden comparar releases. **Vista detallada** (por defecto): tabla por grupo con columnas etiquetadas (Fuente, Video, HDR, Audio, Tamaño, Seeders, Idioma, **BPP** y **evaluación técnica estimada**, más Tracker y acciones) y mejor valor del grupo marcado; **vista compacta**: una línea por release. Solo se muestran datos que el backend realmente entrega (no se inventa nada; lo no disponible se marca `—`), la evaluación técnica es una estimación y no una medición del archivo. Responsive y accesible; no cambia filtros, orden ni paginación. Vista recordada en `localStorage` (`mt_view_mode`).
- **Filtros guardados sin servidor (Fase 2)**: «Guardar filtros actuales» guarda la búsqueda actual **solo en la URL** (no hay almacenamiento adicional en servidor ni base de datos): marca la URL con `history.replaceState`, copia el enlace y, al abrirlo, restaura los filtros y re-ejecuta la búsqueda. No se guarda nada sensible.
- **Subtítulos con filtros (Fase 5)**: búsqueda por idioma (español predeterminado, inglés, portugués, francés, italiano, alemán o todos), formato de archivo y metadatos de traducción/accesibilidad devueltos por OpenSubtitles. Los filtros de formato y traducción se aplican localmente sobre los resultados; la búsqueda existente, el token cacheado y la descarga mantienen su flujo.
- **Colección e historial locales (Fase 6)**: favoritos e historial siguen en `localStorage`; ahora se pueden exportar e importar en JSON versionado. El archivo se valida antes de cambiar datos; permite combinar o reemplazar con confirmación, no se envía al servidor y el historial conserva su límite de 8 búsquedas.

## 🚀 Requisitos

Necesitarás tener instalado y corriendo en tu equipo local:

- Python 3.10 o superior.
- [Prowlarr](https://github.com/Prowlarr/Prowlarr) (Corriendo por defecto en el puerto `9696`).
- _(Opcional pero Recomendado)_ [FlareSolverr](https://github.com/FlareSolverr/FlareSolverr) para acceder a indexadores protegidos por Cloudflare como 1337x.

## 🛠 Instalación y Uso

1. **Clonar este repositorio:**

   ```bash
   git clone https://github.com/fabricio00101/media-tracker.git
   cd media-tracker
   ```

2. **Crear y activar un entorno virtual (opcional pero recomendado):**

   ```bash
   python -m venv venv
   # En Windows:
   venv\Scripts\activate
   ```

3. **Instalar dependencias:**

   ```bash
   pip install -r requirements.txt
   ```

4. **Configurar las variables de entorno:**
   Copia `.env.example` como `.env` en la raíz y completa las credenciales de los servicios que quieras usar. En PowerShell:

   ```powershell
   if (-not (Test-Path .env)) { Copy-Item .env.example .env }
   ```

   `PROWLARR_API_KEY` es necesaria para buscar. TMDB, OpenSubtitles, Deluge y Redis son opcionales; las variables disponibles y sus valores predeterminados están documentados en `.env.example`. En producción, configura `SECRET_KEY` con una clave aleatoria propia; puedes generarla con `python -c "import secrets; print(secrets.token_hex(32))"`. La app no inicia en producción con la clave de desarrollo predeterminada.

   Si defines `API_SECRET_TOKEN`, la interfaz muestra el login y las rutas sensibles requieren autenticación; el token se envía al servidor para iniciar una sesión y no se guarda en el navegador. Si lo dejas vacío, no hay login y debes mantener `HOST=127.0.0.1`: no expongas ese modo en una red. Para HTTPS, configura también `SESSION_COOKIE_SECURE=true` (incluido HTTPS terminado en un proxy).

5. **Ajustes adicionales de Prowlarr (recomendado):**
   - Asegúrate de asignar FlareSolverr como proxy en Prowlarr desde _Settings > Indexers_, en caso de indexadores caidos o bloqueados por CF.

6. **Ejecutar el servidor web:**

   ```bash
   python app.py
   ```

   Por defecto escucha en `127.0.0.1:5000`. `HOST` y `PORT` permiten cambiar la dirección y el puerto; con `FLASK_ENV=production` usa Waitress.

7. **Abrir la aplicación:** visita [http://localhost:5000](http://localhost:5000).

## 🐳 Despliegue con Docker (opcional)

El proyecto incluye un `Dockerfile` y un `docker-compose.yml` listos para producción. El compose levanta la app con **Waitress multi-hilo** y un **Redis** para caché y rate-limiting persistentes.

```powershell
# 1. Copiar .env.example solo si todavía no existe .env
if (-not (Test-Path .env)) { Copy-Item .env.example .env }

# 2. Levantar app + Redis
docker compose up -d --build
```

La aplicación quedará disponible en [http://localhost:5000](http://localhost:5000). Redis almacena el estado de caché y de los límites de peticiones, por lo que sobrevive a reinicios y funciona correctamente con múltiples hilos.

## 🖥️ Ejecutable para Windows (PyInstaller)

El proyecto puede empaquetarse como un único `app.exe` que incluye `templates`, `static` y `assets`.

```bash
pip install pyinstaller
python -m PyInstaller app.spec --noconfirm
```

El ejecutable se genera en `dist/app.exe`.

> **Importante:** el `.exe` lee las claves del archivo `.env` ubicado en el **directorio de trabajo** desde donde se ejecuta. Si lo lanzás desde `dist/`, colocá ahí tu `.env` (por ejemplo `dist/.env`).

### Inicio con un solo clic (Windows)

Hacé doble clic en `iniciar-media-tracker.bat`, en la raíz del proyecto. La estructura esperada es:

```text
Media-Tracker/
├── dist/app.exe
├── flaresolverr/flaresolverr.exe
└── iniciar-media-tracker.bat
```

El lanzador usa rutas relativas, inicia FlareSolverr en una ventana propia con `LANG=en-US` y `LOG_LEVEL=info` (dejá esa ventana abierta para consultar los registros), espera a que `http://127.0.0.1:8191/` responda `FlareSolverr is ready!`, y recién después arranca `dist\app.exe`. Cuando `http://127.0.0.1:5000/` responde, abre el navegador. Si alguno de los dos servicios ya está ejecutándose, no inicia otra instancia.

## 📚 Endpoints de la API REST

| Método | Endpoint | Parámetros Principales | Descripción |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/search` | `query`, `category`, `min_size_gb`, `quality_tag`, `hdr`, `hevc`, `sdr_only`, `lang_filter`, `min_bpp`, `sort`, `page`, `per_page` | Metabúsqueda, agrupación de torrents, metadatos TMDB y paginación de grupos. |
| `GET` | `/api/subtitles/search` | `tmdb_id`, `media_type`, `season`, `episode`, `language` | Búsqueda de subtítulos en OpenSubtitles v3; `language` admite `all`, `de`, `en`, `es`, `fr`, `it` o `pt` y por defecto es `es`. |
| `GET` | `/api/subtitles/download` | `file_id` | Obtiene el enlace de descarga oficial para el archivo de subtítulo. |
| `POST` | `/api/deluge/add` | Body JSON: `{"magnet": "magnet:?..."}` (también acepta una URL HTTP(S) de un `.torrent`) | Envía un magnet o un `.torrent` directamente a la cola de Deluge Web UI. |
| `POST` | `/api/deluge/add-batch` | Body JSON: `{"items": [{"magnet": "...", "titulo"?, "grupo_key"?, "obra"?, "temporada"?, "es_temporada_completa"?}, ...]}` | Fase 4: envío múltiple. Máximo 100 items, 20 descargas HTTP(S) y 120 s por lote; límites de longitud por campo. Resultado individual por torrent (`enviado`/`duplicado`/`rechazado`/`error`); `ok=false` con fallos parciales; duplicados dentro del lote por magnet/infohash no se cuentan ni reenvían; `lotes` separados por obra/temporada; lote vacío → 400; conserva `_is_authorized` + validaciones SSRF/magnet/`.torrent`. |
| `GET` | `/api/internal/status` | — | Diagnóstico seguro de Prowlarr, TMDB, OpenSubtitles, Deluge y Redis. Protegido con `API_SECRET_TOKEN`/token por sesión cuando aplica; nunca expone secretos ni valores de `.env`. |
| `POST` | `/api/auth/session` | JSON o formulario: `{"token": "..."}` | Inicia una sesión autenticada cuando `API_SECRET_TOKEN` está configurado; 5 intentos por minuto. |
| `POST` | `/api/auth/logout` | — | Cierra la sesión autenticada. |

La búsqueda devuelve `results` junto con `page`, `per_page`, `total_groups`, `total_torrents` y `has_more`. `per_page` vale 16 por defecto y se limita a 50. La paginación se aplica a los grupos después de consultar y procesar la respuesta de Prowlarr; no reduce la cantidad solicitada a Prowlarr. `PROWLARR_SEARCH_LIMIT` controla esa cantidad (500 por defecto; 0 significa sin límite).

**Paginación local (Fase 3).** Se investigó la API oficial de Prowlarr y `services/prowlarr_service.py`: aunque `GET /api/v1/search` acepta `limit`/`offset`, no hay paginación upstream global compatible con este flujo (límites por indexer, `offset>0` vacío en indexers sin soporte, sin total upstream, orden no estable; nuestros filtros/orden/agrupación son locales). Por eso la paginación es **local** y **no finge paginación upstream**: `page`/`per_page` no reducen lo que se pide a Prowlarr (siempre el mismo `query`/`categories`, sin `page`/`offset`, `limit`=`PROWLARR_SEARCH_LIMIT`, cache 5 min); los filtros combinados, la deduplicación y el orden son idénticos en todas las páginas; rebanadas disjuntas, sin duplicados. Semántica: `page` página 1-based de grupos; `per_page` (def. 16, máx. 50); `total_groups` = total de grupos tras filtrar+agrupar+ordenar sin paginar (todas las páginas, constante; `0` si no hay); `total_torrents` = total de torrents tras filtrar+deduplicar en todos los grupos (no solo la página; `0` si no hay); `has_more` = `end < total_groups` (`end = page*per_page`), `false` en la última página/página vacía/fuera de rango y `total_groups==0`, no indica más datos upstream. Página fuera de rango → `results=[]`, `has_more=false`. Ver `spec.md`.

### Formato de errores

Los endpoints devuelven JSON en caso de error. `/api/search` incluye además `error_detail` con un código y un mensaje; los demás endpoints pueden devolver solo `error`. Por ejemplo:

```json
{
  "error": "Mensaje legible del error",
  "error_detail": {
    "code": "CODIGO_ERROR_ESTANDARIZADO",
    "message": "Detalle técnico o validación"
  }
}
```

## 💾 Copias locales de colección e historial

Desde «Mi Colección Guardada» se puede descargar una copia JSON versionada o importar una existente. El formato contiene `format: "media-tracker-collection"`, `version: 1`, `exported_at`, `favorites` y `search_history`; la app valida estructura, límites y URLs de póster antes de permitir la importación.

La importación ofrece **Combinar** (conserva primero los datos actuales y agrega favoritos nuevos; el historial no supera 8 entradas) o **Reemplazar datos actuales**, que solicita confirmación adicional. Las dos claves se respaldan antes de escribir; si falla una escritura se intenta restaurar ambas y se informa si la restauración también falla. El archivo se limita a 32 MB y nunca se carga al servidor. La exportación JSON/CSV de resultados de búsqueda es una función separada.

## 🩺 Diagnóstico de integraciones

- **Página:** abre `/diagnostico` para ver el estado de Prowlarr, TMDB, OpenSubtitles, Deluge y Redis. Carga los datos de forma asíncrona; no muestra valores de variables de entorno.
- **API:** `GET /api/internal/status` devuelve JSON con `name`, `state`, `latency_ms` y `message` por servicio. Estados: `disponible`, `no disponible`, `no configurado`. Las comprobaciones tienen timeout de 3 s + límite duro total, corren en paralelo, no bloquean la carga normal y ningún error tumba la app. No se exponen secretos, credenciales, URLs privadas, respuestas completas ni trazas.
- **Configuración por servicio:** Prowlarr `no configurado` sin `PROWLARR_API_KEY`; TMDB sin `TMDB_API_KEY`; Deluge sin `DELUGE_URL` y `DELUGE_PASSWORD`; OpenSubtitles según su configuración real (sin `OPENSUBTITLES_API_KEY` → `no configurado`; con clave + `OPENSUBTITLES_USER` + `OPENSUBTITLES_PASSWORD` se verifica el inicio de sesión; con solo clave API, búsqueda sí / descarga no); **Redis ausente** (`REDIS_URL` vacía) → `no configurado` con **almacenamiento local**, distinto de Redis configurado pero no disponible.
- **Seguridad:** si `API_SECRET_TOKEN` está definido, `/diagnostico` y la interfaz requieren login. Las API protegidas aceptan `X-Api-Token`, `Authorization: Bearer <token>` o una sesión emitida después de autenticarse; rate limit de diagnóstico de 30 por minuto.

## 🧩 Arquitectura y pruebas

- `app.py` configura Flask, extensiones y cabeceras; `routes/` contiene los blueprints HTTP.
- `services/` implementa las integraciones y el procesamiento; `utils/` contiene validadores y lógica compartida.
- `templates/index.html` sirve la interfaz y `static/js/app.js` implementa la lógica del navegador. `static/js/release_compare.js` (vanilla, sin dependencias) renderiza de forma segura las releases por grupo en vista compacta/detallada.
- La caché y los límites de peticiones pueden usar Redis mediante `REDIS_URL`; sin Redis funcionan en memoria y no se comparten entre procesos.
- Ejecuta las pruebas con `python -m pytest`.

La arquitectura, configuración y comportamiento detallados están descritos en [`spec.md`](spec.md).

## 📸 Capturas de Pantalla

![Página de Resultados de Media Tracker](assets/screenshot.png)

---

_Hecho para amantes del cine. Ningún Torrent está hosteado en este proyecto, solo se conectan APIs bajo la responsabilidad del usuario._
