---
name: Media Tracker — Sala de Control (experimento)
description: Consola local para buscar obras, comparar releases y gestionar acciones.
colors:
  obsidian: "#10131a"
  obsidian-deep: "#0b0e15"
  panel: "#141923"
  panel-elevated: "#1b2230"
  panel-hover: "#222b3c"
  panel-highest: "#2d3545"
  amber: "#ffc174"
  amber-strong: "#f59e0b"
  amber-soft: "#fde68a"
  amber-ink: "#472a00"
  emerald: "#4edea3"
  emerald-strong: "#00a572"
  emerald-ink: "#003824"
  sky: "#8fd5ff"
  sky-ink: "#00344a"
  error: "#ffb4ab"
  error-container: "#93000a"
  error-ink: "#690005"
  snow: "#f1f5f9"
  slate: "#cbd5e1"
  slate-dim: "#94a3b8"
  outline: "#2a3244"
  scrim: "#03060c"
  coral: "#ef4444"
typography:
  display:
    fontFamily: "Space Grotesk, Segoe UI, sans-serif"
    fontSize: "40px"
    fontWeight: 700
    lineHeight: 1.1
    letterSpacing: "-0.025em"
  display-mobile:
    fontFamily: "Space Grotesk, Segoe UI, sans-serif"
    fontSize: "28px"
    fontWeight: 700
    lineHeight: 1.2
  view-title:
    fontFamily: "Space Grotesk, Segoe UI, sans-serif"
    fontSize: "32px"
    fontWeight: 700
    lineHeight: 1.2
  compact-title:
    fontFamily: "Space Grotesk, Segoe UI, sans-serif"
    fontSize: "20px"
    fontWeight: 700
    lineHeight: 1.25
  headline:
    fontFamily: "Space Grotesk, Segoe UI, sans-serif"
    fontSize: "24px"
    fontWeight: 700
    lineHeight: 1.25
  title:
    fontFamily: "Inter, Segoe UI, sans-serif"
    fontSize: "15px"
    fontWeight: 600
    lineHeight: 1.45
  body:
    fontFamily: "Inter, Segoe UI, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.5
  body-sm:
    fontFamily: "Inter, Segoe UI, sans-serif"
    fontSize: "12px"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "Inter, Segoe UI, sans-serif"
    fontSize: "13px"
    fontWeight: 600
    lineHeight: 1.4
  technical:
    fontFamily: "JetBrains Mono, Consolas, monospace"
    fontSize: "12px"
    fontWeight: 500
    lineHeight: 1.5
  icon-search:
    fontFamily: "Material Symbols Outlined, sans-serif"
    fontSize: "22px"
    fontWeight: 400
    lineHeight: 1
  icon-navigation:
    fontFamily: "Material Symbols Outlined, sans-serif"
    fontSize: "20px"
    fontWeight: 400
    lineHeight: 1
  icon-action:
    fontFamily: "Material Symbols Outlined, sans-serif"
    fontSize: "18px"
    fontWeight: 400
    lineHeight: 1
  icon-utility:
    fontFamily: "Material Symbols Outlined, sans-serif"
    fontSize: "16px"
    fontWeight: 400
    lineHeight: 1
rounded:
  sm: "6px"
  md: "8px"
  lg: "12px"
  xl: "16px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "16px"
  lg: "24px"
  xl: "32px"
  2xl: "48px"
components:
  button-primary:
    backgroundColor: "{colors.amber}"
    textColor: "{colors.amber-ink}"
    typography: "{typography.label}"
    rounded: "{rounded.sm}"
    padding: "10px 16px"
  button-success:
    backgroundColor: "{colors.emerald-strong}"
    textColor: "{colors.emerald-ink}"
    typography: "{typography.label}"
    rounded: "{rounded.sm}"
    padding: "10px 16px"
  field-search:
    backgroundColor: "{colors.panel-elevated}"
    textColor: "{colors.snow}"
    typography: "{typography.body}"
    rounded: "{rounded.sm}"
    padding: "12px 16px"
  chip-active:
    backgroundColor: "{colors.amber-strong}"
    textColor: "{colors.amber-ink}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.sm}"
    padding: "7px 11px"
  result-panel:
    backgroundColor: "{colors.panel}"
    textColor: "{colors.snow}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    padding: "16px"
  workspace-navigation:
    backgroundColor: "{colors.panel}"
    textColor: "{colors.slate}"
    typography: "{typography.label}"
    rounded: "{rounded.sm}"
    padding: "12px 16px"
---

# Design System: Media Tracker

## Overview

**Creative North Star: “Sala de Control”**

Esta rama explora una consola cinematográfica oscura para el uso local: navegación persistente, búsqueda directa y datos técnicos densos. El fondo obsidiana y las superficies escalonadas mantienen la lectura; el ámbar identifica acciones y selección, el verde disponibilidad favorable y el azul información secundaria.

Esta dirección es experimental y no reemplaza el compromiso visual de `PRODUCT.md` ni el diseño de `main`. Los mocks orientan la composición, no los datos ni las capacidades. Los pósters y metadatos visibles deben provenir de las integraciones reales; las puntuaciones conservan su carácter estimado.

**Key Characteristics:**
- Consola oscura con rail lateral persistente en escritorio y navegación inferior en pantallas estrechas.
- Ámbar para acción/selección, verde para disponibilidad y azul para información técnica secundaria.
- Space Grotesk en titulares, Inter para controles y lectura, JetBrains Mono solo para valores técnicos.
- Superficies definidas por tono, bordes discretos y elevación sobria.

## Colors

