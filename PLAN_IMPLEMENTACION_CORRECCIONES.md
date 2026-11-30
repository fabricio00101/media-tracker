# Plan de implementación: correcciones tras la revisión de Fases 1-6

## 0. Contexto y objetivo

Este documento es un encargo para un agente de implementación. La app Media Tracker tiene implementadas (sin commitear) las Fases 1-6 de `OPENCODE_IMPLEMENTATION_PROMPT.md`:

- Fase 1: diagnóstico de integraciones (`/api/internal/status`, `/diagnostico`).
- Fase 2: comparación de releases y filtros guardados en URL.
- Fase 3: paginación local documentada (no se confirmó paginación upstream de Prowlarr).
- Fase 4: envío múltiple a Deluge (`POST /api/deluge/add-batch`).
- Fase 5: filtros de subtítulos.
- Fase 6: export/import local de favoritos e historial.

Una revisión estática detectó riesgos de autenticación, filtración de información, límites de lote, selección obsoleta y deuda técnica. El objetivo es corregirlos **sin romper las funcionalidades existentes**, ejecutar las pruebas necesarias y entregar un informe verificable.

## 1. Reglas de trabajo obligatorias

Antes de editar:

1. Lee `AGENTS.md`, `WORKFLOW.md`, `PROJECT_SETUP_TEMPLATE.md`, `OPENCODE_IMPLEMENTATION_PROMPT.md`, `spec.md`, `plan.md` y `README.md`.
2. Ejecuta `git status` y `git diff`. **Hay cambios sin commitear y archivos sin seguimiento de Fases 1-6: no los sobrescribas, no los reviertas y no los commitees.**
3. Trabaja como único editor. No ejecutes dos agentes en paralelo sobre los mismos archivos.
4. No hagas `commit`, `push`, `merge`, cambio de rama, `reset`, `clean` ni eliminación de archivos.
5. No instales dependencias nuevas. No toques `dist/` ni `build/`. No ejecutes PyInstaller salvo que el alcance lo requiera.
6. No leas ni imprimas valores de `.env` ni secretos. No los incluyas en logs, respuestas, tests ni documentos.
7. Mantén cada cambio acotado a la tarea. No reformatees archivos completos ni refactorices código ajeno.
8. Si una tarea no se puede completar con seguridad, detente, documenta el motivo y no improvises un cambio destructivo.
9. Después de cada tarea: revisa `git diff`, ejecuta las pruebas enfocadas y corrige antes de pasar a la siguiente.
10. Al final: ejecuta la verificación completa, revisa `git status`/`git diff` y entrega el informe del apartado 10.

## 2. Orden de ejecución

1. Autenticación y sesión (P0).
2. `SECRET_KEY` y cookies (P0).
3. Protección de diagnóstico (P0).
4. Mensajes SSRF seguros (P1).
5. Redacción robusta de secretos (P1).
6. Límites de `add-batch` (P1).
7. Poda de selección múltiple (P2).
8. Código muerto de deduplicación (P2).
9. Restauración atómica de la importación de Fase 6 (P2, verificar primero).
10. Correcciones de documentación (P3).
11. Verificación final e informe.

No cambies el orden sin justificarlo: la autenticación condiciona los tests y la UI de las tareas siguientes.

---

## 3. Tarea P0: autenticación y sesión

### Problema confirmado

- `GET /` entrega un token de sesión a cualquier visitante (`app.py:255-264`).
- `_aceptar_token_de_sesion()` permite que ese token sustituya a `API_SECRET_TOKEN` en Deluge (`app.py:234-249`).
- `/diagnostico` también emite token sin autenticar (`routes/diagnostics.py:91-95`).
- Con `API_SECRET_TOKEN` configurado, cualquier visitante puede obtener un token y llamar a endpoints sensibles.

### Diseño requerido

Implantar autenticación por sesión del lado servidor, sin exponer `API_SECRET_TOKEN` al navegador.

**Modo local sin secreto (`API_SECRET_TOKEN` vacío):**
- Mantener el comportamiento actual (no se exige credencial) para no romper el uso local.
- Documentar que la app debe escuchar en `127.0.0.1` y no exponerse en red.

**Modo protegido (`API_SECRET_TOKEN` definido):**
- Los endpoints sensibles (`/api/deluge/add`, `/api/deluge/add-batch`, `/api/internal/status`) exigen **una** de estas dos cosas:
  - `X-Api-Token: <API_SECRET_TOKEN>` o `Authorization: Bearer <API_SECRET_TOKEN>` (clientes/API), o
  - token de sesión válido emitido **solo después de autenticarse**.
