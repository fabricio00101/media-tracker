# Instrucciones para OpenCode: mejoras de Media Tracker

## Objetivo

Implementar las mejoras priorizadas de Media Tracker en entregas pequeñas y verificables. Trabajar solo sobre los archivos necesarios, preservar el comportamiento existente y actualizar la documentacion relacionada.

Antes de editar, lee:

- `AGENTS.md`
- `PROJECT_SETUP_TEMPLATE.md`
- `WORKFLOW.md`
- `spec.md`
- `plan.md`
- `README.md`

No asumas detalles no confirmados por el repositorio. Si una decision afecta una API, consulta primero su implementacion local y sus pruebas existentes.

## Modo de trabajo

- Usa el modo desarrollar con autonomia.
- No hagas cambios simultaneos sobre el mismo alcance desde otra herramienta.
- Primero revisa `git status` y conserva cambios ajenos.
- Presenta un plan breve con archivos, fases y verificacion antes de editar si la tarea tiene varias partes.
- Haz cambios acotados por fase y verifica cada fase antes de continuar.
- No ejecutes comandos destructivos ni hagas commits, push, merge, cambio de rama o eliminacion de archivos sin aprobacion expresa.
- No cambies dependencias salvo que una instalacion sea realmente necesaria y este justificada.

## Alcance prioritario

Implementar las siguientes mejoras, en este orden.

### Fase 1: diagnostico de integraciones

Crear una vista o panel que permita conocer el estado de Prowlarr, TMDB, OpenSubtitles, Deluge y Redis.

Requisitos:

- Agregar un endpoint seguro de estado interno.
- No exponer secretos, credenciales, URLs privadas sensibles, respuestas completas de APIs ni trazas.
- Mostrar como minimo:
  - Nombre del servicio.
  - Estado disponible, no disponible o no configurado.
  - Latencia de la comprobacion.
  - Mensaje seguro y accionable ante errores.
- Diferenciar Redis configurado pero no disponible de Redis no configurado.
- Mantener protegida la informacion operativa segun los patrones de seguridad existentes.
- Agregar una ruta de interfaz sencilla para diagnostico.
- No mostrar el valor de variables de entorno en la pagina.

Criterios de aceptacion:

- Prowlarr sin API key se identifica como no configurado.
- TMDB sin API key se identifica como no configurado.
- OpenSubtitles sin credenciales o API key se identifica segun su configuracion real.
- Deluge sin URL o credenciales se identifica como no configurado.
- Redis ausente se identifica como almacenamiento local.
- Los errores conservan la disponibilidad general de la aplicacion.
- Las comprobaciones tienen timeout y no bloquean la carga normal.

### Fase 2: mejora de comparacion y filtros

Mejorar los resultados existentes sin cambiar el modelo general de busqueda.

Requisitos:

- Mantener filtros, orden y paginacion locales existentes.
- Permitir comparar releases de forma clara dentro de cada grupo.
- Mostrar visualmente, cuando esten disponibles:
  - Fuente.
  - Video.
  - HDR.
  - Audio.
  - Tamaño.
  - Seeders.
  - Idioma.
  - BPP y evaluacion tecnica.
- Agregar una vista compacta y una vista detallada.
- Permitir marcar o guardar filtros actuales si se hace sin almacenamiento adicional en servidor.
- Mantener accesibilidad con teclado, etiquetas y eventos delegados.
- Seguir usando escapado seguro antes de insertar contenido dinamico.

Criterios de aceptacion:

- Los filtros existentes siguen funcionando.
- Las vistas no rompen el comportamiento responsive.
- Los resultados pueden volver a ordenarse sin perder los metadatos mostrados.
- No se introducen HTML dinmico sin escapado.
- Los tests frontend existentes siguen pasando.

### Fase 3: evaluar y aplicar paginacion real de Prowlarr

Primero investigar la implementacion real disponible en Prowlarr y en `services/prowlarr_service.py`.

Requisitos:

- Confirmar si Prowlarr admite paginacion upstream compatible.
- Si la admite:
  - Conservar consulta, categoria, filtros y orden entre paginas.
  - Implementar parametros de pagina de forma compatible.
  - No procesar ni resolver metadatos de paginas innecesarias.
  - Mantener conteos coherentes y evitar duplicados.
  - Definir el comportamiento de `total_groups`, `total_torrents` y `has_more`.
- Si no la admite:
  - Mantener la paginacion actual como paginacion local.
  - Documentar claramente que no reduce resultados solicitados a Prowlarr.
  - Conservar `PROWLARR_SEARCH_LIMIT`.
- Agregar mocks o fixtures simulando respuestas parciales y multiples paginas.

Criterios de aceptacion:

