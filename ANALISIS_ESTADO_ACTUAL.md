# Análisis del estado actual de Media Tracker

> Inspección estática del repositorio en `main`, commit `b13700a` (1 de diciembre de 2026). Describe la implementación del código; no se inició una instancia ni se ejecutaron pruebas para elaborar este informe.

## Resumen ejecutivo

Media Tracker es una aplicación web local construida con Python y Flask. Su recorrido central es buscar películas, series y documentales en Prowlarr, agrupar los releases, enriquecerlos con datos de TMDB y comparar sus atributos antes de copiarlos o enviarlos a Deluge. La interfaz principal es una sola página con resultados dinámicos; el acceso autenticado y el diagnóstico son páginas separadas. Colección e historial viven en el navegador, no en una base de datos.

La identidad visual vigente es **«Cartelera viva»**: fondo amarillo cálido, superficies color papel, tinta azul, acentos coral, bordes firmes y titulares condensados. El sistema está documentado en [DESIGN.md](DESIGN.md), y el propósito y los límites del producto en [PRODUCT.md](PRODUCT.md).

La principal diferencia visual encontrada es que la plantilla de errores ([templates/error.html](templates/error.html)) todavía usa una identidad anterior oscura, violeta y basada en Inter. Las pantallas de inicio de sesión y diagnóstico sí usan la paleta actual, aunque implementan sus estilos de manera independiente y más sencilla.

## 1. Arquitectura y recorrido de datos

```text
Navegador
  ├─ templates/*.html + static/js/*.js
  ├─ GET /api/search
  │    └─ Prowlarr → filtros, deduplicación y agrupación → TMDB → navegador
  ├─ GET /api/subtitles/* → OpenSubtitles
  ├─ POST /api/deluge/* → validación → Deluge
  └─ GET /api/internal/status → diagnóstico de integraciones
```

La aplicación no usa framework de frontend ni base de datos relacional. Flask sirve las plantillas y los recursos estáticos; JavaScript vanilla gestiona las búsquedas, los controles de la página y los diálogos. Las integraciones y el procesamiento están separados del enrutamiento HTTP.

### Estructura relevante

| Ruta | Responsabilidad actual |
| --- | --- |
| `app.py` | Crea Flask, configura sesión, cabeceras, CSP, errores, caché y rate limiting; registra los blueprints y sirve `/`. |
| `config.py` | Lee y valida configuración desde el entorno y `.env`: Prowlarr, TMDB, Deluge, OpenSubtitles, Redis y seguridad. |
| `extensions.py` | Define las instancias compartidas de Flask-Caching y Flask-Limiter. |
| `routes/` | Endpoints HTTP por responsabilidad: búsqueda, autenticación, Deluge, subtítulos y diagnóstico. |
| `services/` | Comunicación con Prowlarr, TMDB, OpenSubtitles y comprobaciones de integraciones; procesamiento de resultados. |
| `utils/` | Validación de parámetros, deduplicación, metadatos de releases, idioma, audio y seguridad. |
| `templates/` | Cuatro vistas HTML: inicio, autenticación, diagnóstico y errores. |
| `static/js/` | Lógica de la interfaz, comparación, subtítulos, copias de colección, autenticación y diagnóstico. |
| `tests/` | Pruebas Python y comprobaciones de frontend para búsqueda, integraciones, validación y regresiones. |
| `assets/` | Recursos del proyecto; incluye la captura enlazada desde el README y los metadatos sociales. |
| `app.spec` | Configuración de PyInstaller; incorpora `templates`, `static` y `assets` al ejecutable. |
| `iniciar-media-tracker.bat` | Lanzador de Windows para FlareSolverr, `dist\app.exe` y el navegador. |

Inventario de módulos de la aplicación:

```text
routes/
  auth.py           sesión de acceso
  deluge.py         envío individual y por lotes
  diagnostics.py    página y API de diagnóstico
  search.py         endpoint de búsqueda
  subtitles.py      búsqueda y descarga de subtítulos
services/
  diagnostics.py    comprobaciones de integraciones
  prowlarr_service.py consulta de indexers
  search_service.py filtrado, deduplicación, agrupación y orden
  subtitles.py      token y autenticación de OpenSubtitles
  tmdb.py           metadatos y duración
utils/
  audio_patterns.py detección de formatos de audio
  dedupe.py         normalización y deduplicación de releases
  language_detector.py detección de idioma
  media_meta.py     lectura de metadatos inferidos del release y estimación
  security.py       redacción de secretos
  validators.py     validación de parámetros
templates/
  auth.html, diagnostico.html, error.html, index.html
static/js/
  app.js, auth.js, collection_backup.js, diagnostico.js,
  release_compare.js, subtitle_filters.js
```