- Un token de sesión emitido a un visitante no autenticado **nunca** es válido.
- `_token_de_sesion_valido()` debe exigir `session.get("api_authenticated") is True` además de comparar el token.
- `/` y `/diagnostico`:
  - Si `API_SECRET_TOKEN` está vacío: comportamiento actual.
  - Si está definido y la sesión no está autenticada: renderizar una página mínima de login (`templates/auth.html`) sin token de sesión y sin valores de entorno.
  - Si está definido y la sesión está autenticada: renderizar la página normal y el token de sesión.

### Endpoints nuevos

- `POST /api/auth/session`
  - Acepta JSON `{ "token": "..." }` o formulario `token=...`.
  - Compara en tiempo constante con `API_SECRET_TOKEN`.
  - Éxito: `session.clear()`, `session["api_authenticated"] = True`, `session["api_token"] = secrets.token_urlsafe(32)`, responde `204` o `{"ok": true}`.
  - Fallo: `401` con mensaje genérico; no revela si el secreto existe.
  - Rate limit: `5 per minute`.
  - No registra el token recibido.
- `POST /api/auth/logout`
  - `session.clear()`, responde `204`.
  - Opcional para la UI; no debe romper nada si no se usa.

### Frontend

- `templates/auth.html`: formulario mínimo (token + submit), sin frameworks nuevos, con `autocomplete="current-password"`, mensaje de error genérico y `CSRF`/origen same-site.
- `index.html` y `diagnostico.html`: solo reciben `api_token` cuando la sesión está autenticada o cuando no hay secreto.
- Mantener el uso actual de `meta[name="api-token"]` en `app.js` y `diagnostico.js`.
- No guardar `API_SECRET_TOKEN` en `localStorage`, `sessionStorage`, cookies legibles ni HTML.

### Cookies y CSRF

- Configurar en `app.py`:
  - `SESSION_COOKIE_HTTPONLY = True`
  - `SESSION_COOKIE_SAMESITE = "Lax"`
  - `SESSION_COOKIE_SECURE = True` solo si la app se sirve por HTTPS (detectar por configuración, no hardcodear).
- El token de sesión viaja por header `X-Api-Token`, no por cookie, lo que mitiga CSRF en las rutas sensibles.
- No añadir CORS abierto.

### Tests obligatorios

Añadir/actualizar tests (usar `app.test_client()` y `monkeypatch` de configuración):

1. Sin `API_SECRET_TOKEN`: `/` responde 200 y sigue emitiendo token (comportamiento local).
2. Con `API_SECRET_TOKEN` y sin sesión: `/` responde con login, **no** incluye el token de sesión ni el secreto.
3. `POST /api/auth/session` con token incorrecto: 401; no autentica.
4. `POST /api/auth/session` con token correcto: autentica; `/` posterior incluye token de sesión.
5. Token de sesión de visitante no autenticado: rechazado en `/api/deluge/add`, `/api/deluge/add-batch` y `/api/internal/status`.
6. `X-Api-Token` con `API_SECRET_TOKEN` correcto: aceptado aunque no haya sesión.
7. `API_SECRET_TOKEN` configurado y sesión autenticada: token de sesión aceptado.
8. Logout invalida la sesión.
9. Los mensajes de error no contienen el secreto.

### Criterios de aceptación

- No existe ningún camino por el que un visitante no autenticado obtenga un token de sesión válido cuando `API_SECRET_TOKEN` está definido.
- Los clientes API siguen pudiendo usar `API_SECRET_TOKEN` por header.
- La UI local sin secreto sigue funcionando igual.
- Todos los tests nuevos pasan y los existentes no se rompen.

---

## 4. Tarea P0: `SECRET_KEY` y configuración de producción

### Problema confirmado

`config.py:14-17` usa una `SECRET_KEY` por defecto conocida. Si se expone la app, se pueden forjar sesiones.

### Cambios

- En `config.validate_config()`:
  - Si el entorno es producción (`FLASK_ENV=production` o `APP_ENV=production`) y `SECRET_KEY == DEFAULT_SECRET_KEY`: lanzar `RuntimeError` con mensaje claro y detener el arranque.
  - En desarrollo: mantener el warning actual.
