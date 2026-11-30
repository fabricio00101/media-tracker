# Estado actual y mejoras posibles — Media Tracker

Este documento refleja el árbol de trabajo actual sobre `main`. No es una lista de tareas ya pendientes de implementación: las fases incorporadas se resumen abajo y se distinguen de sus limitaciones operativas.

## Estado confirmado

- **Backend modularizado:** `app.py` registra blueprints; las rutas están en `routes/` y la lógica de integraciones/procesamiento en `services/`.
- **Frontend separado:** `templates/index.html` carga `static/js/app.js`; `app.spec` incluye los archivos estáticos en el ejecutable.
- **Configuración de ejemplo:** existe `.env.example` y `.env` está excluido por `.gitignore`. `.env` no está versionado y no aparece en el historial disponible de las referencias locales; no se inspeccionaron sus valores.
- **Pruebas automatizadas:** existe una suite bajo `tests/` que cubre rutas, validación, frontend, caché y regresiones de seguridad.
- **Protecciones presentes:** hay rate limiting, cabeceras CSP, escapado HTML y delegación de eventos en el frontend, y validación de descargas/redirecciones para archivos `.torrent`.
- **Caché y paginación:** las duraciones de caché están centralizadas; el token de OpenSubtitles se verifica antes de reutilizarlo. `/api/search` pagina los grupos de resultados y devuelve metadatos de paginación.
- **Documentación reconciliada:** `README.md` y `spec.md` describen ahora la estructura, configuración y comportamiento actuales.
- **Verificación final de las correcciones:** `python -m pytest -q` (311 aprobadas); cobertura 83.45 % (umbral 70 %); lotes enfocados: autenticación/seguridad/diagnóstico 90, lote/paginación 65 y frontend Fases 2/4/5/6 35. Los `node --check` y los cuatro checks Node de frontend terminaron correctamente. Solo quedó el warning de Flask-Limiter por usar almacenamiento en memoria sin Redis.

## Mejora incorporada: Fase 1 — diagnóstico de integraciones

- **`GET /api/internal/status`** (blueprint `routes/diagnostics.py`, checks en `services/diagnostics.py`): estado seguro de Prowlarr, TMDB, OpenSubtitles, Deluge y Redis. Campos `name`, `state`, `latency_ms`, `message`; estados `disponible`/`no disponible`/`no configurado`; timeout 3 s por comprobación + límite duro total + paralelismo; sin secretos, credenciales, URLs sensibles, respuestas completas ni trazas; no bloquea la carga normal ni tumba la app. Protegido con `API_SECRET_TOKEN` + token por sesión (`hmac.compare_digest`) y rate limit 30/min.
- **Prowlarr** sin `PROWLARR_API_KEY` → no configurado; check `GET /api/v1/system/status`. **TMDB** sin `TMDB_API_KEY` → no configurado; check `GET /3/configuration`. **OpenSubtitles** según configuración real (sin `OPENSUBTITLES_API_KEY` → no configurado; login `POST /api/v1/login` con las tres credenciales; con solo clave API, búsqueda sí / descarga no). **Deluge** sin `DELUGE_URL`/`DELUGE_PASSWORD` → no configurado; check `auth.login`. **Redis** sin `REDIS_URL` → no configurado + almacenamiento local; configurado pero sin respuesta → no disponible; check `ping`.
- **Página `/diagnostico`** (`templates/diagnostico.html` + `static/js/diagnostico.js`): vanilla, sin valores de entorno, sin HTML dinámico sin escapar.
- **Pendiente/limitación:** el endpoint Prowlarr `/api/v1/system/status` no estaba confirmado en el repo; su existencia se verificó contra la instancia local (401 sin clave) y `200` con clave válida en este entorno; no se asume ningún detalle adicional de su respuesta. Si Redis estaba activo al arrancar y cae después, el estado real de caché/limiter depende del runtime; el check informa la situación actual.
- Verificación: `python -m pytest tests/test_diagnostics.py` (43 tests) y suite completa `python -m pytest -q`.

## Mejora incorporada: Fase 2 — comparación y filtros

