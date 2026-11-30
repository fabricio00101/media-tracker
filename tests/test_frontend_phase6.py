import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
INDEX_HTML = ROOT / "templates" / "index.html"
APP_JS = ROOT / "static" / "js" / "app.js"
BACKUP_JS = ROOT / "static" / "js" / "collection_backup.js"
NODE = shutil.which("node")


def test_ui_respalda_coleccion_e_historial_sin_servidor():
    html = INDEX_HTML.read_text(encoding="utf-8")
    for element_id in (
        "exportCollectionBtn",
        "importCollectionBtn",
        "collectionImportFile",
        "mergeCollectionBtn",
        "replaceCollectionBtn",
        "collectionBackupStatus",
    ):
        assert f'id="{element_id}"' in html
    assert html.index("/static/js/collection_backup.js") < html.index("/static/js/app.js")


def test_importacion_valida_antes_de_escribir_y_confirma_reemplazo():
    source = APP_JS.read_text(encoding="utf-8")
    reader = source[
        source.index('backupFileInput.addEventListener("change"'):
        source.index("const applyCollectionImport")
    ]
    assert "MTCollectionBackup.validateBackup(parsed)" in reader
    assert "localStorage.setItem(" not in reader
    assert "window.confirm(" in source
    assert "MAX_BACKUP_FILE_BYTES" in source
    assert "renderSearchHistory();" in source
    assert "syncFavoriteButtons();" in source


@pytest.mark.skipif(NODE is None, reason="node no está instalado")
def test_respaldo_versionado_valida_y_combina_sin_sobrescribir():
    result = subprocess.run(
        [NODE, str(ROOT / "tests" / "frontend_phase6_check.js")],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