- Añadir tests de `validate_config()` para ambos casos. No ejecutar el servidor real.
- Documentar en `README.md`/`spec.md` que `SECRET_KEY` es obligatoria en producción y cómo generarla (`python -c "import secrets; print(secrets.token_hex(32))"`), sin mostrar valores reales.

### Criterios de aceptación

- Producción con `SECRET_KEY` por defecto no arranca.
- Desarrollo sigue arrancando con warning.
- No se rompen tests existentes de configuración.

---

## 5. Tarea P0: proteger `/diagnostico`

Incluida en la tarea P0 de autenticación, pero verificar explícitamente:

- `/diagnostico` no emite token si `API_SECRET_TOKEN` está definido y no hay sesión autenticada.
- `/api/internal/status` exige secreto o sesión autenticada.
- La página de diagnóstico no muestra valores de `.env` ni URLs privadas.
- Tests: acceso sin auth -> login/403; con auth -> 200 y payload sin secretos.

---

## 6. Tarea P1: mensajes SSRF seguros

### Problema confirmado

`routes/deluge.py:87-116` devuelve al cliente el hostname y la IP resuelta en el mensaje de rechazo. Ese mensaje llega a la respuesta de `add-batch` y permite reconocimiento de red.

### Cambios

- `_remote_url_rejection_reason(url)` debe devolver solo mensajes genéricos y seguros:
  - esquema no permitido: `"solo se permiten URLs HTTP o HTTPS"`;
  - sin host: `"la URL no contiene un host"`;
  - DNS fallido: `"la URL no pudo resolverse"`;
  - destino bloqueado: `"la URL apunta a un destino no permitido"`.
- El detalle (hostname/IP) se registra **solo en logs**, con `redact_secrets`, nunca en la respuesta HTTP.
- Revisar `_pinned_targets` y `_download_torrent` para que sus mensajes al cliente tampoco incluyan host, IP, usuario ni ruta sensible.
- Mantener la misma respuesta para DNS fallido, IP bloqueada y timeout, para no crear un oráculo.
- Verificar que `add_to_deluge` y `add_batch_to_deluge` no devuelvan `str(e)` ni mensajes internos.

### Tests

- Simular URL a `127.0.0.1`, `localhost`, `169.254.169.254`, DNS inválido y esquema `file://`.
- Afirmar que la respuesta JSON no contiene `127.0.0.1`, `localhost`, la IP resuelta, `http://`, `https://` ni el hostname de prueba.
- Afirmar que el log (capturado con `caplog`) sí contiene el detalle redactado y no el secreto.
- Mantener los tests existentes de SSRF; actualizar solo los mensajes esperados.

### Criterios de aceptación

- Ningún mensaje de error HTTP revela hostname, IP, usuario, contraseña ni ruta interna.
- La validación SSRF sigue bloqueando los mismos destinos que antes.
- No se debilita la revalidación de redirecciones.

---

## 7. Tarea P1: redacción robusta de secretos

### Problema confirmado

`utils/security.py:8-15` solo redacta `clave=valor` para unas pocas claves. No cubre:
- `https://usuario:contraseña@host/...`
- `redis://:contraseña@host/0`
- `Authorization: Bearer <token>`
- JSON `"password": "..."` / `"token": "..."`
- claves como `access_token`, `client_secret`, `apikey`, `key`.

### Cambios

Ampliar `redact_secrets()` con patrones que cubran, como mínimo:

1. Userinfo en URLs: `(https?|redis|rediss)://[^/@\s]+@` -> `\1://***@`.
2. Query/payload: `(api[_-]?key|access[_-]?token|refresh[_-]?token|token|password|passwd|secret|client[_-]?secret|key)=([^&\s,}"']+)`.
3. Header: `(?i)(authorization\s*:\s*bearer\s+)\S+` -> `\1***`.
4. JSON con comillas: `"(password|token|secret|api[_-]?key)"\s*:\s*"[^"]*"`.

- Aplicar `redact_secrets` antes de cualquier `logging.*` que incluya URLs, excepciones de `requests`, configuración o cuerpos de respuesta.
- Revisar como mínimo: `app.py` (Redis), `config.py` (validación y URLs), `routes/deluge.py` (SSRF, `.torrent`, Deluge), `routes/subtitles.py`, `services/*` y `routes/search.py`.
- No loguear `config.API_SECRET_TOKEN`, `DELUGE_PASSWORD`, `PROWLARR_API_KEY`, `TMDB_API_KEY`, `OPENSUBTITLES_*` ni valores de `.env`.
- No cambiar el comportamiento funcional; solo la representación en logs.

