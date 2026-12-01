---
name: Media Tracker
description: Cartelera local para descubrir obras y comparar sus releases.
colors:
  marquee-yellow: "#f4d94c"
  yellow-dim: "#dfc944"
  yellow-bright: "#fff4a8"
  paper-cream: "#fff9db"
  paper-white: "#fffdf2"
  paper-low: "#f9edaa"
  paper-high: "#f4e69e"
  paper-highest: "#eadb82"
  ink-blue: "#142a56"
  secondary-ink: "#3e5074"
  outline-ink: "#715d1e"
  rule-gold: "#b7a233"
  primary-blue: "#203dc7"
  primary-blue-deep: "#1d36bc"
  inverse-blue: "#9fb3ff"
  blue-paper: "#dce5ff"
  blue-paper-dim: "#bdccff"
  poster-coral: "#fa6f3b"
  success-green: "#075e50"
  success-deep: "#073c34"
  success-paper: "#d3f0e2"
  success-paper-dim: "#acdcca"
  warning-rust: "#9c3d22"
  warning-deep: "#7b2c19"
  warning-paper: "#ffe2cc"
  warning-paper-dim: "#ffd0ad"
  warning-ink: "#63240f"
  technical-blue: "#20315d"
  technical-border: "#49629d"
  technical-muted: "#d7d4be"
  white: "#ffffff"
typography:
  display:
    fontFamily: "Impact, Arial Narrow, sans-serif"
    fontSize: "48px"
    fontWeight: 900
    lineHeight: 1.05
    letterSpacing: "-0.04em"
  headline:
    fontFamily: "Impact, Arial Narrow, sans-serif"
    fontSize: "32px"
    fontWeight: 900
    lineHeight: 1.1
  headline-md:
    fontFamily: "Impact, Arial Narrow, sans-serif"
    fontSize: "24px"
    fontWeight: 900
    lineHeight: 1.2
  headline-sm:
    fontFamily: "Impact, Arial Narrow, sans-serif"
    fontSize: "20px"
    fontWeight: 900
    lineHeight: 1.3
  title:
    fontFamily: "Trebuchet MS, Segoe UI, sans-serif"
    fontSize: "22px"
    fontWeight: 700
    lineHeight: 1.3
  body-sm:
    fontFamily: "Trebuchet MS, Segoe UI, sans-serif"
    fontSize: "0.9rem"
    fontWeight: 400
    lineHeight: 1.5
  body:
    fontFamily: "Trebuchet MS, Segoe UI, sans-serif"
    fontSize: "16px"
    fontWeight: 400
    lineHeight: 1.5
  body-lg:
    fontFamily: "Trebuchet MS, Segoe UI, sans-serif"
    fontSize: "18px"
    fontWeight: 400
    lineHeight: 1.6
  label:
    fontFamily: "Trebuchet MS, Segoe UI, sans-serif"
    fontSize: "12px"
    fontWeight: 700
    lineHeight: 1.4
    letterSpacing: "0.08em"
  label-md:
    fontFamily: "Trebuchet MS, Segoe UI, sans-serif"
    fontSize: "14px"
    fontWeight: 700
    lineHeight: 1.4
    letterSpacing: "0.02em"
  icon:
    fontFamily: "Material Symbols Outlined"
    fontSize: "24px"
rounded:
  sm: "2px"
  md: "4px"
  lg: "5px"
  xl: "6px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "16px"
  lg: "24px"
  xl: "40px"
components:
  button-primary:
    backgroundColor: "{colors.primary-blue}"
    textColor: "{colors.paper-cream}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    padding: "10px 16px"
  field-search:
    backgroundColor: "{colors.paper-cream}"
    textColor: "{colors.ink-blue}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    padding: "12px 16px"
  chip-active:
    backgroundColor: "{colors.primary-blue}"
    textColor: "{colors.paper-cream}"
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    padding: "7px 11px"
  result-panel:
    backgroundColor: "{colors.paper-cream}"
    textColor: "{colors.ink-blue}"
    typography: "{typography.body}"
    rounded: "{rounded.lg}"
    padding: "16px"
  navigation-primary:
    backgroundColor: "{colors.paper-cream}"
    textColor: "{colors.ink-blue}"
    typography: "{typography.body}"
    padding: "12px 16px"
---

# Design System: Media Tracker

## Overview

**Creative North Star: "Cartelera viva"**

La interfaz toma la energía de una cartelera impresa: amarillo de gran superficie, titulares de impacto y azul tinta para leer y actuar. La ficha de una obra debe llevar la atención hacia sus resultados; la comparación técnica conserva precisión y jerarquía sin competir con el gesto cinematográfico.

El lenguaje anterior de marfil editorial y serif de alto contraste queda reemplazado en esta implementación. Los pósters provienen de los datos reales disponibles; el bloque geométrico del prototipo era ilustrativo y no debe convertirse en arte de catálogo.

**Key Characteristics:**
- Color de cartel a escala de página, equilibrado con paneles color papel.
- Titulares condensados, textos funcionales en una sans humanista y controles de bordes firmes.
- Los datos técnicos se presentan como hechos disponibles o estimaciones, nunca como mediciones inventadas.

## Colors

El amarillo identifica el campo visual principal; el azul tinta sostiene lectura y acción, mientras el coral marca énfasis puntual.