La suite se encuentra en `tests/`: `test_app.py`, `test_search*.py`, `test_deluge*.py`, `test_subtitles*.py`, `test_tmdb.py`, `test_diagnostics.py`, `test_security.py`, `test_validators.py`, `test_dedupe.py`, `test_media_meta.py`, `test_frontend*.py` y `test_review_fixes.py`, además de comprobaciones JavaScript `frontend_*_check.js`. `conftest.py` comparte fixtures de pruebas.

Módulos destacados:

- `routes/search.py` valida los parámetros, controla caché/concurrencia y pagina los grupos ya procesados. `services/search_service.py` filtra, agrupa, enriquece y ordena; `services/prowlarr_service.py` consulta Prowlarr.
- `routes/deluge.py` atiende envío individual y por lotes. La lógica valida magnets y URLs de `.torrent` antes de comunicarse con Deluge.
- `routes/subtitles.py` ofrece búsqueda y descarga; `services/subtitles.py` gestiona el token de OpenSubtitles.
- `routes/diagnostics.py` sirve la pantalla y el endpoint JSON; `services/diagnostics.py` verifica Prowlarr, TMDB, OpenSubtitles, Deluge y Redis.
- En el navegador, `static/js/app.js` coordina el flujo principal; `release_compare.js`, `subtitle_filters.js` y `collection_backup.js` encapsulan comparación, filtros de subtítulos y respaldo local.

## 2. Pantallas y superficies de interfaz

### 2.1 Inicio y buscador — `GET /`

Es la pantalla central y concentra el flujo de uso. No hay una barra de navegación tradicional: la jerarquía empieza con un encabezado centrado, continúa con el formulario y filtros, y desemboca en los resultados.

**Encabezado.** Presenta la leyenda «Curaduría Cinematográfica & Indexación», el titular «Una película para descubrir.» y un texto breve sobre explorar y transferir releases. La tipografía de display convierte los titulares a mayúsculas. Debajo aparece el botón **Mi Colección Guardada**.

**Búsqueda y filtros.** El formulario es una superficie color papel con borde dorado. Incluye:

- Campo de búsqueda por título, director o palabras clave y botón azul **Buscar**.
- Historial reciente, que aparece cuando hay entradas guardadas, con acción para limpiarlo.
- Categoría de búsqueda: Todos, Películas, Series o Documentales.
- Filtros avanzados inicialmente ocultos: tamaño mínimo, idiomas detectados (Latino, Castellano, Sub y Otros), HDR, HEVC/x265, solo SDR y umbral de calidad BPP.
- Filtros rápidos de calidad: ALL, REMUX, 4K UHD, 1080p y WEBRip; la plantilla inicia en 1080p.
- Acción **Guardar filtros actuales**, que actualiza la URL y copia un enlace; no crea una configuración en el servidor.

**Resultados.** La sección aparece tras una búsqueda. En su cabecera se muestra el total de obras junto a:

- Selector de comparación **Detallada** (predeterminada) o **Compacta**.
- Orden por seeders, calidad estimada/BPP, año o título.
- Exportación de los resultados cargados a JSON o CSV.
- Una barra contextual para seleccionar varios torrents y enviarlos a Deluge, con confirmación y resultados individuales.

Los grupos se apilan verticalmente. Cada tarjeta usa superficie color papel y contiene una imagen de póster real de TMDB, o un marcador neutro si falta; título y año; sinopsis truncada; acción de subtítulos; y una sección desplegable «Ver N Torrents Disponibles». El póster ocupa una franja de hasta 400 px de alto y usa recorte `object-cover`. El botón **Cargar Más Resultados** agrega páginas cuando el backend indica que quedan grupos.