### Tests

En `tests/test_security.py` añadir casos con cadenas representativas y afirmar que el secreto original no aparece y que sí aparece `***`. Incluir:

- URL HTTP con userinfo.
- URL Redis con contraseña.
- Header Bearer.
- JSON con password/token.
- Query con `api_key` y `access_token`.
- Cadena que combine varios.

### Criterios de aceptación

- Ningún secreto de los casos de prueba aparece en el texto redactado.
- Los tests existentes de seguridad siguen pasando.
- No se redacta de más el contenido no sensible que la UI necesita mostrar.

---

## 8. Tarea P1: límites de `add-batch`

### Problema confirmado

`routes/deluge.py:618-632` solo exige que `items` sea una lista no vacía. No hay máximo de items ni de longitud de campos; las descargas `.torrent` son secuenciales con timeout de 120 s cada una.

### Cambios

Definir constantes (preferiblemente en `config.py` con posibilidad de override por entorno, o en `routes/deluge.py` si se mantiene simple):

- `MAX_BATCH_ITEMS = 100`
- `MAX_BATCH_TORRENT_DOWNLOADS = 20`
- `MAX_MAGNET_LENGTH = 4096`
- `MAX_TITLE_LENGTH = 500`
- `MAX_GRUPO_KEY_LENGTH = 500`
- `MAX_OBRA_LENGTH = 500`
- `MAX_TEMPORADA_LENGTH = 50`
- `BATCH_TOTAL_TIMEOUT_SECONDS = 120`

Comportamiento:

1. Si `len(items) > MAX_BATCH_ITEMS`: `400` con mensaje seguro, sin descargar ni enviar nada.
2. Si hay más de `MAX_BATCH_TORRENT_DOWNLOADS` items que requieran descargar `.torrent` por HTTP(S): `400` antes de cualquier descarga.
3. Campos demasiado largos: ese item se marca `rechazado` con mensaje seguro; no se envía.
4. Deadline total: antes de cada descarga/envío, comprobar `time.monotonic()` contra el deadline. Si se agota:
   - los items aún no procesados se marcan `error` con mensaje seguro;
   - no se envían;
   - el lote responde `ok=false`, `estado="parcial"` o `"error"` según corresponda;
   - nunca se reporta éxito total.
5. Mantener intactas las validaciones SSRF, magnet, `.torrent`, autenticación y dedupe.
6. No cambiar el contrato de resultados individuales (`enviado`, `duplicado`, `rechazado`, `error`).

### Tests

- `MAX_BATCH_ITEMS + 1` items -> 400; no se llama a Deluge.
- `MAX_BATCH_TORRENT_DOWNLOADS + 1` URLs `.torrent` -> 400; no se descarga.
- Campos demasiado largos -> `rechazado`; el resto del lote sigue.
- Deadline agotado con `monkeypatch` de `time.monotonic` -> items restantes `error`; no se envían; `ok=false`.
- Lote dentro de límites -> mismo comportamiento que antes.
- Tests negativos: sin los límites, los tests deben fallar.

### Criterios de aceptación

- Un lote grande no puede bloquear el worker ni generar descargas ilimitadas.
- Los límites son explícitos y están documentados.
- No se rompe el envío normal.

---

## 9. Tarea P2: poda de selección múltiple

### Problema confirmado

`renderResults()` vacía y re-renderiza (`static/js/app.js:1398-1404`) pero no poda `seleccionados`; `enviarSeleccionados()` envía todo el `Map` (`app.js:1706-1716`). Tras cambiar vista o búsqueda, podrían enviarse torrents que ya no están en los resultados.

### Cambios

1. En `static/js/release_compare.js`, añadir una función pura exportada:
   - `pruneSelection(selectionMap, torrents)` o `pruneSelection(keys, torrents)`.
   - Debe eliminar las claves de selección que no correspondan a ningún torrent del conjunto actual.
   - Debe usar la misma función de clave que `dedupeKey` (infohash normalizado > magnet > URL).
