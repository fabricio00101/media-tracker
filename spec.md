# Especificación técnica vigente: Media Tracker

Este documento describe la implementación actual del repositorio. La guía de instalación para usuarios está en [README.md](README.md); las variables de entorno completas y sus valores iniciales están en [.env.example](.env.example).

## 1. Propósito y arquitectura

Media Tracker es una aplicación Flask que consulta Prowlarr, agrupa releases y enriquece los resultados con metadatos de TMDB. La interfaz se sirve como una página y usa JavaScript vanilla.

| Componente | Responsabilidad |
| --- | --- |
| `app.py` | Crear la app Flask, configurar extensiones, errores, cabeceras y registrar blueprints. |
| `routes/search.py` | Validar y atender búsquedas, gestionar caché/concurrencia y paginar grupos. |
| `routes/subtitles.py` | Exponer la búsqueda y descarga de subtítulos. |
| `routes/deluge.py` | Validar y enviar magnets o archivos `.torrent` a Deluge. |
| `routes/diagnostics.py` | Diagnóstico de integraciones: `GET /api/internal/status` (protegido) y `GET /diagnostico`. |
| `services/diagnostics.py` | Comprobaciones con timeout de Prowlarr, TMDB, OpenSubtitles, Deluge y Redis; salida segura sin secretos. |
| `services/` | Consultar Prowlarr, TMDB y OpenSubtitles; procesar y agrupar resultados. |
| `utils/` | Validadores, detección de idioma, deduplicación, metadatos y utilidades de seguridad. |
| `templates/index.html` | Plantilla HTML de la aplicación. |
| `templates/diagnostico.html` | Página sencilla de diagnóstico de integraciones. |
| `static/js/app.js` | Búsqueda, renderizado, filtros, subtítulos, favoritos e historial en el navegador. |
| `static/js/release_compare.js` | Fase 2: renderizado seguro (escapado) de releases por grupo en vista compacta/detallada y tabla de comparación; no modifica filtros, orden ni paginación. |
| `static/js/subtitle_filters.js` | Fase 5: filtros locales por formato y metadatos de subtítulos, con etiquetas de idioma y traducción. |
| `static/js/collection_backup.js` | Fase 6: validación, normalización, exportación y combinación de copias locales versionadas. |
| `static/js/diagnostico.js` | Carga asíncrona del diagnóstico (JavaScript vanilla, sin HTML dinámico sin escapar). |

No hay base de datos relacional. Favoritos e historial se guardan en `localStorage`; la caché del servidor y los límites de solicitudes funcionan en memoria si Redis no está disponible, o pueden usar Redis con `REDIS_URL`.

## 2. Stack y ejecución

- Python 3.10 o superior.
- Flask 3.1.3, Flask-Caching 2.3.1, Flask-Limiter 3.8.0, Requests 2.33.0, python-dotenv 1.2.2, parse-torrent-title 2.8.2 y Waitress 3.0.2.
- Redis es opcional; Pytest, pytest-mock y pytest-cov se usan para pruebas.
- `python app.py` inicia Waitress en modo de producción. `HOST` y `PORT` permiten cambiar la dirección y el puerto; los valores predeterminados son `127.0.0.1` y `5000`.
- En modo de desarrollo se usa el servidor de Flask con el depurador desactivado.

## 3. Integraciones y flujos

### Búsqueda

`GET /api/search` consulta `services/prowlarr_service.py`, filtra y agrupa releases, intenta resolver metadatos en TMDB y devuelve grupos con sus torrents.

Parámetros admitidos: `query`, `category`, `min_size_gb`, `quality_tag`, `hdr`, `hevc`, `sdr_only`, `lang_filter`, `min_bpp`, `sort`, `page` y `per_page`. Los valores y límites aceptados se validan en `utils/validators.py`.