- El endpoint devuelve los parametros de paginacion con datos consistentes.
- No hay presentacion engañosa de paginacion upstream.
- Los filtros combinados siguen siendo iguales en todas las paginas.
- Los tests cubren primera pagina, pagina intermedia, ultima pagina y sin resultados.
- `README.md`, `spec.md` y `plan.md` quedan alineados con la implementacion real.

### Fase 4: seleccion y envio de multiples torrents

Permitir seleccionar varios releases y enviarlos a Deluge.

Requisitos:

- Seleccion limitada a torrents aceptables y accesibles.
- Confirmacion antes de enviar.
- Evitar duplicados por magnet o infohash.
- Mantener separacion de lotes por obra o temporada cuando corresponda.
- Reutilizar el endpoint existente de Deluge o crear uno solo si la API lo requiere.
- Mostrar resultado individual por cada torrent:
  - Enviado.
  - Ya existente o duplicado.
  - Rechazado por validacion.
  - Error del servicio.
- Mantener proteccion con `API_SECRET_TOKEN` y el token por sesion existente.
- Conservar las validaciones SSRF, de magnet y de archivos `.torrent`.

Criterios de aceptacion:

- No se envia un magnet fuera de las validaciones actuales.
- Un lote vacio devuelve un error seguro.
- Los duplicados no se cuentan ni se envian dos veces.
- Los fallos parciales no hacen parecer exitoso todo el lote.
- La interfaz conserva seleccion durante la confirmacion sin hacer cambios destructivos.

### Fase 5: mejoras de subtitulos

Ampliar la experiencia actual sin duplicar logica.

Requisitos:

- Mostrar filtros utiles por idioma, formato y traduccion.
- Reutilizar el servicio y caché existentes.
- Evitar registrar credenciales o respuestas privadas en logs.
- Si se implementa descarga multiple, reutilizar las validaciones actuales y confirmar antes de descargar.
- Mantener compatibilidad con peliculas, temporadas y episodios.

Criterios de aceptacion:

- Los resultados mantienen el flujo actual de busqueda y descarga.
- Los errores de OpenSubtitles no exponen claves ni detalles sensibles.
- Las descargas siguen funcionando con el token cacheado y el reintento actual.

### Fase 6: coleccion e historial ampliados

Mejorar las capacidades locales ya disponibles.

Requisitos:

- Exportar e importar favoritos e historial en formato JSON versionado.
- Validar el contenido importado antes de restaurarlo.
- Evitar sobrescribir datos sin confirmacion.
- Mantener compatibilidad con las claves actuales de `localStorage`.
- Mantener toda la informacion sensible localmente.
- Agregar listas de seguimiento solo si encajan con el modelo actual y no requieren una base de datos.

Criterios de aceptacion:

- Exportar no modifica los datos.
- Importar datos invalidos no rompe la interfaz.
- Importar datos validos conserva favoritos e historial anteriores segun la confirmacion.
- Las funciones siguen funcionando sin Redis ni servicios externos.

## Restricciones globales

- No agregar una base de datos relacional sin una aprobacion explicita.
- No mover toda la interfaz a un framework nuevo.
- Mantener JavaScript vanilla y Flask.
- Mantener compatibilidad con Python 3.10+.
- No exponer variables `.env`, secretos ni respuestas internas.
- No eliminar favoritos, historial, configuracion o contenido existente.
- No reestructurar carpetas fuera del alcance necesario.
- Actualizar `spec.md` y `README.md` para comportamiento nuevo o modificado.
- Actualizar `plan.md` con decisiones pendientes o mejoras incorporadas.
- No afirmar que Prowlarr tiene paginacion hasta verificar su implementacion o documentacion oficial.

## Implementacion esperada

1. Inspeccionar archivos y pruebas existentes.
2. Revisar el estado de Git sin modificar cambios ajenos.
3. Completar Fase 1 y ejecutar sus pruebas enfocadas.
4. Completar Fase 2 y verificar su comportamiento frontend.
5. Completar Fase 3 solo despues de confirmar el soporte real de Prowlarr.
6. Completar Fases 4 a 6 como entregas separadas.
7. Mostrar un diff acotado por fase.
8. Ejecutar la suite completa solo despues de las pruebas enfocadas.
9. Actualizar documentacion y finalizar con un resumen de cambios, limitaciones y verificaciones.

## Verificacion

Usar los comandos configurados por el proyecto:

```powershell
python -m pytest
python app.py
```

Para el ejecutable, solo verificar si el alcance lo requiere:

```powershell
python -m PyInstaller app.spec --noconfirm
```

No agregar linter o formatter sin configuracion previa.

## Entregables esperados

- Codigo backend y frontend de las fases aprobadas.
- Tests especificos que fallen si falta la funcionalidad.
- Sin cambios que no pertenezcan al alcance.
- `spec.md`, `README.md` y `plan.md` coherentes con la implementacion.
- Resumen final con archivos modificados y resultados reales de pruebas.