- **Sin cambios al modelo de búsqueda ni al contrato de `/api/search`.** No se toca `routes/search.py`, filtros, orden ni paginación; todo es frontend sobre los datos ya entregados. Criterios de Fase 1 intactos.
- **Comparación por grupo:** cada grupo permite comparar releases. `static/js/release_compare.js` (vanilla, sin dependencias, escapado seguro, verificado con `node --check` + tests Node). **Vista detallada** (por defecto): tabla por grupo con columnas etiquetadas (Release, Fuente, Video, HDR, Audio, Tamaño, Seeders, Idioma, BPP, Evaluación técnica, Tracker, Acciones), `<caption>`/`scope`, mejor-valor-por-columna marcado con 2+ releases, `overflow-x-auto` + `role="region"`/`tabindex`, no rompe responsive. **Vista compacta:** una línea por release con chips etiquetados. Cambiar de vista re-renderiza desde datos crudos sin perder metadatos; no re-consulta ni reordena. Vista persistida en `localStorage` `mt_view_mode`.
- **Datos reales, no inventados:** solo se muestran campos que el backend entrega; ausente/null → `—`. Visibles cuando están disponibles: fuente, video, HDR, audio, tamaño, seeders, idioma, BPP y evaluación técnica. Ver `spec.md` para el mapeo exacto a `tech.*`.
- **BPP / evaluación técnica:** BPP = `tech.bpp` (3 decimales; `—` si no hay runtime; `bpp_note` cuando el filtro `min_bpp` no pudo aplicarse); evaluación = `tech.tier_label` + `score`/100 + `tier`, siempre marcada como **estimación**, no medición del archivo; `sin_datos` cuando no se puede estimar. (Detalle en spec.)
- **Filtros guardados sin almacenamiento en servidor:** decisión = **solo URL**. Botón «Guardar filtros actuales» escribe parámetros públicos de búsqueda + `view` en la query string con `history.replaceState`, copia el enlace, no hace `fetch`, no usa `localStorage` para filtros, no guarda nada sensible; al abrir el enlace se restauran y se re-ejecuta si hay `query`. (La vista persiste aparte en `localStorage`, no en servidor.)
- **Accesibilidad y seguridad:** `<button>`, etiquetas, `aria-pressed`, `aria-live`, `role="status"`, `role="region"`, `scope`, teclado; eventos delegados; sin handlers inline; `escapeHtml` en todo lo dinámico.
- **Verificación:** `python -m pytest tests/test_frontend.py tests/test_frontend_phase2.py`, nuevo `tests/test_frontend_phase2.py` + `tests/frontend_phase2_check.js`; `node --check static/js/app.js static/js/release_compare.js`; suite completa `python -m pytest`.
- **Limitación:** la vista detallada usa tabla ancha con scroll horizontal en pantallas estrechas; los datos siguen siendo estimados del nombre + duración TMDB (no se inspecciona el archivo real).

## Mejora incorporada: Fase 3 — paginación real de Prowlarr evaluada; se mantiene paginación LOCAL

### Investigación (obligatoria, antes de implementar; sin afirmar paginación upstream sin verificar)

**Código local.** `services/prowlarr_service.py::fetch_prowlarr` consulta `GET {PROWLARR_URL}/api/v1/search` con `query`, `type=search`, `categories` (`2000`/`5000`/`8000` según `category`) y `limit` = `PROWLARR_SEARCH_LIMIT` (`config.py`; def. **500**, `0` = sin límite, rango 0–2000); **no envía `page` ni `offset`**. La respuesta (lista, o `Results` dentro de un objeto; elementos no-dict o sin `title` se descartan) se filtra/agrupa/ordena/pagina **localmente**: `routes/search.py::_compute_results` → `process_results` (filtros `min_size_gb`, `quality_tag`, `hdr`, `hevc`, `sdr_only`, `lang_filter`, `min_bpp`; dedup `utils/dedupe.py`; agrupación TMDB) → `sort_results` → paginación; clave de caché (`build_cache_key`) sin `page`/`per_page`/`sort`. `utils/validators.py`: `page` ≥1 (def. 1), `per_page` def. **16**, máx. **50**, mín. **1**. `routes/search.py` hoy calcula `total_groups`, `total_torrents`, `has_more`. Fase 2 no tocó backend ni contrato. Fase 1 no se ve afectada.