La vista detallada presenta una tabla comparativa por obra, con release, fuente, video, HDR, audio, tamaño, seeders, idioma, BPP, evaluación técnica, tracker y acciones. En grupos de varios releases resalta los mejores valores disponibles. La tabla puede desplazarse horizontalmente y está etiquetada para lector de pantalla. La vista compacta convierte cada release en una fila oscura con chips de metadatos, badges de calidad/idioma y acciones. Ambas muestran `—` para datos ausentes; el puntaje técnico se presenta como estimación, no como medición del archivo.

**Carga, error y vacío.** Una barra azul fina en el borde superior señala actividad; el texto y spinner del botón también cambian durante la búsqueda. Los errores se presentan en una alerta visible en la página. Los resultados vacíos tienen mensajes diferenciados para búsqueda sin coincidencias y filtros locales que dejan cero obras. La paginación conserva el control en la página, en lugar de reemplazarlo por navegación de ruta.

**Pie.** Cierra la página con la marca Media Tracker, la descripción «Archivo Cinematográfico & Gestor Técnico» y el copyright.

### 2.2 Colección guardada — diálogo dentro del inicio

Se abre desde **Mi Colección Guardada**. Es una ventana modal color papel, con encabezado de título, icono y cierre; ocupa hasta 90 % de la altura y limita el ancho a una superficie amplia. El contenido interno tiene scroll.

La primera sección permite exportar o importar una copia JSON. Tras seleccionar un archivo se muestra un resumen y las acciones **Combinar**, **Reemplazar datos actuales** y **Cancelar**; reemplazar exige confirmación adicional. Debajo, los favoritos se muestran en una grilla que pasa de una a dos columnas en pantallas amplias. Cada ficha incluye miniatura, título/año, sinopsis, eliminar y **Buscar Torrents**. Si no hay favoritos, se muestra un estado vacío.

La colección y el historial se guardan en `localStorage` (`mt_favorites` y `mt_search_history`). El archivo de respaldo se valida y procesa en el navegador; no se envía al servidor.

### 2.3 Subtítulos — diálogo dentro del inicio

Ventana modal color papel, más estrecha que la colección, con encabezado y cierre. Su contenido desplazable incluye un indicador superpuesto de carga, un selector de episodio para series con varios episodios y filtros en una grilla responsive:

- Idioma (español predeterminado, todos, inglés, portugués, francés, italiano o alemán).
- Formato (SRT, ASS, SSA, VTT, SUB u otros).
- Tipo de traducción/accesibilidad según metadatos recibidos.

Los resultados son tarjetas azul oscuro de carácter técnico: idioma y rating en badges, nombre de archivo, formato y etiquetas de traducción; incluyen botón azul de descarga cuando hay un identificador descargable. La pantalla contempla resumen de coincidencias, vacío por ausencia de resultados o filtros y error con enlace para búsqueda manual.

### 2.4 Acceso — plantilla `auth.html`

Se muestra en `/` y también al abrir `/diagnostico` cuando `API_SECRET_TOKEN` está configurado y no existe una sesión autenticada. Es una pantalla mínima: fondo amarillo, tarjeta central crema con borde dorado y sombra desplazada, marca en Impact, explicación, campo de contraseña y botón azul. El mensaje de error ocupa espacio reservado para evitar saltos de composición.

El envío se hace como JSON a `/api/auth/session`; el token no está incorporado al JavaScript estático. Tras el éxito, el navegador vuelve a `/`. La página usa CSS propio y no depende de la configuración Tailwind de la pantalla principal.

### 2.5 Diagnóstico — `GET /diagnostico`

Pantalla utilitaria de lectura, con fondo amarillo, título Impact en mayúsculas, enlace para volver, explicación de seguridad y botón **Volver a comprobar**. La información se muestra en una tabla color papel con encabezado azul pálido y columnas de servicio, estado, latencia y mensaje.

El JavaScript consulta `/api/internal/status` al cargar y al volver a comprobar. Los estados se diferencian por color: verde para disponible, óxido para no disponible y dorado para no configurado. También se informa cuándo se generó la respuesta y el timeout aplicado. En pantallas estrechas la tabla permite desplazamiento horizontal; los mensajes dinámicos se insertan como texto, no como HTML.

### 2.6 Errores — plantilla `error.html`

Los errores HTML 404, 405, 413 y 500 comparten una página con título, descripción, código/subtítulo, icono de alerta y acciones para volver al inicio o recargar. Los errores de rutas `/api/` se responden como JSON, no con esta página.