La respuesta incluye `results`, `page`, `per_page`, `total_groups`, `total_torrents` y `has_more`. El valor predeterminado de `per_page` es 16 y el máximo es 50. Esta paginación divide los grupos ya procesados: Prowlarr se consulta antes de paginar y se le pide un lote con `limit`=`PROWLARR_SEARCH_LIMIT` (predeterminado 500; `0` significa sin límite; `PROWLARR_SEARCH_LIMIT` es el tope de resultados *solicitados*, verificado que en Prowlarr se aplica por indexer y no como cap global del combinado; ver Fase 3). No se implementa paginación incremental de la consulta upstream.

#### Fase 3: paginación real de Prowlarr evaluada — se mantiene paginación LOCAL

**Investigación verificada (no se afirma paginación upstream sin evidencia).** Código local: `services/prowlarr_service.py` llama `GET {PROWLARR_URL}/api/v1/search` con `query`, `type=search`, `categories` (2000/5000/8000 según categoría) y `limit` (`PROWLARR_SEARCH_LIMIT`); **no envía `page`/`offset`**; filtros (`min_size_gb`, `quality_tag`, `hdr`, `hevc`, `sdr_only`, `lang_filter`, `min_bpp`), deduplicación (`utils/dedupe.py`), agrupación, orden (`sort_results`) y paginación se aplican **localmente** sobre la respuesta completa. Documentación oficial de Prowlarr (código fuente de `Prowlarr.Api.V1/Search/SearchController`, `NzbDrone.Core/IndexerSearch/ReleaseSearchService`, `NzbDrone.Core/Indexers/HttpIndexerBase`, `NzbDrone.Core/Indexers/Definitions/Newznab/*`, API v1 en prowlarr.com/docs/api, rama `develop`): `GET/POST /api/v1/search` acepta *sintácticamente* `limit` (int?) y `offset` (int?), pero **no ofrece paginación global compatible con este flujo**: `limit`/`offset` se reenvían **a cada indexer por separado** (p.ej. Newznab `&limit=&offset=` en la consulta al tracker); **la respuesta combinada no se vuelve a paginar ni a recortar globalmente**; `offset > 0` devuelve **vacío** en indexers con `SupportsPagination=false` (valor por defecto; verificado en `HttpIndexerBase`; p.ej. `Newznab` lo activa); **no hay `totalCount`/metadatos de página** en la respuesta (lista `ReleaseResource`); **no se garantiza orden estable entre llamadas**; y nuestros filtros/orden/agrupación no se aplican upstream. Por tanto la paginación upstream compatible **NO está confirmada**.

**Decisión (rama «no confirmado», Fase 3 L103-106):** mantener la paginación ACTUAL como paginación **local**; no romperla; **no fingir paginación upstream**; conservar `PROWLARR_SEARCH_LIMIT`. **Paginar `page`/`per_page` NO reduce los resultados solicitados a Prowlarr**: se pide el mismo conjunto (mismo `query`/`categories`/`limit`, sin `page`/`offset`), se procesa completo, se pagina localmente; `PROWLARR_SEARCH_LIMIT` es el tope de resultados *solicitados* a Prowlarr (independiente de `page`/`per_page`); cache 5 min con clave sin `page`/`per_page`/`sort`. Filtros combinados, agrupación, deduplicación y orden son **idénticos en todas las páginas**; rebanadas disjuntas, **sin duplicados** entre páginas; no se procesan metadatos de páginas innecesarias (no se piden más páginas upstream).

**Semántica exacta (definida en `routes/search.py`, sin cambiar el contrato existente):**
- `page`: página **1-based** de grupos; se normaliza a `>=1` (`parse_positive_int`).
- `per_page`: grupos por página; predeterminado **16**, máximo **50**, mínimo **1**.
- `total_groups`: nº **total de grupos** tras filtrar+agrupar+ordenar, **sin paginar** (incluye todas las páginas; constante entre páginas de la misma búsqueda; `0` si no hay resultados; **no** es un total upstream de Prowlarr).
- `total_torrents`: nº **total de torrents** tras filtrar+deduplicar en **todos** los grupos (no solo la página actual; constante; `0` si no hay; **no** upstream).
- `has_more`: `true` si hay grupos después de la página actual (`end < total_groups`, `end = page*per_page`); `false` en la última página, página vacía/fuera de rango y `total_groups == 0`; **no** indica más datos upstream en Prowlarr.
- `results`: rebanada `[start:end]` disjunta; página fuera de rango → `[]`, `has_more=false`; totales sin cambios.

