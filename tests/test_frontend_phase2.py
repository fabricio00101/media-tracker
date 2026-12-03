"""Tests de Fase 2: vista compacta/detallada, comparación por grupo y filtros guardados.

Verifica que el renderizado mantenga filtros/orden/paginación intactos, use
escapado seguro, accesibilidad y no invente datos, y que "guardar filtros
actuales" no requiera almacenamiento en servidor (solo URL + restauración).
No añade dependencias ni toca el backend.
"""

import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP_JS = ROOT / "static" / "js" / "app.js"
RC_JS = ROOT / "static" / "js" / "release_compare.js"
INDEX_HTML = ROOT / "templates" / "index.html"
SEARCH_PY = ROOT / "routes" / "search.py"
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


# --- Vista compacta / detallada --------------------------------------------

def test_vista_compacta_y_detallada_en_plantilla(index_html):
    assert 'data-view-mode="compacta"' in index_html
    assert 'data-view-mode="detallada"' in index_html
    assert 'role="group"' in index_html
    assert 'aria-pressed="true"' in index_html and 'aria-pressed="false"' in index_html
    # accesible por teclado: son <button type="button">, no <div onclick>
    assert "onclick=" not in index_html


def test_modulo_renderizado_cargado_antes_de_app(index_html):
    rc = index_html.index("/static/js/release_compare.js")
    app = index_html.index("/static/js/app.js")
    assert rc < app


def test_view_mode_no_cambia_filtros_orden_paginacion(app_js):
    # setViewMode solo re-renderiza; no toca params de búsqueda ni page
    bloque = app_js[app_js.index("function setViewMode"):app_js.index("function renderResults")]
    assert "globalSearchParams" not in bloque
    assert "page" not in bloque.lower()
    assert "requestSubmit" not in bloque
    # renderResults reconstruye desde datos crudos sin perder metadatos
    assert "renderNextBatch" in app_js[app_js.index("function renderResults"):app_js.index("function renderNextBatch")]


def test_render_usa_datos_crudos_no_se_prerenderiza(app_js):
    # Fase 2: no se pre-renderiza HTML en buildValidGroups; se conserva el torrent crudo
    assert "visibleTorrentsHTML: torrentsHTML" not in app_js
    assert "torrents: visibleTorrents" in app_js
    assert "MTReleaseCompare.renderTorrentsForGroup" in app_js or "rc.renderTorrentsForGroup" in app_js


# --- Comparación por grupo --------------------------------------------------

def test_comparacion_por_grupo_tabla_accesible(rc_js):
    # Modo detallado rediseñado: composición adaptable por release, sin tabla
    # de doce columnas ni scroll horizontal; no se pierde accesibilidad.
    assert "release-compare-wrap" in rc_js
    assert 'role="region"' in rc_js and 'tabindex="0"' in rc_js
    assert "aria-label=" in rc_js  # región etiquetada
    # <caption> -> p.release-compare-caption
    assert "release-compare-caption" in rc_js
    assert "<caption" not in rc_js
    # lista real <ul role="list"> + <li>, no <table>
    assert "<ul" in rc_js and "<li" in rc_js
    assert 'role="list"' in rc_js
    assert "<table" not in rc_js
    assert "release-card-detailed" in rc_js
    # encabezados de campo <dt>/<dd> + release-field-label; scope=col/row -> estructura nueva
    assert "<dt" in rc_js and "<dd" in rc_js
    assert "release-field-label" in rc_js
    assert "release-title" in rc_js  # scope="row" -> título <h4 class="release-title">
    assert 'scope="col"' not in rc_js
    assert 'scope="row"' not in rc_js
    assert "<th" not in rc_js
    # sin scroll horizontal
    assert "overflow-x-auto" not in rc_js
    # detalles secundarios en <details> accesible
    assert "<details" in rc_js
    assert "release-details" in rc_js
    # vista compacta preservada
    assert "release-list-compact" in rc_js  # vista compacta


def test_campos_requeridos_visualmente(rc_js):
    for etiqueta in ("Fuente", "Video", "HDR", "Audio", "Tamaño", "Seeders", "Idioma", "BPP", "Evaluación técnica"):
        assert etiqueta in rc_js, f"falta etiqueta {etiqueta}"
    # mapeo a campos REALES del backend
    for campo in ("tech.source", "tech.hdr", "tech.bpp", "tech.tier_label", "tech.score",
                  "spanish_support", "audio_support", "size_gb", "seeders", "tracker"):
        assert campo in rc_js, f"no mapea campo real {campo}"


