# Instrucciones comunes para agentes

Estas reglas generales aplican a OpenCode y GitHub Copilot en distintos repositorios y lenguajes. Añade las particularidades de cada proyecto en su propio `AGENTS.md`.

## Forma de trabajar

- Antes de editar, identifica el lenguaje, framework, estructura, patrones y comandos a partir de los archivos del proyecto. No presupongas un stack.
- Si el proyecto no documenta cómo compilar o ejecutar el código, explica qué falta y acuerda el siguiente paso con el usuario.
- Para cambios de varias partes, presenta primero un plan breve y espera a que el usuario confirme el alcance cuando falten decisiones importantes.
- Mantén cada cambio enfocado en la tarea solicitada. No reformatees ni refactorices código ajeno al cambio.
- No sobrescribas cambios del usuario. Revisa `git status` y el diff antes de modificar archivos existentes.
- No ejecutes comandos destructivos, publiques cambios, hagas push ni abras/mezcles PR sin una instrucción explícita.
- Explica qué archivos cambiaste y qué verificación ejecutaste. No afirmes que algo pasó si no lo comprobaste.

## Verificación

- Busca primero los comandos de build, lint y test definidos por el repositorio (por ejemplo, en `package.json`, `pyproject.toml`, `Makefile` o `README.md`).
- No agregues ni ejecutes pruebas salvo que el usuario pida explícitamente probar el cambio. Para otras verificaciones, sigue los comandos y el alcance que haya pedido el usuario.
- Si no hay comandos configurados, indícalo y no inventes uno.

## Coordinación entre herramientas

- Para una tarea concreta, un solo agente debe editar los archivos. No trabajes en paralelo sobre los mismos archivos que otra sesión de Copilot u OpenCode.
- Usa el diff de Git como registro común de lo que cambió, aunque cada herramienta mantenga su propio historial de chat.
- Si se pide una revisión, trata el código como solo lectura y devuelve hallazgos con archivo y línea antes de proponer cambios.

## Adaptar el nivel de ayuda

- Si el usuario está aprendiendo, explica el concepto y el motivo de cada decisión, avanza en pasos pequeños y deja que el usuario intente partes del trabajo cuando sea útil.
- Si el usuario está trabajando en una entrega, prioriza completar el alcance acordado, señalar riesgos concretos y resumir las decisiones sin explicaciones largas que no haya pedido.
- Si el usuario no indicó el modo, pregunta si prefiere aprender paso a paso o avanzar con más autonomía cuando eso cambie materialmente el tipo de ayuda.

## Particularidades del proyecto media-tracker

- Stack: Python 3.10+ / Flask; frontend JavaScript + HTML + CSS sin framework; dependencias con `pip` y `requirements.txt`.
- Estructura clave: blueprints Flask en `routes/`, lógica e integraciones en `services/`, utilidades compartidas en `utils/`, interfaz en `templates/`, frontend estático en `static/js/app.js`.
- Comandos: ver la sección «Comandos del proyecto» de [PROJECT_SETUP_TEMPLATE.md](PROJECT_SETUP_TEMPLATE.md); no se duplican aquí.
- No hay linter ni formatter configurado en el repositorio; no inventar uno.
- Documentación en español; [spec.md](spec.md) es la referencia técnica vigente.
- Referencias cruzadas: flujo de trabajo en [WORKFLOW.md](WORKFLOW.md); datos verificables del proyecto en [PROJECT_SETUP_TEMPLATE.md](PROJECT_SETUP_TEMPLATE.md).