**Diferencia de diseño:** esta plantilla todavía usa fondo casi negro (`#0f1117`), gradiente violeta, botón violeta, tarjeta oscura redondeada e Inter; también carga Tailwind, Google Fonts y Font Awesome. Esto contrasta con Cartelera viva y hace que el cambio de identidad no abarque la pantalla de error.

## 3. Sistema visual vigente

| Rol visual | Valor de referencia | Uso observado |
| --- | --- | --- |
| Amarillo marquesina | `#f4d94c` | Fondo principal de inicio, acceso y diagnóstico. |
| Papel crema | `#fff9db` | Formularios, tarjetas, modales y superficies de lectura. |
| Papel claro | `#fffdf2` | Campos y superficies más luminosas. |
| Azul tinta | `#142a56` | Texto primario y superficies técnicas oscuras. |
| Azul de acción | `#203dc7` | Botones principales, filtros activos y enlaces. |
| Coral | `#fa6f3b` | Acento y tratamiento de foco declarado por el sistema visual. |
| Regla dorada | `#b7a233` | Bordes, separadores y controles inactivos. |
| Verde señal | `#075e50` | Estados favorables y señales de disponibilidad. |
| Óxido | `#9c3d22` | Errores y advertencias. |

**Tipografía.** Impact (con Arial Narrow/sans-serif como fallback) se usa para titulares; Trebuchet MS (con Segoe UI/sans-serif) para cuerpo, controles y etiquetas. Material Symbols Outlined aporta iconografía en la pantalla principal. La tabla y las fichas de releases usan texto pequeño y chips para aumentar densidad sin mezclar valores técnicos con la sinopsis.

**Forma y profundidad.** Los controles y paneles usan esquinas pequeñas, normalmente entre 2 y 6 px. Los bordes dorados o azules separan superficies. Las sombras son oscuras y desplazadas, como un borde impreso, no un halo. El coral aparece como acento corto y foco; los datos técnicos usan superficies azul oscuro dentro del sistema amarillo/papel.

**Adaptación.** La pantalla principal usa utilidades responsive de Tailwind: filtros y acciones envuelven en varias líneas, las fichas guardadas pasan a dos columnas en escritorio, los diálogos limitan altura y sus contenidos se desplazan, y la tabla conserva scroll horizontal. La pantalla de diagnóstico define explícitamente un ajuste para anchos de 640 px o menos.

**Nombres de clases heredados.** En `index.html` sobreviven aliases como `deep-bordeaux`, `warm-white` y `font-serif`. En la configuración actual esos nombres resuelven a azul, papel crema e Impact, respectivamente; el nombre de la clase no describe necesariamente el color o la familia tipográfica renderizados.

## 4. Funciones, datos y estado

- **Búsqueda:** Prowlarr entrega releases; el backend filtra, deduplica y agrupa; TMDB aporta metadatos y duración cuando está configurado. La paginación de grupos es local al conjunto ya procesado: no afirma que sea paginación global de Prowlarr.
- **Evaluación técnica:** varios campos se infieren del nombre del release y se combinan con tamaño/duración. El resultado se comunica como estimación; no equivale a analizar el archivo descargado.
- **Descarga:** se puede copiar el magnet, enviar un release a Deluge o seleccionar varios. El flujo múltiple pide confirmación y presenta el estado por cada elemento; el backend vuelve a validar los datos.
- **Subtítulos:** OpenSubtitles proporciona resultados y enlaces de descarga; filtros de formato y atributos se aplican localmente.
- **Persistencia del navegador:** favoritos, historial de hasta ocho búsquedas y preferencia de vista se guardan en `localStorage`. Los filtros guardables quedan en la URL.
- **Caché y límites:** Flask-Caching y Flask-Limiter usan Redis si está disponible; sin `REDIS_URL`, el código configura almacenamiento en memoria, no compartido entre procesos.
- **Autenticación:** si se configura `API_SECRET_TOKEN`, se exige inicio de sesión en las vistas protegidas. La sesión usa cookie HttpOnly/SameSite y se entrega un token aleatorio de sesión al frontend; el secreto del servidor no se incluye en el HTML.

## 5. Rutas HTTP expuestas