def test_bpp_y_evaluacion_tecnica(rc_js):
    assert "bpp" in rc_js and "toFixed(3)" in rc_js
    assert "tier_label" in rc_js and "score" in rc_js
    assert "Estimación" in rc_js or "estimación" in rc_js.lower()
    assert "sin_datos" in rc_js  # no se inventa dato


def test_no_inventa_datos(rc_js):
    assert "NOT_AVAILABLE" in rc_js
    # campos ausentes => null
    assert "return null" in rc_js
    # no hay valores por defecto inventados para fuente/video/hdr/audio/idioma
    assert 'tech.source ||' in rc_js or 'tech.source ?' in rc_js or "tech.source || null" in rc_js


def test_no_se_pierde_metadatos_al_reordenar(app_js, rc_js):
    # rendering reconstruye desde `torrents` crudos en cada render
    assert "renderTorrentsForGroup(torrents" in app_js
    assert "no muta" in rc_js.lower() or "NO se muta" in rc_js or "no se muta" in rc_js.lower()


# --- Seguridad / accesibilidad ---------------------------------------------

def test_escapado_seguro_sin_html_sin_escapar(rc_js, app_js):
    assert "function escapeHtml" in rc_js
    for entidad in ("&amp;", "&lt;", "&gt;", "&quot;", "&#39;"):
        assert entidad in rc_js, f"falta escape {entidad}"
    # sin handlers inline ni HTML sin escapar en el nuevo renderizado
    for prohibido in ("onclick=", "onerror=", "onload=", "onmouseover="):
        assert prohibido not in rc_js
        assert prohibido not in app_js
    # atributos data-* escapados (escapeAttr ≡ escapeHtml; neutraliza & < > " ')
    assert 'data-magnet-copy="' in rc_js
    assert 'data-magnet-deluge="' in rc_js
    assert "escapeAttr(d.magnet" in rc_js
    assert "function escapeAttr" in rc_js


def test_eventos_delegados_y_etiquetas(app_js, index_html):
    assert ".closest('button[data-view-mode]')" in app_js
    assert ".closest('[data-save-filters]')" in app_js
    # botón accesible + anuncio de estado
    assert 'data-save-filters' in index_html
    assert 'aria-live="polite"' in index_html
    assert 'role="status"' in index_html
    assert "Guardar filtros actuales" in index_html


def test_keyboard_view_toggle(index_html):
    # <button> nativos = operables con teclado; aria-pressed refleja estado
    assert 'type="button"' in index_html
    assert "setViewMode" in APP_JS.read_text(encoding="utf-8")


# --- Filtros guardados: solo URL, sin almacenamiento en servidor -----------

def test_guardar_filtros_solo_url_sin_servidor(app_js):
    assert "history.replaceState" in app_js
    assert "URLSearchParams" in app_js
    assert "guardarFiltrosActuales" in app_js
    assert "restaurarFiltrosDesdeUrl" in app_js
    # mismos parámetros que /api/search; no se añade nada sensible
    for param in ("query", "min_size_gb", "quality_tag", "category", "hdr", "hevc",
                  "sdr_only", "min_bpp", "sort", "lang_filter"):
        assert param in app_js
    # no se hace fetch para guardar filtros
    guardar = app_js[app_js.index("function guardarFiltrosActuales"):app_js.index("// Al cargar: restaura")]
    assert "fetch(" not in guardar


def test_no_se_toca_backend_busqueda():
    """Fase 2 no modifica el modelo de búsqueda: routes/search.py intacto respecto a Fase 1."""
    src = SEARCH_PY.read_text(encoding="utf-8")
    # contrato actual preservado
    for clave in ("results", "page", "per_page", "total_groups", "total_torrents", "has_more"):
        assert clave in src
    assert "sort_results(final_results, sort)" in src
    assert "page_results = final_results[start:end]" in src


# --- Sintaxis + comportamiento real con Node -------------------------------

@pytest.mark.skipif(NODE is None, reason="node no está instalado")
def test_sintaxis_javascript_modulo():
    for js in (APP_JS, RC_JS):
        res = subprocess.run([NODE, "--check", str(js)], capture_output=True, text=True, timeout=60)
        assert res.returncode == 0, res.stderr


@pytest.mark.skipif(NODE is None, reason="node no está instalado")
def test_renderizado_seguro_node():
    """Ejecuta el renderizado real contra payloads XSS y datos ausentes."""
    res = subprocess.run(
        [NODE, str(ROOT / "tests" / "frontend_phase2_check.js")],
        capture_output=True, text=True, timeout=60,
    )
    assert res.returncode == 0, res.stdout + res.stderr
