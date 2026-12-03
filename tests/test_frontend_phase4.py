"""Fase 4 (frontend): selección múltiple y envío a Deluge por lotes.

Verifica, sin añadir dependencias ni romper Fases 1-3:
- checkbox de selección solo para torrents aceptables y accesibles;
- accesibilidad (botón nativo, etiquetas, aria-live, sin handlers inline);
- escapado seguro (nada dinámico sin escapar; resultados por textContent);
- selección conservada durante re-render y confirmación (sin cambios destructivos);
- confirmación antes de enviar; lote vacío no envía; duplicados no se cuentan;
- fallos parciales no se presentan como éxito total; `X-Api-Token` reutilizado;
- protección contra destructividad: nada se limpia antes de confirmar;
- separación de lotes por obra/temporada en la interfaz;
- `node --check` de app.js + release_compare.js; renderizado real con Node.
"""

import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP_JS = ROOT / "static" / "js" / "app.js"
RC_JS = ROOT / "static" / "js" / "release_compare.js"
INDEX_HTML = ROOT / "templates" / "index.html"
DELUGE_PY = ROOT / "routes" / "deluge.py"
NODE = shutil.which("node")


@pytest.fixture(scope="module")
def app_js():
    return APP_JS.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def rc_js():
    return RC_JS.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def index_html():
    return INDEX_HTML.read_text(encoding="utf-8")


# --- Selección limitada a torrents aceptables y accesibles -----------------

def test_checkbox_solo_para_torrents_aceptables(rc_js):
    assert "data-torrent-select" in rc_js
    assert "esSeleccionable" in rc_js
    # solo magnet/URL válida y no vacío; no se renderiza para "Sin link"
    assert "magnet:" in rc_js and "http://" in rc_js and "https://" in rc_js
    # accesible por teclado: checkbox nativo + etiqueta
    assert 'type="checkbox"' in rc_js
    assert "aria-label" in rc_js


def test_seleccion_escapada_sin_handlers_inline(rc_js, app_js):
    for prohibido in ("onclick=", "onerror=", "onload=", "onmouseover="):
        assert prohibido not in rc_js
        assert prohibido not in app_js
    # atributos data-* escapados (escapeAttr ≡ escapeHtml; neutraliza & < > " ')
    assert "escapeAttr(d.magnet" in rc_js or "escapeAttr(d.magnet)" in rc_js
    # resultados dinámicos por textContent, no innerHTML sin escapar
    assert "textContent" in app_js


# --- Deduplicación por magnet o infohash -----------------------------------

def test_dedupe_key_magnet_infohash(rc_js):
    assert "function dedupeKey" in rc_js
    assert "infohash" in rc_js
    # base32 <-> hex
    assert "base32" in rc_js.lower() or "BASE32" in rc_js
    # backend expone `_clave_dedupe`; conserva `extract_infohash` de utils
    assert "extract_infohash" in DELUGE_PY.read_text(encoding="utf-8")


# --- Selección conservada, sin cambios destructivos ------------------------

def test_seleccion_persiste_estado(app_js, rc_js):
    assert "seleccionados" in app_js
    # renderizado restaura `checked` desde la selección
    assert "seleccionadas" in rc_js
    # pasar selección al renderizado por grupo
    assert "renderTorrentsForGroup(torrents" in app_js
    assert "seleccionadas: seleccionados" in app_js


def test_seleccion_se_poda_sin_limpiar_en_render(app_js, rc_js):
    assert "function pruneSelection" in rc_js
    assert "rc.pruneSelection(seleccionados, torrents)" in app_js
    render = app_js[
        app_js.index("function renderResults()"):
        app_js.index("function renderNextBatch()")
    ]
    assert "podarSeleccionActual()" in render
    assert "seleccionados.clear()" not in render
    assert "podarSeleccionActual()" in app_js[
        app_js.index("globalCurrentResults = validGroups"):
        app_js.index("globalRenderedCount = 0", app_js.index("globalCurrentResults = validGroups"))
    ]
    assert "selectionSearchPending" in app_js


def test_render_next_batch_poda_y_actualiza_barra(app_js):
    """Tras anexar un lote en renderNextBatch, se poda y se refresca la barra."""
    bloque = app_js[
        app_js.index("function renderNextBatch()"):
        app_js.index("function sendToDeluge")
    ]
    assert "podarSeleccionActual()" in bloque
    assert "actualizarBarraSeleccion()" in bloque
    # La poda no debe limpiar la selección de forma destructiva.
    assert "seleccionados.clear()" not in bloque