**Verificación (Fase 3):** `tests/test_search_pagination.py` — mocks/fixtures de Prowlarr con respuestas **parciales** (elementos inválidos/ausentes, `null`, campos faltantes, envoltorio `Results`, metadatos de página upstream ignorados, respuestas truncadas) y **múltiples páginas** (dataset multipágina + mock upstream paginado que no se usa); cubre **primera página**, **página intermedia**, **última página** (completa y parcial), **página fuera de rango**, **sin resultados** (upstream vacío y filtrado total), conteos estables, **sin duplicados**, **filtros combinados idénticos en todas las páginas**, orden estable, **no se pide paginación upstream** (`page`/`offset` nunca se envían), `PROWLARR_SEARCH_LIMIT` conservado (`limit`, `0`=sin límite, no afectado por `page`/`per_page`). `python -m pytest tests/test_search_pagination.py`.

El orden predeterminado prioriza seeders. También hay orden por puntuación técnica, año y título. Las claves de búsqueda se almacenan en caché durante cinco minutos. La resolución de metadatos TMDB usa caché de 24 horas y limita las resoluciones por búsqueda.

#### Fase 2 (frontend): vista compacta / detallada, comparación y filtros guardados

No cambia el modelo de búsqueda ni el contrato de `/api/search`; todo ocurre en el navegador sobre los datos ya entregados.

- **Filtros, orden y paginación locales intactos.** No se añaden ni modifican parámetros; el reorden (`sort`) sigue siendo server-side con el mismo debounce y la paginación `page`/`per_page` no cambia. Cambiar de vista no re-consulta ni reordena.
- **Comparación por grupo.** Cada grupo permite comparar sus releases. **Vista detallada** (por defecto): tabla de comparación por grupo con columnas etiquetadas (Release, Fuente, Video, HDR, Audio, Tamaño, Seeders, Idioma, BPP, Evaluación técnica, Tracker, Acciones), `<caption>`, `scope`, mejor valor del grupo marcado cuando hay 2+ releases, `overflow-x-auto` + región `tabindex=0` (responsive/teclado). **Vista compacta**: una línea por release con chips etiquetados. Control `role="group"`, botones `aria-pressed`, delegación de eventos, sin handlers inline. Vista persistida en `localStorage` (`mt_view_mode`); no es almacenamiento de servidor.
- **Datos reales, no inventados.** Solo se muestran campos que el backend entrega por torrent: `tracker`, `size_gb`, `seeders`, `spanish_support`, `audio_support`, `quality`, `codec`, `is_full_season`, `season`/`episode`, `magnet`, y `tech.*` (`source`, `resolution`, `video_codec`, `bit_depth`, `hdr`, `audio`, `edition`, `release_group`, `mbps`, `bpp`, `bpp_note`, `tier`, `tier_label`, `score`, `fps`, `estimated`). Campo ausente/null → `—`, no se rellena. Visibles cuando están disponibles: **Fuente** (`tech.source`), **Video** (`quality`+`codec`+`tech.video_codec`+`bit_depth`), **HDR** (`tech.hdr`; se muestra solo si está detectado, no se afirma SDR por ausencia), **Audio** (`audio_support`/`tech.audio`, distinto del idioma), **Tamaño** (`size_gb`), **Seeders**, **Idioma** (`spanish_support`), **BPP** (`tech.bpp`, `bpp_note`; `—` si no hay runtime para estimar), **Evaluación técnica** (`tech.tier_label`+`score`+`tier`, siempre marcada como **estimación**, no medición del archivo; `sin_datos` cuando el backend no puede estimar).
- **Filtros guardados sin almacenamiento en servidor.** Botón «Guardar filtros actuales»: escribe los parámetros actuales de búsqueda + `view` en la query string con `history.replaceState` (marca la URL) y copia el enlace; **no se hace ningún `fetch` ni se guarda nada en servidor**, no se usa `localStorage` para los filtros y no se incluye nada sensible (solo los mismos parámetros públicos de `/api/search`). Al abrir un enlace guardado, se restauran los filtros y, si hay `query`, se re-ejecuta la búsqueda. (Decisión: **URL**; la vista compacta/detallada persiste aparte en `localStorage`, sin servidor.)
- **Accesibilidad y seguridad.** Controles `<button type="button">`, etiquetas, `aria-pressed`, `aria-live`, `role="status"`, `role="region"`, `scope`, teclado; eventos delegados; **todo contenido dinámico se escapa** con `escapeHtml` antes de insertar HTML (no hay HTML sin escapar ni `onclick/onerror` inline). Reordenar no pierde metadatos mostrados: se re-renderiza desde los datos crudos. `static/js/release_compare.js` es vanilla sin dependencias y verificado con `node --check`.