**Documentación oficial de Prowlarr** (prowlarr.com/docs/api API v1; código fuente oficial `Prowlarr/Prowlarr`, rama `develop`: `src/Prowlarr.Api.V1/Search/SearchController.cs`, `SearchResource.cs`, `src/NzbDrone.Core/IndexerSearch/ReleaseSearchService.cs`, `src/NzbDrone.Core/IndexerSearch/Definitions/SearchCriteriaBase.cs`, `src/NzbDrone.Core/Indexers/HttpIndexerBase.cs`, `src/NzbDrone.Core/Indexers/IndexerBase.cs`, `src/NzbDrone.Core/Indexers/Definitions/Newznab/Newznab.cs`, `NewznabRequestGenerator.cs`): `GET/POST /api/v1/search` acepta **`limit` (int?) y `offset` (int?) sintácticamente**, además de `query`, `type`, `indexerIds`, `categories`; `ReleaseSearchService` hace `spec.Limit`/`spec.Offset`; pero:
1. `limit`/`offset` se reenvían **a CADA indexer por separado** (p.ej. Newznab añade `&limit=&offset=` a la consulta del tracker; `MaxNumResultsPerQuery=1000`); **no hay recorte global del resultado combinado**;
2. **`offset > 0` devuelve VACÍO** en indexers con `SupportsPagination=false` (`if (!SupportsPagination && searchCriteria.Offset is > 0) return empty;`; default `false`; solo p.ej. `Newznab` lo pone `true`);
3. **no hay `totalCount`/metadatos de página** en la respuesta (lista `ReleaseResource`);
4. **no se garantiza orden estable entre llamadas**; `DeDupeReleases` solo por `guid`;
5. Prowlarr aplica filtros/categorías por indexer, pero nuestros filtros finos/orden/agrupación son **locales**; paginar upstream paginaría un conjunto distinto, antes de filtrar, rompiendo conteos, `has_more` y duplicados.

**Conclusión:** paginación upstream **compatible NO está confirmada**. No se afirma paginación upstream; no se implementa.

### Decisión (rama «no confirmado», Fase 3 L103-106)

**Mantener la paginación ACTUAL como paginación LOCAL; no romperla; no fingir paginación upstream; conservar `PROWLARR_SEARCH_LIMIT`.** Hoy la app solicita un lote limitado por `PROWLARR_SEARCH_LIMIT`, procesa ese lote y después pagina los grupos. **La paginación visible NO reduce la cantidad descargada ni procesada por búsqueda ni los resultados solicitados a Prowlarr** (`page`/`per_page` no reducen el `limit` upstream; sin `page`/`offset` upstream; `PROWLARR_SEARCH_LIMIT` independiente y configurable). Filtros combinados, agrupación, deduplicación y orden idénticos en todas las páginas; rebanadas disjuntas; sin duplicados; no se piden ni procesan páginas upstream innecesarias. Docs alineadas con lo REAL. **Sin cambio de comportamiento en código**; solo definición explícita + pruebas + documentación.

### Semántica exacta (definida en `routes/search.py` y docs)

- `page` 1-based de grupos (≥1); `per_page` def. 16, máx. 50, ≥1.
- `total_groups`: total de grupos tras filtrar+agrupar+ordenar, **sin paginar**; incluye todas las páginas; constante por búsqueda; `0` si no hay; **no** upstream.
- `total_torrents`: total de torrents tras filtrar+deduplicar en todos los grupos; no solo la página; constante; `0` si no hay; **no** upstream.
- `has_more`: `end < total_groups`, `end = page*per_page`; `false` última página, página vacía/fuera de rango, `total_groups==0`; **no** más datos upstream. `results` rebanada `[start:end]`; fuera de rango `[]`.

### Verificación Fase 3

`python -m pytest tests/test_search_pagination.py` (**19 tests**): mocks/fixtures Prowlarr con respuestas **parciales** (inválidos/`null`/campos faltantes/`Results`/metadatos upstream ignorados/truncadas) y **múltiples páginas** (dataset multipágina + upstream paginado no usado); **primera página**, **página intermedia**, **última página** (completa y parcial), **fuera de rango**, **sin resultados**, conteos estables, **sin duplicados** (infohash/nombre+tamaño; más seeders gana), **filtros combinados idénticos en todas las páginas**, orden estable, **no se pide paginación upstream**, `PROWLARR_SEARCH_LIMIT` conservado. Fallan sin la paginación local (verificado en copia temporal sin slicing; árbol intacto). Suite completa `python -m pytest -q`. Fase 1 (`test_diagnostics.py`) y Fase 2 (`test_frontend_phase2.py`, etc.) intactas. Sin dependencias nuevas; sin PyInstaller/build.

### Limitaciones Fase 3

- `total_groups`/`total_torrents`/`has_more` son sobre el conjunto **local procesado** (tras `PROWLARR_SEARCH_LIMIT` y filtros), no un total global de Prowlarr; si Prowlarr trunca aguas arriba (`PROWLARR_SEARCH_LIMIT`, por indexer, `MaxNumResultsPerQuery`, categorías), los totales reflejan lo realmente recibido/procesado.
- `PROWLARR_SEARCH_LIMIT` se pasa como `limit` **por indexer** a Prowlarr (no cap global verificado del combinado); no se garantiza cobertura total del tracker. Paginación no upstream.
- Estabilidad entre páginas asume mismos filtros/orden y misma búsqueda cacheada (5 min); cambios de filtro/orden cambian el conjunto y las rebanadas; cache no coordina entre procesos/workers (sin Redis).
- No se ha podido probar contra una instancia Prowlarr real con indexers paginados en este entorno; la conclusión se apoya en código local + código fuente oficial de Prowlarr verificado.