2. En `static/js/app.js`:
   - Llamar a `MTReleaseCompare.pruneSelection(...)` después de asignar `globalCurrentResults` y después de `renderResults()`.
   - No limpiar la selección al cambiar solo de vista: solo eliminar entradas ausentes.
   - Llamar a `actualizarBarraSeleccion()` después de podar.
   - Al iniciar una búsqueda nueva, podar contra los nuevos resultados; si el usuario quiere limpiar todo, usar «Limpiar selección».
3. Mantener la selección durante la confirmación (no limpiar en `mostrarConfirmacionMulti` ni en `enviarSeleccionados`).
4. No cambiar el contrato de `data-torrent-select`, `data-multi-*` ni los checkboxes.

### Tests

- Node (`tests/frontend_phase4_check.js` o un nuevo check): `pruneSelection` elimina claves ausentes, conserva las presentes, no muta el mapa original si se documenta como pura, y respeta prioridad infohash/magnet/URL.
- Python (`tests/test_frontend_phase4.py`): verificar que `app.js` llama a `pruneSelection` y que `renderResults` no borra la selección completa.
- Caso manual cubierto por test: seleccionar A y B; cambiar vista -> ambos siguen; nueva búsqueda sin B -> B desaparece y la barra muestra 1.

### Criterios de aceptación

- No se puede enviar un torrent que ya no está en los resultados actuales.
- Cambiar de vista conserva la selección.
- La barra y el panel de confirmación reflejan el conteo real.

---

## 10. Tarea P2: código muerto de deduplicación

### Problema confirmado

`utils/dedupe.py:382-397` tiene código inalcanzable después de un `return`. `apply_deduplication_to_processed` (`utils/dedupe.py:398-420`) usa una importación dudosa y variables que pueden no existir.

### Cambios

1. Ejecuta `grep`/`Select-String` para localizar todos los usos de `apply_deduplication_to_processed` y `select_deduplicated_indices`.
2. Si `apply_deduplication_to_processed` no se usa: eliminarla junto con el bloque inalcanzable posterior al `return`.
3. Si se usa: corregir la importación, las variables y añadir tests; no dejar código muerto.
4. Verificar que `select_deduplicated_indices` termina en su `return` y que no queda código inalcanzable.
5. No cambiar la semántica de deduplicación que usan las Fases 3/4.

### Tests

- `python -m pytest tests/test_security.py tests/test_search_pagination.py tests/test_deluge_batch.py -q` (o los tests que cubran dedupe) en verde.
- Añadir un test de importación/ejecución de la función si se conserva.

### Criterios de aceptación

- No hay código inalcanzable después de un `return` en `utils/dedupe.py`.
- No hay imports rotos ni funciones que fallen al invocarse.
- La deduplicación existente sigue igual.

---

## 11. Tarea P2: restauración atómica de importación (Fase 6)

### Problema a verificar

El revisor señaló que `persistImportedCollection` (`static/js/app.js`, alrededor de 418-437) podría restaurar solo `mt_favorites` si falla la escritura de `mt_search_history`. **Verificar primero en el código actual antes de cambiar nada.**

### Cambios si se confirma

- Capturar `previousFavorites` y `previousHistory` antes de escribir.
- Escribir ambas claves dentro de un `try`.
- En `catch`, restaurar **ambas** claves (o eliminarlas si antes no existían).
- No dejar una importación a medias.
- Añadir un test Node/Python que simule fallo de `localStorage.setItem` en la segunda clave y verifique que la primera se restaura.

### Si no se confirma

- No cambiar código; documentar en el informe que la revisión previa era incorrecta y citar la línea que ya restaura ambos valores.

### Criterios de aceptación

- Una importación fallida no deja favoritos e historial en estados inconsistentes.
- El comportamiento normal de importar/exportar no cambia.

---

## 12. Tarea P3: correcciones de documentación

Actualizar solo lo necesario y con diffs acotados:

- `spec.md` y `plan.md`:
  - Aclarar que `_clave_dedupe` (backend, tuplas) y `dedupeKey` (frontend, strings) son **semánticamente equivalentes, no idénticos**.
  - Documentar el infohash canónico (40 hex / 32 base32) y la aceptación laxa (20-42 hex) como compatibilidad, si se mantiene.
  - Documentar la nueva autenticación por sesión, el modo local sin secreto y el modo protegido con `API_SECRET_TOKEN`.
  - Documentar los límites de `add-batch`.
- `README.md`:
  - Añadir la configuración de `SECRET_KEY` en producción y el flujo de login cuando `API_SECRET_TOKEN` está definido.
  - Aclarar que la app sin secreto debe quedarse en `127.0.0.1`.