### Subtítulos

- `GET /api/subtitles/search?tmdb_id=...&media_type=movie|tv&season=...&episode=...&language=...` consulta OpenSubtitles; `language` admite `all`, `de`, `en`, `es`, `fr`, `it` y `pt`, y usa `es` cuando se omite. Un código no admitido devuelve `400` antes de llamar al servicio. Solo las respuestas exitosas se cachean; la query incluye el idioma seleccionado.
- El modal filtra localmente los resultados por extensión (`srt`, `ass`, `ssa`, `vtt`, `sub` u otros) y por metadatos que OpenSubtitles devuelve (`machine_translated`, `ai_translated`, `foreign_parts_only`). No se infiere que un subtítulo sea humano u original cuando esos datos no existen. Las etiquetas se escapan antes de insertarse; solo se ofrece descargar cuando la respuesta contiene un `file_id` numérico.
- `GET /api/subtitles/download?file_id=...` obtiene el enlace de descarga. El token se conserva en caché y se vuelve a autenticar si OpenSubtitles lo rechaza.

### Fase 6: copias locales de colección e historial

- Favoritos e historial permanecen en las claves existentes `mt_favorites` y `mt_search_history` de `localStorage`; no se agrega base de datos ni petición de servidor.
- Exportación JSON con formato `media-tracker-collection`, versión `1`, fecha `exported_at`, `favorites` e `search_history`. Se mantiene separada de la exportación JSON/CSV de resultados.
- La importación valida la versión, estructura, límites de tamaño y campos; admite hasta 5000 favoritos, 8 búsquedas, títulos de 300 caracteres, sinopsis de 5000 caracteres y archivo de 32 MB. Los pósteres importados solo se aceptan desde `https://image.tmdb.org`.
- **Combinar** conserva las claves de favoritos existentes y agrega solo nuevas; el historial local tiene prioridad y el total sigue limitado a 8. **Reemplazar** requiere confirmación adicional. Cancelar o rechazar un archivo no modifica los datos.
- Antes de escribir se respaldan ambas claves (`mt_favorites`, `mt_search_history`); si falla cualquiera de las escrituras, se intenta restaurar ambas. Si alguna restauración falla, se informa explícitamente que no se pudo recuperar todo el estado previo. Tras importar se actualizan la colección, el historial y los botones de favorito visibles.

### Diagnóstico de integraciones