## Mejora incorporada: Fase 4 — selección y envío de múltiples torrents a Deluge

- **Selección múltiple (frontend).** Checkbox nativo accesible por release (`data-torrent-select`, `aria-label`, eventos delegados, escapado) **solo para torrents aceptables y accesibles** (visibles tras filtros + `magnet`: URI `magnet:` o URL HTTP(S); los "Sin link" no se seleccionan). Selección en `Map`, restaurada tras re-render; **conservada durante la confirmación sin cambios destructivos**; «Cancelar» no la toca; «Limpiar selección» explícito. `static/js/release_compare.js::dedupeKey` expuesto. Barra `#multiSelectBar` + panel de **confirmación** `#multiConfirmPanel`, `aria-live`, `role=status`, `<button type=button>`, `textContent`. **Confirmación antes de enviar; lote vacío no envía.** Resultados individuales por torrent seguros. Fase 1/2/3 intactas; `node --check`.
- **Separación de lotes por obra/temporada.** Cada item lleva `grupo_key`, `obra`, `temporada`, `es_temporada_completa`; no se mezclan obras/temporadas; backend `lotes` por obra+temporada+pack. No se pierde `groupKey`.
- **Deduplicación por magnet o infohash.** Clave = **infohash normalizado** (hex canónico de 40 minúsculas; base32 BitTorrent de 32 caracteres se convierte a hex; `utils.dedupe.extract_infohash` mantiene compatibilidad con hex de 20–42 caracteres) > **magnet normalizado** > **URL `.torrent` normalizada**. `_clave_dedupe` devuelve tuplas y `dedupeKey` strings: no son idénticas como valores, pero son semánticamente equivalentes para prioridades y duplicados. Duplicado dentro del lote → `duplicado`, **no contado, no reenviado**; `total`/`resumen`/`lotes` excluyen duplicados; `duplicados` aparte.
- **Decisión endpoint: crear UNO nuevo `POST /api/deluge/add-batch`, NO tocar `/api/deluge/add`.** Justificación: el endpoint único responde un agregado de un solo torrent; no puede dar **resultado individual por torrent**, **evitar duplicados dentro del lote**, separar **rechazado por validación** vs **error del servicio** ni representar **fallos parciales**; reutilizarlo N veces no garantiza no reenvío duplicado server-side. El lote **reutiliza todo** (no reimplementa): `_is_authorized`, `_download_torrent`, `_is_safe_remote_url`, validación de esquema magnet, `_json_error`, `redact_secrets`, JSON-RPC `auth.login`/`core.add_torrent_magnet`/`core.add_torrent_file`, `limiter 10/min`, config `DELUGE_URL`/`DELUGE_PASSWORD`. **Dos fases** (validar/resolver todo → una sesión + un login → enviar por item; `try` por torrent). **Nada se envía fuera de esas validaciones**; un item rechazado no llega a Deluge. `/api/deluge/add` queda intacto (tests previos verdes).
- **Protección.** `_is_authorized` (`API_SECRET_TOKEN` + **token por sesión** vía `app.py`, `hmac.compare_digest`, `X-Api-Token`/`Bearer`; sin secreto no se exige; **403 sin autorización y sin tocar Deluge**). Frontend envía `X-Api-Token`. **SSRF, magnet y `.torrent`** (SSRF `_is_safe_remote_url`, redirecciones revalidadas, anti TOCTOU `_pinned_targets`, `TORRENT_MAX_BYTES`, `_looks_like_torrent`, esquema HTTP(S)/`magnet:`) conservados; no `str(e)` crudo; `redact_secrets`. **Lote vacío** → **400 seguro**. Credenciales ausentes → 500.
- **Resultados.** `ok` (sin `rechazado`/`error`), `estado` `ok|parcial|error`, `recibidos`, `total` (sin duplicados), `duplicados`, `resumen`, `resultados[]` `enviado|duplicado|rechazado|error`, `lotes[]`. **Fallos parciales no hacen parecer exitoso todo el lote**; un item no detiene a los demás. Etiquetas UI: Enviado / Ya existente o duplicado / Rechazado por validación / Error del servicio.
- **Límites.** Máximo 100 items, 20 descargas HTTP(S), 4096 caracteres para URL/magnet, 500 para título/grupo/obra, 50 para temporada y 120 s de deadline total. Los excesos de límite global rechazan el lote antes de iniciar trabajo externo; campos excesivos rechazan su item; el deadline marca como error y omite el envío de los pendientes.
- **Verificación.** `python -m pytest tests/test_deluge_batch.py` + `tests/test_frontend_phase4.py` + `tests/frontend_phase4_check.js`; **fallan sin la funcionalidad** (verificado en copia temporal sin la Fase 4; árbol intacto). Lote vacío, duplicados (magnet/infohash; base32↔hex; entre obras/temporadas), fallos parciales, resultados individuales, `_is_authorized`, SSRF/magnet/`.torrent`, nada enviado sin validación. Suite completa `python -m pytest -q`; `node --check`. Sin dependencias nuevas; sin PyInstaller/build.
- **Limitaciones Fase 4.** `duplicado` cubre duplicados **dentro del lote**; no se verifica contra `core.get_torrents_status` ni se afirma semántica exacta de `result` de Deluge (repo solo comprueba `add_data.error`); un torrent ya presente en Deluge con respuesta sin `error` se reporta `enviado`. Para `.torrent`, el infohash se extrae del diccionario `info` (SHA-1, parser bencode mínimo sin dependencias) cuando es posible, con fallback a URL normalizada; `.torrent` por URL se deduplica también contra magnets con el mismo infohash. Si `auth.login` falla, ningún item se envía. No probado contra una instancia Deluge real en este entorno.