def test_confirmacion_antes_de_enviar(app_js, index_html):
    # paso 1 confirmación; paso 2 envío; cancelar no toca selección
    assert "mostrarConfirmacionMulti" in app_js
    assert "data-multi-send" in app_js and "data-multi-send" in index_html
    assert "data-multi-confirm" in app_js and "data-multi-confirm" in index_html
    assert "data-multi-cancel" in app_js and "data-multi-cancel" in index_html
    # confirmar NO limpia; cancelar NO limpia
    bloque = app_js[app_js.index("function mostrarConfirmacionMulti"):app_js.index("function limpiarSeleccionMulti")]
    assert "seleccionados.clear" not in bloque
    assert "seleccionados.delete" not in bloque
    # solo "Limpiar selección" limpia, y es una acción explícita separada
    assert "function limpiarSeleccionMulti" in app_js
    assert "data-multi-clear" in app_js and "data-multi-clear" in index_html
    # lote vacío no envía nada
    assert "seleccionados.size === 0" in bloque or "size === 0" in app_js[app_js.index("async function enviarSeleccionados"):app_js.index("function setMultiStatus")]


def test_seleccion_durante_confirmacion_sin_cambios_destructivos(app_js, index_html):
    panel = index_html[index_html.index('id="multiConfirmPanel"'):index_html.index('id="multiStatus"')]
    assert "Cancelar" in panel
    assert "Confirmar envío" in panel
    # accesible
    assert 'role="group"' in panel
    # estado anunciado
    assert 'aria-live="polite"' in index_html


def test_envio_usa_endpoint_lote_y_token(app_js):
    bloque = app_js[app_js.index("async function enviarSeleccionados"):app_js.index("function setMultiStatus")]
    assert "/api/deluge/add-batch" in bloque
    assert "X-Api-Token" in bloque
    assert "apiToken" in bloque
    # JSON; no HTML sin escapar
    assert "JSON.stringify" in bloque


def test_resultados_individuales_y_fallos_parciales(app_js):
    bloque = app_js[app_js.index("function renderResultadosMulti"):app_js.index("function limpiarSeleccionMulti")]
    for estado in ("enviado", "duplicado", "rechazado", "error"):
        assert estado in app_js
    # no se afirma éxito total en fallo parcial
    assert 'data.ok === true' in app_js
    assert "No se reporta éxito total" in app_js or "fallos parciales" in app_js.lower()
    # seguro: textContent
    assert "textContent" in bloque
    # Los resultados se muestran sobre el panel claro de selección múltiple.
    assert 'titulo.className = "text-on-surface-variant break-words"' in bloque
    assert 'detalle.className = "text-on-surface-variant"' in bloque


def test_separacion_lotes_por_obra_temporada(app_js, rc_js):
    # cada item lleva grupo/temporada; no se mezclan
    assert "grupo_key" in app_js and "data-grupo-key" in rc_js
    assert "temporada" in app_js and "data-temporada" in rc_js
    assert "es_temporada_completa" in app_js and "data-es-temporada-completa" in rc_js
    # la interfaz muestra la separación al confirmar
    assert "temporada" in app_js[app_js.index("function resumenSeleccion"):app_js.index("function actualizarBarraSeleccion")]


# --- Reutiliza el endpoint existente / uno solo si la API lo requiere -------

def test_backend_reutiliza_validaciones_existentes():
    src = DELUGE_PY.read_text(encoding="utf-8")
    # NO se modifica /api/deluge/add; se añade UN endpoint
    assert '"/api/deluge/add"' in src
    assert '"/api/deluge/add-batch"' in src
    # reutiliza `_is_authorized`, `_download_torrent`, `_json_error`, `redact_secrets`
    bloque = src[src.index("def add_batch_to_deluge"):]
    assert "_is_authorized()" in bloque
    assert "_download_torrent" in bloque
    assert "redact_secrets" in bloque
    # no se reimplementa SSRF
    assert "_is_safe_remote_url" in src
    # lote vacío seguro
    assert "MSG_LOTE_VACIO" in src
    # resultados individuales estables
    for estado in ("BATCH_ENVIADO", "BATCH_DUPLICADO", "BATCH_RECHAZADO", "BATCH_ERROR"):
        assert estado in src


# --- Sintaxis + comportamiento real con Node --------------------------------

@pytest.mark.skipif(NODE is None, reason="node no está instalado")
def test_sintaxis_javascript():
    for js in (APP_JS, RC_JS, ROOT / "tests" / "frontend_phase4_check.js"):
        res = subprocess.run([NODE, "--check", str(js)], capture_output=True, text=True, timeout=60)
        assert res.returncode == 0, res.stderr


@pytest.mark.skipif(NODE is None, reason="node no está instalado")
def test_seleccion_node():
    res = subprocess.run(
        [NODE, str(ROOT / "tests" / "frontend_phase4_check.js")],
        capture_output=True, text=True, timeout=60,
    )
    assert res.returncode == 0, res.stdout + res.stderr