- `GET /api/internal/status` devuelve JSON con el estado de **Prowlarr, TMDB, OpenSubtitles, Deluge y Redis**. No bloquea la carga normal: solo se ejecuta al pedirlo, las comprobaciones corren en paralelo con **timeout de 3 s** por servicio (`CHECK_TIMEOUT_SECONDS`; Redis usa 1 s de `socket_connect_timeout`/`socket_timeout`) y un **límite duro total** (~4 s, `RESULT_TIMEOUT_SLACK_SECONDS`); los hilos rezagados no bloquean y ningún error se propaga ni tumba la app. No usa `PROWLARR_TIMEOUT`.
- Esquema por servicio (campos mínimos): `name`, `state`, `latency_ms`, `message`. `state` ∈ `disponible` | `no disponible` | `no configurado`. `latency_ms` es la latencia medida de la comprobación. `message` es seguro y accionable. Nivel superior: `generated_at` y `timeout_seconds`.
- **Seguridad:** nunca se exponen secretos, credenciales, valores de variables `.env`, URLs privadas sensibles, respuestas completas de APIs ni trazas; los mensajes solo nombran variables (`PROWLARR_API_KEY`, `TMDB_API_KEY`, `OPENSUBTITLES_*`, `DELUGE_*`, `REDIS_URL`...), no sus valores. Protegido con los patrones existentes: si `API_SECRET_TOKEN` está configurado se exige el token (`X-Api-Token` o `Authorization: Bearer`, comparación `hmac.compare_digest`); también se acepta el token aleatorio por sesión; si `API_SECRET_TOKEN` está vacío no se exige nada (como `/api/deluge/add`). Rate limit de 30/min. Sin autorización: `403` sin ejecutar comprobaciones.

### Autenticación y sesión

- Con `API_SECRET_TOKEN` vacío se conserva el modo local sin autenticación; debe escucharse en `127.0.0.1`, no exponerse en red.
- Con `API_SECRET_TOKEN` definido, `/` y `/diagnostico` muestran el login hasta autenticar. `POST /api/auth/session` compara el token en tiempo constante, establece una sesión y devuelve un token aleatorio de sesión; el secreto no se incluye en HTML ni se almacena en el navegador. Login limitado a 5/min; logout limpia la sesión.
- `/api/deluge/add`, `/api/deluge/add-batch` y `/api/internal/status` aceptan el secreto configurado por header para clientes API o un token de sesión válido. Un token de sesión solo autoriza si `api_authenticated is True`; una sesión anónima no puede obtener uno válido.
- Cookies de sesión `HttpOnly`, `SameSite=Lax`; activar `SESSION_COOKIE_SECURE=true` al servir por HTTPS, incluso si termina en un proxy. En producción, `SECRET_KEY` debe ser propia y no puede conservar el valor predeterminado; generar con `python -c "import secrets; print(secrets.token_hex(32))"`.
- Comprobaciones reales, usando solo lo confirmado por el repo: Prowlarr `GET /api/v1/system/status` con `X-Api-Key`; TMDB `GET https://api.themoviedb.org/3/configuration?api_key=...`; OpenSubtitles `POST https://api.opensubtitles.com/api/v1/login`; Deluge `POST /json` `auth.login`; Redis `ping`. `no configurado` cuando faltan las credenciales que la app real exige: Prowlarr sin `PROWLARR_API_KEY`, TMDB sin `TMDB_API_KEY`, Deluge sin `DELUGE_URL`/`DELUGE_PASSWORD`, OpenSubtitles sin `OPENSUBTITLES_API_KEY`, Redis sin `REDIS_URL`.
- **OpenSubtitles según su configuración real:** sin `OPENSUBTITLES_API_KEY` → `no configurado`. Con API key + usuario + contraseña (`OPENSUBTITLES_USER`/`OPENSUBTITLES_PASSWORD`) se verifica el login real → `disponible`/`no disponible`. Con solo API key → `disponible` para búsqueda (la app real solo exige la clave en `/api/subtitles/search`), con mensaje accionable de que la descarga requiere usuario y contraseña; no se afirma más de lo verificado.
- **Redis:** `REDIS_URL` vacía → `no configurado` con mensaje de **almacenamiento local** (caché y rate-limiting en memoria). `REDIS_URL` definida pero sin respuesta → `no disponible`, distinto de `no configurado`. No se incluye el valor de `REDIS_URL`.
- `GET /diagnostico`: página sencilla que carga el diagnóstico de forma asíncrona desde el endpoint protegido; no muestra valores de variables de entorno; no imprime contenido dinámico sin escapar.

