import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
INDEX_HTML = ROOT / "templates" / "index.html"
APP_JS = ROOT / "static" / "js" / "app.js"
FILTERS_JS = ROOT / "static" / "js" / "subtitle_filters.js"
NODE = shutil.which("node")


def test_filtros_de_subtitulos_estan_etiquetados_y_cargados():
    html = INDEX_HTML.read_text(encoding="utf-8")
    for element_id in (
        "subtitleLanguageFilter",
        "subtitleFormatFilter",
        "subtitleTranslationFilter",
        "subtitleResultsSummary",
    ):
        assert f'id="{element_id}"' in html
    assert html.index("/static/js/subtitle_filters.js") < html.index("/static/js/app.js")


def test_app_consulta_idioma_y_filtra_formatos_y_traduccion():
    source = APP_JS.read_text(encoding="utf-8")
    assert 'language: languageFilter.value' in source
    assert "format: formatFilter.value" in source
    assert "translation: translationFilter.value" in source
    assert "subtitleTools.filterSubtitles" in source


@pytest.mark.skipif(NODE is None, reason="node no está instalado")
def test_filtros_de_subtitulos_aplican_metadatos_reales():
    result = subprocess.run(
        [NODE, str(ROOT / "tests" / "frontend_phase5_check.js")],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