## Mejoras incorporadas: Fases 5 y 6

### Fase 5 — filtros de subtítulos

- Se mantiene la búsqueda/descarga actual de OpenSubtitles y el idioma español predeterminado. `/api/subtitles/search` acepta `language` en una lista cerrada (`all`, `de`, `en`, `es`, `fr`, `it`, `pt`); `all` omite el parámetro upstream y un valor no admitido devuelve 400 sin consulta externa. El cache existente incorpora el query string.
- El modal incorpora filtros locales por formato de archivo y metadatos reales (`machine_translated`, `ai_translated`, `foreign_parts_only`); no etiqueta como humano lo que no está confirmado. Se conservan el token cacheado, el reintento de autenticación y las descargas actuales.
- Limitación: el filtro de idioma depende de los códigos aceptados por OpenSubtitles; formato y traducción solo pueden filtrar atributos presentes en la respuesta. No se descargan lotes de subtítulos ni se altera la autenticación.

### Fase 6 — exportar e importar colección local

- Se agrega una copia JSON versionada para favoritos e historial (`media-tracker-collection`, versión 1); sigue usando `mt_favorites`/`mt_search_history` y no envía datos al servidor.
- La importación valida esquema y datos, limita el archivo a 32 MB, previsualiza cantidades y permite combinar o reemplazar. Combinar prioriza entradas actuales; el historial sigue limitado a 8. Reemplazar exige confirmación; al cancelar o validar un archivo inválido no se escribe nada.
- Se valida que los pósteres sean HTTPS de `image.tmdb.org`. Antes de escribir ambas claves locales se leen sus valores anteriores; si falla una escritura se intenta restaurarlas ambas, con aviso explícito si falla alguna restauración. Se actualizan README y esta especificación.
- Limitación: solo se importa el formato/version actual; no se agrega una watchlist ni migración de copias externas sin versión.
- **Verificación final:** `python -m pytest tests/test_frontend_phase2.py tests/test_frontend_phase4.py tests/test_frontend_phase5.py tests/test_frontend_phase6.py -q` (35 aprobadas); `python -m pytest -q` (311 aprobadas); cobertura total 83.45 %; `node --check` y los checks Node de las Fases 2/4/5/6 terminaron correctamente.

## Consideraciones operativas

- Redis es opcional; sin él, la caché y los contadores de rate limit son locales al proceso y no sobreviven reinicios.
- La deduplicación de búsquedas simultáneas también es local al proceso; Redis no coordina ese lock entre workers.
- En desarrollo se permite el valor predeterminado de `SECRET_KEY` con advertencia; en producción debe configurarse una clave propia, generable con `python -c "import secrets; print(secrets.token_hex(32))"`, o el arranque falla.
- Con `API_SECRET_TOKEN` vacío, la app permanece en modo local sin autenticación y debe escuchar en `127.0.0.1`. Con el secreto configurado, `/` y `/diagnostico` muestran login; se emite token de sesión solo tras autenticar, y las rutas sensibles aceptan dicho token o el secreto por header. Login: 5/min. Cookie `HttpOnly`/`SameSite=Lax`; configurar `SESSION_COOKIE_SECURE=true` en HTTPS.
