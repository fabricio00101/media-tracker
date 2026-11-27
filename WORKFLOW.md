# Flujo de trabajo reutilizable: VS Code, GitHub Copilot y OpenCode

Este flujo sirve para varios repositorios y lenguajes. Es el procedimiento que aplica las reglas comunes de [AGENTS.md](AGENTS.md); no es otra fuente de reglas comunes. El stack, los comandos y las convenciones de cada repositorio se definen en su propio `AGENTS.md`.

## Para qué sirve cada herramienta

- **VS Code**: espacio principal para navegar, editar, usar terminal, ver el diff y depurar.
- **GitHub Copilot**: autocompletado mientras escribes; preguntas sobre el código abierto; cambios pequeños y acotados; revisión de un diff.
- **OpenCode**: tareas de varios pasos que requieren explorar el repositorio, tocar varios archivos o iterar con comandos desde la terminal integrada.
- **Git**: punto común para revisar, guardar y compartir los cambios de ambas herramientas.

## Elige el modo para la tarea

- **Aprender**: pide que primero explique la idea, proponga un paso pequeño y espere tu intento o confirmación. Después de cada paso, revisa el diff y pide una explicación de las decisiones y alternativas.
- **Desarrollar/trabajar**: define resultado y límites, pide un plan breve si la tarea tiene varias partes y deja que un solo agente implemente el alcance acordado. Revisa el diff y las verificaciones antes de integrar.
- Puedes mezclar los modos: por ejemplo, pedir implementación y luego una explicación guiada de los archivos modificados.

## Preparación inicial

1. Abre la raíz del repositorio en VS Code.
2. Instala GitHub Copilot y GitHub Copilot Chat, inicia sesión y comprueba que puedes abrir el chat.
3. Instala OpenCode siguiendo la [guía oficial](https://opencode.ai/docs/). Instala también la extensión de OpenCode desde el Marketplace de VS Code si quieres abrirlo desde el editor.
4. Abre la terminal integrada en la raíz del repositorio y ejecuta `opencode` para iniciar una sesión.
5. Conecta un proveedor en OpenCode con `/connect` y selecciona el modelo con `/models`. OpenCode documenta conexión con GitHub Copilot; úsala si tu cuenta y las políticas de tu organización lo permiten.
6. En cada repositorio, añade las instrucciones comunes de `AGENTS.md` y completa la plantilla `PROJECT_SETUP_TEMPLATE.md` con el lenguaje, framework y comandos reales del proyecto. VS Code y OpenCode pueden leer instrucciones `AGENTS.md` compartidas.

## Ciclo recomendado para cada tarea

1. **Define el resultado y el modo**: describe el comportamiento esperado y cómo sabrás que quedó terminado. Indica si quieres aprender paso a paso, delegar el desarrollo o combinar ambos. Si es una tarea amplia, pide un plan antes de editar.
2. **Prepara Git**: revisa `git status`, conserva el trabajo pendiente y crea una rama para el cambio si corresponde al flujo del repositorio. Nota: revisa `git status` y el diff también antes de cada edición, no solo al empezar (ver [AGENTS.md](AGENTS.md), «Forma de trabajar»).
3. **Elige un único editor de cambios para la tarea**:
   - Usa Copilot para sugerencias de una función, dudas sobre código, cambios localizados y ayuda mientras editas.
   - Usa OpenCode para explorar y ejecutar una tarea de varios pasos. Pídele primero que lea el contexto y proponga los archivos y pasos; luego autoriza el cambio.
4. **Revisa en VS Code**: inspecciona cada archivo modificado y el panel Source Control. Comprueba que el diff se limita a lo solicitado.
5. **Verifica**: ejecuta los comandos que el usuario pida y que el repositorio documenta para build o lint (ver «Comandos del proyecto» en [PROJECT_SETUP_TEMPLATE.md](PROJECT_SETUP_TEMPLATE.md)). Si no hay comandos configurados, sigue la regla de [AGENTS.md](AGENTS.md) («Verificación»). Ejecuta pruebas solo cuando el usuario solicite probar el cambio. Mira la salida completa y corrige los fallos relacionados con el cambio.
6. **Revisión independiente**: cuando el cambio sea importante, pide a la otra herramienta que revise el diff en modo de solo lectura. Resuelve los hallazgos útiles y vuelve a inspeccionar el diff.
7. **Cierra el cambio**: escribe un resumen breve, registra cualquier limitación y crea el commit manualmente cuando estés conforme.

## Reglas para evitar conflictos

- No pidas a Copilot y OpenCode que editen simultáneamente la misma tarea.
- Antes de cambiar de herramienta, espera a que termine la sesión activa y revisa `git diff`.
- Si la revisión encuentra un problema, devuelve la edición al agente que lleva la tarea; después vuelve a revisar el diff.
- Mantén los prompts acotados: objetivo, contexto, límites, archivos relevantes y verificación esperada.
- No pegues secretos, tokens ni credenciales en prompts. Usa variables de entorno o el gestor de credenciales correspondiente.

## Plantilla de tarea

```text
Objetivo:
Contexto relevante:
Resultado esperado:
Límites (archivos o comportamiento que no deben cambiar):
Verificación esperada:

Primero inspecciona el repositorio y presenta un plan breve. No edites hasta que confirme el plan.
```

## Plantilla de revisión de diff

```text
Revisa únicamente los cambios actuales de Git como revisor de solo lectura.
Busca errores funcionales, regresiones, problemas de seguridad y verificaciones faltantes.
Devuelve solo hallazgos accionables, ordenados por gravedad, con archivo y línea.
No edites archivos.
```

## Instrucción breve para iniciar una sesión

```text
Lee el AGENTS.md del proyecto y su documentación. Primero identifica el stack y los comandos disponibles, sin asumir lenguaje ni framework.
Para esta tarea quiero el modo: [aprender paso a paso / desarrollar con autonomía / combinar ambos].
Antes de cambiar archivos, resume el contexto relevante y confirma el alcance si hay decisiones pendientes.
```