- `plan.md`:
  - No afirmar recuentos de tests que no se hayan ejecutado. Sustituir «288 aprobadas» por el resultado real de la verificación final o marcarlo como pendiente.
- `PROJECT_SETUP_TEMPLATE.md`: actualizar solo si cambian comandos, variables de entorno o convenciones. No añadir secciones innecesarias.
- No modificar `OPENCODE_IMPLEMENTATION_PROMPT.md` ni `AGENTS.md` salvo que sea estrictamente necesario; si se hace, explicarlo.

---

## 13. Verificación final

Ejecutar en este orden y guardar la salida real de cada comando:

### 13.1 Pruebas enfocadas por área

```powershell
python -m pytest tests/test_security.py tests/test_app.py tests/test_diagnostics.py -q
python -m pytest tests/test_deluge_batch.py tests/test_search_pagination.py -q
python -m pytest tests/test_frontend_phase2.py tests/test_frontend_phase4.py tests/test_frontend_phase5.py tests/test_frontend_phase6.py -q
```

### 13.2 Suite completa

```powershell
python -m pytest -q
```

### 13.3 Cobertura (si el entorno la tiene configurada; CI usa umbral 70 %)

```powershell
python -m pytest --cov=. --cov-report=term-missing --cov-fail-under=70
```

Si el comando de cobertura no está disponible o falla por configuración preexistente, documentarlo y ejecutar la suite normal; no instalar dependencias.

### 13.4 JavaScript

```powershell
node --check static/js/app.js
node --check static/js/release_compare.js
node --check static/js/subtitle_filters.js
node --check static/js/collection_backup.js
node --check static/js/diagnostico.js
node tests/frontend_phase2_check.js
node tests/frontend_phase4_check.js
node tests/frontend_phase5_check.js
node tests/frontend_phase6_check.js
```

### 13.5 Smoke con test client (no requiere servidor real)

Añadir o ejecutar un test que compruebe:

- `GET /` en modo local -> 200.
- `GET /` con secreto y sin sesión -> login, sin token.
- `POST /api/auth/session` correcto/incorrecto.
- `GET /api/internal/status` sin auth -> 401/login; con auth -> 200.
- `POST /api/deluge/add-batch` vacío -> 400; sin auth -> 403.
- Ninguna respuesta contiene secretos ni IPs privadas.

### 13.6 Estado de git

```powershell
git status --short
git diff --stat
```

No hacer commit. Reportar archivos modificados y nuevos.

### 13.7 Prueba negativa (recomendada)

Sobre una copia temporal fuera del repo (no modificar el árbol real), revertir una corrección clave (por ejemplo, la comprobación `session["api_authenticated"]`) y verificar que los tests nuevos fallan. Documentar el resultado.

---

## 14. Informe final obligatorio

El agente debe entregar un informe en español con estas secciones:

1. **Resumen ejecutivo**: qué se corrigió y si la app queda usable/entregable.
2. **Tareas completadas**: P0/P1/P2/P3, con archivos y líneas relevantes.
3. **Decisiones de diseño**: especialmente el flujo de autenticación y los límites de lote.
4. **Archivos modificados/creados**: lista y `git diff --stat`.
5. **Tests añadidos/actualizados**: qué cubren y qué no.
6. **Resultados reales de comandos**: salida exacta (nº de passed/failed) de cada comando del apartado 13. No afirmar que algo pasó sin la salida.
7. **Matriz de verificación de autenticación**: tabla con los 9 casos del apartado 3 y su resultado.
8. **Riesgos residuales y limitaciones**: lo que no se pudo verificar (por ejemplo, Deluge/Prowlarr reales, navegador real, cobertura).
9. **Pendientes**: tareas no completadas y motivo.
10. **Estado de git**: sin commit, archivos sin seguimiento y advertencias (LF/CRLF, etc.).

## 15. Definición de terminado

- Todas las tareas P0 y P1 completadas.
- P2/P3 completadas o documentadas con motivo.
- `python -m pytest -q` en verde.
- Cobertura ≥70 % si el comando está disponible.
- Todos los `node --check` y checks Node en verde.
- Tests de autenticación, SSRF, redacción, límites de lote y poda de selección presentes y pasando.
- Documentación coherente con el comportamiento real.
- Sin commit, sin push, sin cambios destructivos.
- Informe final entregado con resultados reales.