### Primary
- **Azul de marquesina**: color de acción para búsqueda, filtros activos y enlaces principales.
- **Amarillo cartel**: fondo protagonista que distingue el espacio de trabajo.
- **Coral de estreno**: acento breve para foco visible y énfasis, no para texto pequeño sobre amarillo.

### Secondary
- **Azul papel**: superficie de apoyo para encabezados de tabla y estados seleccionados.
- **Verde señal**: comunica disponibilidad o evaluación favorable.
- **Óxido de alerta**: identifica advertencias y evaluaciones desfavorables.

### Neutral
- **Papel crema**: campos, fichas y contenedores que descansan sobre el fondo amarillo.
- **Azul tinta**: texto primario y superficies técnicas oscuras.
- **Tinta secundaria**: descripciones y metadatos de segundo nivel.
- **Regla dorada**: bordes que separan paneles sin crear cajas visualmente pesadas.

**The Real-Artwork Rule.** Usar únicamente pósters reales proporcionados por las integraciones; no presentar placeholders o arte sintético como imagen de una obra.

## Typography

**Display Font:** Impact (with Arial Narrow, sans-serif fallback)<br>
**Body Font:** Trebuchet MS (with Segoe UI, sans-serif fallback)<br>
**Label/Mono Font:** No separate mono family.

**Character:** La display compacta evoca títulos de cartel; la tipografía de cuerpo mantiene los filtros y metadatos legibles en una interfaz operativa.

### Hierarchy
- **Display** (900, clamp de 2rem a 3rem, line-height 1.05): titular principal y encabezados de alto impacto.
- **Headline** (bold, hasta 3rem): nombre de la obra y secciones principales.
- **Title** (bold, escala compacta): controles agrupados y encabezados de comparación.
- **Body** (400, 1rem, line-height 1.5): descripción, instrucciones y datos.
- **Label** (700, 0.75rem, letter-spacing 0.08em): etiquetas cortas y estados de filtro.

## Layout

La búsqueda encabeza el flujo; los filtros quedan cerca de ella, y los resultados conducen a la comparación de releases. El espacio de trabajo aprovecha el ancho disponible y se adapta mediante las reglas responsive ya presentes en Tailwind. Las tablas de comparación mantienen su región desplazable en pantallas estrechas para no ocultar columnas técnicas.

## Elevation & Depth

La profundidad es principalmente tonal. Sombras pequeñas, desplazadas y azul tinta dan materialidad de impresión a controles, pósters y paneles destacados; no se usan halos luminosos.

### Shadow Vocabulary
- **Control elevado** (`3px 3px 0 rgba(20, 42, 86, 0.14)`): botones en reposo.
- **Póster** (`5px 5px 0 rgba(20, 42, 86, 0.14)`): arte real en los resultados.
- **Panel principal** (`7px 7px 0 rgba(20, 42, 86, 0.14)`): superficies aisladas como el acceso.

**The Printed-Edge Rule.** La sombra debe tener desplazamiento; evitar el resplandor sin desplazamiento.

## Shapes

Las formas son cuadradas y compactas: controles de 4px y superficies de hasta 5px de radio. Bordes dorados o azules definen el límite; los filtros no seleccionados no usan la silueta de píldora.

## Components

### Buttons
- **Shape:** esquinas firmes (4px).
- **Primary:** azul de marquesina con texto color papel; padding compacto y peso alto.
- **Hover / Focus:** leve elevación al pasar el puntero; anillo coral de 3px al navegar con teclado.
- **Secondary:** superficie papel con borde; reservar relleno azul para la acción principal o el estado activo.

### Chips
- **Style:** filtros sin seleccionar en papel, con borde dorado; texto azul tinta.
- **State:** el filtro activo usa azul de marquesina y texto color papel; mantener visible la diferencia de estado.

### Cards / Containers
- **Corner Style:** bordes casi rectos (4–5px).
- **Background:** panel color papel sobre el campo amarillo.
- **Shadow Strategy:** elevación desplazada, nunca un halo.
- **Border:** regla dorada de 1–2px según énfasis.
- **Internal Padding:** escala de 8–24px, según densidad y viewport.

### Inputs / Fields
- **Style:** papel crema, borde dorado firme (2px), esquinas de 4px.
- **Focus:** anillo coral visible y separado del borde.
- **Error / Disabled:** conservar el tratamiento semántico y no depender solo del color.

### Navigation
- **Style:** acciones en azul, navegación secundaria en azul tinta; foco visible y controles adaptados a los anchos estrechos.

### Release Comparison
La tabla mantiene contraste propio y scroll horizontal cuando la densidad de columnas lo requiere. No convertir valores técnicos faltantes en estimaciones ni quitar el contexto que distingue una estimación de una medición.

## Do's and Don'ts

### Do:
- **Do** usar amarillo como campo principal y paneles color papel para separar contenido operativo.
- **Do** reservar coral para acentos breves y estados de foco.
- **Do** mantener los datos técnicos legibles y conservar el texto que explica sus límites.
- **Do** respetar el comportamiento responsive y los estados de foco, carga, error y desactivación.

### Don't:
- **Don't** volver al sistema marfil/bordó/serif en pantallas de la app cubiertas por esta dirección.
- **Don't** usar imágenes geométricas de muestra como pósters reales.
- **Don't** extender el amarillo a superficies de texto pequeñas si reduce el contraste.
- **Don't** presentar una evaluación técnica estimada como medición del archivo.
