# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Uso personal y local del propietario del repositorio. No hay un modelo de usuarios finales multiusuario definido.

## Product Purpose

Ayudar a buscar películas, series y documentales, revisar sus metadatos y comparar releases para elegir y enviar una descarga a Deluge.

## Positioning

Media Tracker reúne en una interfaz local la búsqueda con Prowlarr, los metadatos de TMDB, la revisión técnica de releases, la búsqueda de subtítulos y la transferencia a Deluge. Esto describe sus integraciones actuales, no una afirmación de exclusividad frente a otros productos.

## Operating Context

La app se ejecuta localmente como aplicación Flask o mediante el ejecutable Windows distribuido. Prowlarr es necesario para buscar; TMDB, OpenSubtitles, Deluge y Redis dependen de su configuración.

## Capabilities and Constraints

- Permite filtrar resultados y comparar versiones de una obra antes de enviarlas a Deluge.
- La evaluación técnica es una estimación; no debe presentarse como medición del archivo.
- Los datos y pósters deben provenir de las integraciones reales. La ilustración geométrica del mockup es solo un placeholder y no es material del producto.
- La búsqueda requiere una instancia de Prowlarr disponible; otras integraciones pueden no estar configuradas.

## Brand Commitments

El usuario eligió “Cartelera viva” como dirección visual para esta implementación: una identidad cinematográfica de alto contraste, con amarillo cálido, azul intenso, coral y tipografía de cartel. Esta decisión reemplaza el lenguaje visual editorial anterior en toda la app local sin cambiar su contenido ni sus funciones.

## Evidence on Hand

El proyecto documenta sus integraciones y alcance en `PROJECT_SETUP_TEMPLATE.md`, y su comportamiento técnico en `spec.md`. Los ejemplos del mockup de estilos son ilustrativos; no acreditan resultados reales ni deben incorporarse como datos.

## Product Principles

- Mantener visibles las diferencias entre datos disponibles, datos faltantes y estimaciones.
- Hacer que la comparación de releases y la elección de una acción de descarga sigan siendo el centro del flujo.
- Preservar el control del usuario sobre los resultados y su envío al gestor.