| Método | Ruta | Función |
| --- | --- | --- |
| `GET` | `/` | Sirve la búsqueda o la pantalla de acceso, según la configuración y sesión. |
| `GET` | `/assets/<filename>` | Sirve recursos de `assets/`. |
| `GET` | `/api/search` | Búsqueda, filtros, agrupación, orden y página de resultados. |
| `GET` | `/api/subtitles/search` | Busca subtítulos. |
| `GET` | `/api/subtitles/download` | Obtiene el enlace de descarga de un subtítulo. |
| `POST` | `/api/deluge/add` | Envía un release a Deluge. |
| `POST` | `/api/deluge/add-batch` | Valida y envía una selección agrupada por obra/temporada. |
| `GET` | `/api/internal/status` | Devuelve el estado seguro de las integraciones. |
| `GET` | `/diagnostico` | Sirve la pantalla de diagnóstico o el acceso si la sesión falta. |
| `POST` | `/api/auth/session` | Valida credenciales e inicia la sesión. |
| `POST` | `/api/auth/logout` | Cierra la sesión. |

Las rutas de los blueprints se implementan en `routes/auth.py`, `routes/deluge.py`, `routes/diagnostics.py`, `routes/search.py` y `routes/subtitles.py`.

## 6. Ejecución y empaquetado

El modo documentado de ejecución es `python app.py`, que por defecto escucha en `127.0.0.1:5000`; `HOST` y `PORT` permiten ajustar dirección y puerto. En producción se usa Waitress si está instalado. Docker Compose ofrece otra ruta, con Redis.

Para Windows, `python -m PyInstaller app.spec --noconfirm` genera `dist/app.exe`. `iniciar-media-tracker.bat` espera los ejecutables `flaresolverr\flaresolverr.exe` y `dist\app.exe`, comprueba los puertos 8191 y 5000, espera respuestas HTTP y abre el navegador. Aunque FlareSolverr es opcional para la aplicación en general, este lanzador concreto exige el ejecutable de FlareSolverr.

La pantalla principal depende del CDN de Tailwind y de Google Fonts para Tailwind/Material Symbols; `error.html` además carga fuentes e iconos externos. Por eso la apariencia completa de esas vistas depende de que esos recursos externos se puedan cargar. Acceso y diagnóstico, en cambio, contienen CSS propio.

## 7. Observaciones sobre consistencia y mantenimiento

1. **La pantalla de error no está adaptada al sistema actual.** Es la divergencia visual más clara: colores, tipografía, radio, iconografía y tratamiento de superficies difieren de las otras vistas.
2. **El estilo se define en varios lugares.** La página principal concentra configuración Tailwind y reglas CSS en `index.html`; acceso y diagnóstico repiten parte de los mismos colores en CSS embebido. La coherencia actual depende de mantener sincronizados esos valores con `DESIGN.md`.
3. **La identidad del inicio mezcla lenguaje editorial y de cartelera.** La paleta ya es Cartelera viva, pero algunos textos de la interfaz aún hablan de «curaduría», «catálogo crítico» o «precisión editorial». Es una diferencia de tono/copy, no una diferencia funcional.
4. **La experiencia principal es de una sola página.** Los diálogos son estados de la pantalla `/`, no rutas independientes; el diagnóstico y los errores sí tienen sus propias vistas.
5. **No hay persistencia centralizada de colección.** Limpiar datos del navegador o cambiar de navegador/perfil elimina el estado local, salvo que se exporte una copia JSON.

## 8. Referencias de implementación

- Propósito y alcance: [PRODUCT.md](PRODUCT.md).
- Identidad, paleta y reglas visuales: [DESIGN.md](DESIGN.md) y [.impeccable/design.json](.impeccable/design.json).
- Comportamiento técnico detallado: [spec.md](spec.md).
- Instalación, integraciones y uso: [README.md](README.md).
- Entrada/configuración Flask: [app.py](app.py), [config.py](config.py), [extensions.py](extensions.py).
- Plantillas principales: [templates/index.html](templates/index.html), [templates/auth.html](templates/auth.html), [templates/diagnostico.html](templates/diagnostico.html), [templates/error.html](templates/error.html).
- Frontend: [static/js/app.js](static/js/app.js), [static/js/release_compare.js](static/js/release_compare.js), [static/js/subtitle_filters.js](static/js/subtitle_filters.js), [static/js/collection_backup.js](static/js/collection_backup.js).