### Deluge

`POST /api/deluge/add` recibe JSON con `magnet`. Acepta un URI magnet o una URL HTTP(S) que redirija a un magnet o a un archivo `.torrent` válido; después envía el contenido a Deluge mediante JSON-RPC. El acceso desde la interfaz usa un token aleatorio por sesión. `API_SECRET_TOKEN` permite configurar protección adicional para el endpoint.

#### Fase 4: selección y envío de múltiples torrents a Deluge

**Frontend.** En cada release visible (ya filtrado), que sea **aceptable y accesible** (tiene `magnet`: URI `magnet:` o URL HTTP(S)), hay un checkbox nativo accesible (`data-torrent-select`, `aria-label`, sin handlers inline, contenido escapado). Solo se selecciona lo renderizado. Selección mantenida en `Map`; se restaura tras re-renderizar; **se conserva durante la confirmación sin cambios destructivos**; «Cancelar» no toca la selección; «Limpiar selección» es acción explícita separada. No hay pérdida de metadatos. La interfaz mantiene **separación por obra/temporada** (`grupo_key`, `obra`, `temporada`, `es_temporada_completa`) al enviar y al mostrar resultados. Barra `#multiSelectBar` (`role=group`, `aria-live`, `<button>`): contador, «Enviar seleccionados a Deluge», «Limpiar selección», panel de **confirmación** (`#multiConfirmPanel`, `role=group`: resumen + «Confirmar envío»/«Cancelar») **antes** de enviar; `#multiStatus` (`role=status`, `aria-live`); `#multiResults` renderiza resultados individuales con `textContent`. **Un lote vacío no envía nada.** Eventos delegados. Fase 1 (`/api/internal/status`) y Fase 2 (vista/filtros/paginación/orden) intactas.

**Deduplicación.** Clave de un torrent = **infohash normalizado** (canónico: 40 dígitos hex minúsculos; base32 BitTorrent de 32 caracteres se convierte a ese hex) si existe, si no **magnet normalizado**, si no **URL de `.torrent` normalizada**. `utils.dedupe.extract_infohash` mantiene compatibilidad con hashes hex de 20–42 caracteres; los otros componentes priorizan el hash canónico y manejan base32. Backend `_clave_dedupe` devuelve tuplas y frontend `dedupeKey` strings: sus formatos no son idénticos, pero sus prioridades y equivalencia de duplicados sí lo son. Duplicados por magnet o infohash dentro del lote: **no se cuentan ni se envían dos veces**; primera ocurrencia se envía, las siguientes → `duplicado`. La selección ya evita repetir clave.