La escena de uso es una sesión local de búsqueda y comparación en escritorio, con muchas métricas que requieren jerarquía clara; el fondo oscuro reduce el brillo de superficie sin ocultar estados ni controles.

### Primary
- **Ámbar claro (`#FFC174`)**: acción primaria, enlaces y foco visible; el texto utiliza tinta oscura.
- **Ámbar intenso (`#F59E0B`)**: hover y contenedor de selección.
- **Verde esmeralda (`#4EDEA3`)**: disponibilidad real y evaluación favorable.
- **Azul cielo (`#8FD5FF`)**: metadatos técnicos secundarios.

### Neutral and status
- **Obsidiana (`#10131A`)**: fondo de trabajo.
- **Panel (`#141923`)**, **panel elevado (`#1B2230`)** y **panel alto (`#222B3C`)**: superficies con profundidad tonal.
- **Nieve (`#F1F5F9`)** y **pizarra (`#CBD5E1`)**: texto principal y secundario.
- **Error (`#FFB4AB`)**: fallo; no usar el color como único indicador de estado.

## Typography

**Display Font:** Space Grotesk (with Segoe UI, sans-serif fallback)<br>
**Body Font:** Inter (with Segoe UI, sans-serif fallback)<br>
**Technical Font:** JetBrains Mono (with Consolas, monospace fallback)

Space Grotesk aporta carácter a los encabezados; Inter mantiene la lectura de controles; JetBrains Mono se reserva para números y medidas técnicas tabulares.

### Hierarchy
- **Display** (40px, bold, line-height 1.1): encabezado de la vista.
- **View title** (32px, bold; clamp to 24px): título de Diagnóstico.
- **Compact title** (20px, bold): encabezado del espacio de trabajo en móvil.
- **Headline** (24px, bold): nombre de obra o sección.
- **Title** (15px, semibold): grupos y títulos de resultados.
- **Body** (14px, line-height 1.5): descripciones e instrucciones.
- **Label** (12–13px): controles, filtros y estados; evitar reducir el texto esencial.
- **Technical** (12px, tabular): medidas, latencias, tamaños y puntuaciones.
- **Iconografía** (Material Symbols Outlined, 16–22px): tamaños por función; no forman parte de la escala de texto.

## Layout

En escritorio, un rail sticky de 16rem reúne marca y destinos existentes. El área de trabajo mantiene título compacto, búsqueda, filtros y resultados en ese orden. En móvil, el rail se convierte en navegación inferior de tres accesos reales; el contenido deja espacio para ella. Colección y subtítulos continúan en sus diálogos actuales, mientras Diagnóstico conserva su ruta independiente.

Los grupos de obras aprovechan el póster real en una columna lateral cuando hay ancho suficiente. La comparación conserva campos, estados y desplazamiento necesarios para leer releases; no se ocultan filtros avanzados, selección múltiple, exportación ni paginación.

## Elevation & Depth

La jerarquía se construye principalmente con tres tonos de superficie y bordes de bajo contraste. Los controles pueden elevarse con una sombra corta y difusa; los paneles no deben convertirse en tarjetas anidadas ni usar halos.

### Shadow Vocabulary
- **Control** (`0 2px 7px rgba(0, 0, 0, 0.22)`): separación inmediata.
- **Póster** (`0 8px 18px rgba(0, 0, 0, 0.30)`): arte real en resultados.
- **Panel** (`0 12px 32px rgba(0, 0, 0, 0.28)`): diálogo o superficie elevada.
- **Scrim** (`#03060C` al 78%): diálogo modal sobre el espacio de trabajo.

## Shapes

Los controles usan radios de 6–8px; paneles y diálogos, 12–16px. El borde azul grisáceo define límites sin competir con la información. Los filtros activos tienen relleno ámbar y los inactivos permanecen como controles de superficie.

## Components

### Buttons and filters
- **Primary:** ámbar con texto oscuro; hover en ámbar intenso.
- **Action success:** verde esmeralda para disponibilidad/resultado, sin asignarle semántica que el backend no confirme.
- **Secondary:** superficie elevada y borde discreto.
- **Filter:** estados activos e inactivos diferenciados por relleno, borde y `aria-pressed`.
- **Focus:** anillo ámbar visible con separación suficiente; respetar teclado y `prefers-reduced-motion`.

### Cards and data
- **Result group:** superficie de panel, póster auténtico, resumen y área de releases expandible.
- **Technical values:** tipografía tabular/mono solo donde mejora la comparación; conservar campos ausentes y notas de estimación.
- **Diagnostics:** tabla legible con estados textuales y desplazamiento horizontal en móvil.

### Navigation
- **Desktop:** rail sticky al borde izquierdo con búsqueda, colección y diagnóstico.
- **Mobile:** rail convertido en barra inferior con los mismos destinos/acciones reales.
- Los subtítulos se abren desde una obra/release que aporta contexto; no se presenta una página ficticia de subtítulos.

## Do's and Don'ts

### Do:
- Mantener visible la búsqueda, los filtros y el control sobre cada envío a Deluge.
- Usar estados y datos reales, distinguiendo valores ausentes de estimaciones.
- Conservar rutas, formularios, diálogos, IDs y atributos que conectan el HTML con JavaScript.
- Verificar contraste, foco, carga, error, desactivación y composición responsive.

### Don't:
- Copiar conteos, integraciones disponibles, releases, pósters o acciones de demostración desde los HTML de Stitch.
- Reemplazar los flujos reales de colección o subtítulos por rutas inventadas.
- Cargar Tailwind CDN adicional o copiar los manejadores inline de las maquetas.
- Usar JetBrains Mono como decoración ni hacer del verde una señal de éxito sin respaldo del estado real.