**Backend — un endpoint nuevo; `/api/deluge/add` sin tocar.** Se crea `POST /api/deluge/add-batch`. Justificación: el endpoint existente recibe UN magnet y responde éxito/error **agregado**; no puede expresar **resultado individual por torrent**, **evitar duplicados dentro del lote**, separar **rechazado por validación** vs **error del servicio** ni representar **fallos parciales** en una respuesta; con reutilización N veces no hay garantía server-side de no reenvío duplicado. El lote **reutiliza toda la lógica existente** (no se duplica): `_is_authorized` (`API_SECRET_TOKEN` + **token por sesión** vía `app.py::_aceptar_token_de_sesion`, `hmac.compare_digest`, `X-Api-Token`/`Authorization: Bearer`; sin `API_SECRET_TOKEN` no se exige; **403 sin autorización y sin tocar Deluge**), `_download_torrent` (**SSRF** `_is_safe_remote_url`/`_ip_is_blocked`, esquema HTTP(S), re-validación de cada redirección, anti TOCTOU/DNS rebinding `_pinned_targets`, `MAX_REDIRECTS`, `TORRENT_MAX_BYTES`, `_looks_like_torrent` bencode, → `.torrent`, o redirección→`magnet`), **validación de magnet** (`magnet:` o HTTP(S); resto rechazado), mismos métodos JSON-RPC (`auth.login`, `core.add_torrent_magnet`, `core.add_torrent_file`), `_json_error`, `redact_secrets`; **ningún magnet se envía fuera de esas validaciones**; no se devuelve `str(e)` crudo. **Rate limit `10 per minute`.** Credenciales `DELUGE_URL`/`DELUGE_PASSWORD` ausentes → 500 seguro. **Diseño de dos fases**: primero se valida/resuelve TODO el lote sin tocar Deluge; luego **una** `requests.Session`, **un** `auth.login`, envío por item; cada item se trata de forma independiente (`try` por torrent): un fallo parcial no tumba el resto ni hace parecer exitoso todo el lote.

**Límites de lote.** Máximo 100 items; máximo 20 URLs HTTP(S) que requieran descarga `.torrent`; máximo 4096 caracteres para magnet/URL, 500 para título, `grupo_key` y obra, y 50 para temporada; deadline de 120 segundos para el lote. Superar los máximos globales rechaza el lote con 400 antes de descargar o enviar; un campo excesivo rechaza solo ese item; al agotarse el deadline, los items aún pendientes se marcan `error` sin enviarlos.

Cuerpo: `{"items": [ {"magnet": "...", "titulo"?:..., "grupo_key"?:..., "obra"?:..., "temporada"?:..., "es_temporada_completa"?:bool}, ... ]}` (una cadena `magnet`/URL también se acepta como item). **Lote vacío** (`items` ausente / no lista / lista vacía / cuerpo no objeto) → **400 error seguro**; no se envía nada. Item inválido → `rechazado`, no rompe el lote.

Respuesta `200` con: `ok` (true solo si `rechazado==0` y `error==0`), `estado` (`ok`|`parcial`|`error`), `mensaje`, `recibidos`, `total` (**contados, sin duplicados** = `enviado+rechazado+error`), `duplicados`, `resumen` `{enviado, duplicado, rechazado, error, total, duplicados}`, `resultados[]` (por torrent, ordenado por `indice`: `indice`, `titulo`, `grupo_key`, `obra`, `temporada`, `es_temporada_completa`, `magnet`, `resultado`, `detalle`), `lotes[]` (**separación por obra + temporada + pack de temporada**: `grupo_key`, `obra`, `temporada`, `es_temporada_completa`, `total`, `enviado`, `duplicado`, `rechazado`, `error`, `resultados[índices]`; los duplicados no se cuentan). **Resultado individual por torrent**: `enviado` | `duplicado` (ya existente/duplicado; no contado, no reenviado) | `rechazado` (rechazado por validación; no enviado) | `error` (error del servicio; no es éxito). **Fallos parciales → `ok=false`; no se reporta éxito total.** Frontend envía `X-Api-Token` (token por sesión) igual que `/api/deluge/add`.

**Verificación Fase 4:** `python -m pytest tests/test_deluge_batch.py` + `python -m pytest tests/test_frontend_phase4.py`; `node --check static/js/app.js static/js/release_compare.js`, `node tests/frontend_phase4_check.js`; lote vacío, duplicados (magnet/infohash; base32↔hex), fallos parciales, resultados individuales, `_is_authorized`, SSRF/magnet/`.torrent`, nada enviado fuera de validación. Suite completa `python -m pytest -q`. Sin dependencias nuevas.

**Limitación Fase 4:** "ya existente" en Deluge se modela como `duplicado` **dentro del lote**; el repo solo verifica `add_data.error`, no `core.get_torrents_status` ni la semántica exacta de `result` de Deluge, por lo que **no se afirma** detectar torrents preexistentes en la sesión de Deluge sin error; un torrent ya presente en Deluge con respuesta sin `error` se reporta `enviado`. para `.torrent`, el infohash se extrae del diccionario `info` (SHA-1, parser bencode mínimo sin dependencias) cuando es posible, con fallback a URL normalizada; `.torrent` por URL se deduplica también contra magnets con el mismo infohash.

## 4. Configuración

Los valores predeterminados y las variables disponibles están en `.env.example`. Consideraciones principales:

| Variable | Comportamiento |
| --- | --- |
| `PROWLARR_URL` | URL base de Prowlarr; predeterminada `http://localhost:9696`. |
| `PROWLARR_API_KEY` | Necesaria para búsquedas. Si falta, la aplicación registra un error y las búsquedas fallan; no impide que el servidor arranque. |
| `PROWLARR_SEARCH_LIMIT` | Máximo de resultados solicitados a Prowlarr; predeterminado 500, rango aceptado 0–2000. |
| `PROWLARR_TIMEOUT` | Timeout de la consulta; predeterminado 300 segundos, rango aceptado 10–600. |
| `TMDB_API_KEY`, `TMDB_MAX_RESOLUTIONS` | Metadatos opcionales; se permiten hasta 40 resoluciones por búsqueda de forma predeterminada. |
| `OPENSUBTITLES_API_KEY`, `OPENSUBTITLES_USER`, `OPENSUBTITLES_PASSWORD` | Búsqueda y descarga de subtítulos. |
| `DELUGE_URL`, `DELUGE_PASSWORD` | Conexión con Deluge Web UI. |
| `REDIS_URL` | Redis opcional para caché y rate limiting compartidos/persistentes; si no está disponible se usa almacenamiento en memoria. |
| `SECRET_KEY` | Clave de firma de sesiones. En desarrollo, el valor predeterminado genera una advertencia; en producción debe configurarse una clave propia o el arranque falla. Generación: `python -c "import secrets; print(secrets.token_hex(32))"`. |
| `API_SECRET_TOKEN` | Si se configura, protege la interfaz y las rutas sensibles con login, además de aceptar el secreto por header para clientes API. Si está vacío, el modo es local sin autenticación; mantener `HOST=127.0.0.1`. |
| `SESSION_COOKIE_SECURE` | Activar (`true`) cuando la app se sirve por HTTPS, incluso con terminación TLS en proxy. |
| `HOST`, `PORT` | Dirección y puerto del servidor; predeterminados `127.0.0.1` y `5000`. |
| `SSRF_ALLOW_PRIVATE_TARGETS` | Permite destinos privados/loopback por defecto para servicios locales; puede desactivarse. |

## 5. Límites, caché y seguridad de transporte

- Rate limits por IP: búsqueda, 60 solicitudes por minuto; búsqueda/descarga de subtítulos y envío a Deluge, 10 por minuto cada ruta.
- Si Redis no se configura o no responde, los rate limits y la caché no se comparten entre procesos y se pierden al reiniciar.
- La deduplicación de búsquedas idénticas en curso usa eventos en memoria del proceso; Redis no coordina ese lock, por lo que varios workers pueden repetir una consulta simultánea.
- La aplicación establece Content Security Policy y otras cabeceras HTTP de seguridad.
- Las descargas de `.torrent` validan destinos y redirecciones, limitan el tamaño del archivo y comprueban que el contenido tenga formato bencode de torrent.

## 6. Distribución y pruebas

- `app.spec` incluye `templates/`, `assets/` y `static/`, además de los imports dinámicos requeridos por PyInstaller.
- Ejecutar pruebas: `python -m pytest`.
- Crear el ejecutable: `python -m PyInstaller app.spec --noconfirm`.
