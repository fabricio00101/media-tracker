"""Tests focales de la Fase 1: diagnóstico de integraciones.

Cubren el endpoint seguro GET /api/internal/status y la página /diagnostico:
- Prowlarr/TMDB/Deluge sin credenciales => no configurado.
- OpenSubtitles según su configuración real.
- Redis ausente => almacenamiento local; configurado pero no disponible != no configurado.
- Timeouts, errores que no tumban la app, no bloqueo de la carga normal.
- Sin secretos, credenciales, URLs sensibles, respuestas completas ni trazas.
- Autenticación con API_SECRET_TOKEN y token por sesión (patrones existentes).
"""

import json
import sys
import types
from unittest.mock import MagicMock, patch

import pytest
import requests

import services.diagnostics as diag
import routes.diagnostics as diag_routes

ESTADOS = {diag.DISPONIBLE, diag.NO_DISPONIBLE, diag.NO_CONFIGURADO}
CAMPOS_MINIMOS = {"name", "state", "latency_ms", "message"}

# Centinelas que nunca deben aparecer en la salida.
SECRETO_PROWLARR = "PROWLARR-KEY-SUPERSECRETA-123"
SECRETO_TMDB = "TMDB-KEY-SUPERSECRETA-456"
SECRETO_OS = "OPENSUBTITLES-SECRETA-789"
SECRETO_DELUGE = "DELUGE-PASSWORD-SUPERSECRETA"
SECRETO_REDIS = "REDIS-SECRETA-000"
URL_SENSIBLE = "http://usuario:contrasena-oculta@host-privado-secreto:9696"


def _mock_response(status_code=200, json_data=None):
    res = MagicMock()
    res.status_code = status_code
    res.json.return_value = json_data if json_data is not None else {}
    return res


# ---------------------------------------------------------------------------
# Schema común
# ---------------------------------------------------------------------------

def test_estados_y_campos_minimos_por_servicio():
    for check in (
        diag._check_prowlarr,
        diag._check_tmdb,
        diag._check_opensubtitles,
        diag._check_deluge,
        diag._check_redis,
    ):
        nombre = check.__name__
        with patch.object(diag.requests, "get", side_effect=requests.exceptions.ConnectionError("x")), \
             patch.object(diag.requests, "post", side_effect=requests.exceptions.ConnectionError("x")), \
             patch.dict(sys.modules, {"redis": types.SimpleNamespace(
                 Redis=types.SimpleNamespace(from_url=lambda *a, **k: (_ for _ in ()).throw(Exception("x"))))}):
            resultado = diag._run_check(nombre, check)
        assert CAMPOS_MINIMOS <= set(resultado), resultado
        assert resultado["state"] in ESTADOS, resultado
        assert isinstance(resultado["latency_ms"], (int, float)) and resultado["latency_ms"] >= 0
        assert isinstance(resultado["message"], str) and resultado["message"].strip()


def test_collect_status_devuelve_las_cinco_integraciones():
    with patch.object(diag, "_check_prowlarr", return_value=(diag.NO_CONFIGURADO, "x")), \
         patch.object(diag, "_check_tmdb", return_value=(diag.NO_CONFIGURADO, "x")), \
         patch.object(diag, "_check_opensubtitles", return_value=(diag.NO_CONFIGURADO, "x")), \
         patch.object(diag, "_check_deluge", return_value=(diag.NO_CONFIGURADO, "x")), \
         patch.object(diag, "_check_redis", return_value=(diag.NO_CONFIGURADO, "x")):
        payload = diag.collect_status()

    assert payload["timeout_seconds"] == diag.CHECK_TIMEOUT_SECONDS
    assert payload["generated_at"]
    nombres = {s["name"] for s in payload["services"]}
    assert nombres == {"Prowlarr", "TMDB", "OpenSubtitles", "Deluge", "Redis"}
    assert len(payload["services"]) == 5


def test_comprobacion_lenta_tiene_limite_duro_no_bloquea(client):
    """Una comprobación colgada no bloquea la respuesta más allá del timeout duro."""
    import time

    hard = diag.CHECK_TIMEOUT_SECONDS + diag.RESULT_TIMEOUT_SLACK_SECONDS

    def colgada():
        time.sleep(hard + 5)
        return (diag.DISPONIBLE, "tarde")

    with patch.object(diag, "_check_prowlarr", side_effect=colgada), \
         patch.object(diag, "_check_tmdb", return_value=(diag.NO_CONFIGURADO, "x")), \
         patch.object(diag, "_check_opensubtitles", return_value=(diag.NO_CONFIGURADO, "x")), \
         patch.object(diag, "_check_deluge", return_value=(diag.NO_CONFIGURADO, "x")), \
         patch.object(diag, "_check_redis", return_value=(diag.NO_CONFIGURADO, "x")):
        inicio = time.perf_counter()
        payload = diag.collect_status()
        transcurrido = time.perf_counter() - inicio

    por_nombre = {s["name"]: s for s in payload["services"]}
    assert por_nombre["Prowlarr"]["state"] == diag.NO_DISPONIBLE
    assert len(payload["services"]) == 5
    # no esperó a que terminara la comprobación colgada
    assert transcurrido < hard + 4


def test_una_comprobacion_que_falla_no_tumba_el_resto():
    with patch.object(diag, "_check_prowlarr", side_effect=RuntimeError("boom secreto")), \
         patch.object(diag, "_check_tmdb", return_value=(diag.DISPONIBLE, "ok")), \
         patch.object(diag, "_check_opensubtitles", return_value=(diag.NO_CONFIGURADO, "x")), \
         patch.object(diag, "_check_deluge", return_value=(diag.NO_CONFIGURADO, "x")), \
         patch.object(diag, "_check_redis", return_value=(diag.NO_CONFIGURADO, "x")):
        payload = diag.collect_status()

    por_nombre = {s["name"]: s for s in payload["services"]}
    assert por_nombre["Prowlarr"]["state"] == diag.NO_DISPONIBLE
    assert por_nombre["TMDB"]["state"] == diag.DISPONIBLE
    assert len(payload["services"]) == 5
    assert "boom secreto" not in json.dumps(payload)


# ---------------------------------------------------------------------------
# Criterios de aceptación por servicio
# ---------------------------------------------------------------------------

# --- Prowlarr ---------------------------------------------------------------

def test_prowlarr_sin_api_key_no_configurado_sin_red():
    with patch.object(diag.config, "PROWLARR_API_KEY", ""), \
         patch.object(diag.requests, "get") as mock_get:
        estado, msg = diag._check_prowlarr()
    assert estado == diag.NO_CONFIGURADO
    assert "PROWLARR_API_KEY" in msg
    mock_get.assert_not_called()


def test_prowlarr_disponible_con_timeout_y_header():
    with patch.object(diag.config, "PROWLARR_API_KEY", "clave"), \
         patch.object(diag.requests, "get", return_value=_mock_response(200)) as mock_get:
        estado, _ = diag._check_prowlarr()
    assert estado == diag.DISPONIBLE
    kwargs = mock_get.call_args.kwargs
    assert kwargs["timeout"] == diag.CHECK_TIMEOUT_SECONDS
    assert kwargs["headers"]["X-Api-Key"] == "clave"
    # la clave va por header, nunca por query string
    assert "clave" not in str(mock_get.call_args.args)


def test_prowlarr_credenciales_invalidas_no_disponible():
    with patch.object(diag.config, "PROWLARR_API_KEY", "clave"), \
         patch.object(diag.requests, "get", return_value=_mock_response(401)):
        estado, msg = diag._check_prowlarr()
    assert estado == diag.NO_DISPONIBLE
    assert "PROWLARR_API_KEY" in msg


def test_prowlarr_timeout_no_disponible():
    with patch.object(diag.config, "PROWLARR_API_KEY", "clave"), \
         patch.object(diag.requests, "get", side_effect=requests.exceptions.Timeout("lento")):
        estado, msg = diag._check_prowlarr()
    assert estado == diag.NO_DISPONIBLE
    assert "timeout" in msg.lower()


def test_prowlarr_conexion_rechazada_no_disponible():
    with patch.object(diag.config, "PROWLARR_API_KEY", "clave"), \
         patch.object(diag.requests, "get", side_effect=requests.exceptions.ConnectionError("no")):
        estado, _ = diag._check_prowlarr()
    assert estado == diag.NO_DISPONIBLE


# --- TMDB -------------------------------------------------------------------

def test_tmdb_sin_api_key_no_configurado_sin_red():
    with patch.object(diag.config, "TMDB_API_KEY", ""), \
         patch.object(diag.requests, "get") as mock_get:
        estado, msg = diag._check_tmdb()
    assert estado == diag.NO_CONFIGURADO
    assert "TMDB_API_KEY" in msg
    mock_get.assert_not_called()


def test_tmdb_disponible_con_timeout():
    with patch.object(diag.config, "TMDB_API_KEY", "clave"), \
         patch.object(diag.requests, "get", return_value=_mock_response(200)) as mock_get:
        estado, _ = diag._check_tmdb()
    assert estado == diag.DISPONIBLE
    assert mock_get.call_args.kwargs["timeout"] == diag.CHECK_TIMEOUT_SECONDS


def test_tmdb_credenciales_invalidas_no_disponible():
    with patch.object(diag.config, "TMDB_API_KEY", "clave"), \
         patch.object(diag.requests, "get", return_value=_mock_response(401)):
        estado, _ = diag._check_tmdb()
    assert estado == diag.NO_DISPONIBLE


# --- OpenSubtitles ----------------------------------------------------------

def test_opensubtitles_sin_api_key_no_configurado():
    with patch.object(diag.config, "OPENSUBTITLES_API_KEY", ""), \
         patch.object(diag.requests, "post") as mock_post:
        estado, msg = diag._check_opensubtitles()
    assert estado == diag.NO_CONFIGURADO
    assert "OPENSUBTITLES_API_KEY" in msg
    mock_post.assert_not_called()


def test_opensubtitles_solo_api_key_configurada_segun_configuracion_real():
    """Con solo API key la búsqueda real funciona, pero la descarga no; no se afirma más."""
    with patch.object(diag.config, "OPENSUBTITLES_API_KEY", "clave"), \
         patch.object(diag.config, "OPENSUBTITLES_USER", ""), \
         patch.object(diag.config, "OPENSUBTITLES_PASSWORD", ""), \
         patch.object(diag.requests, "post") as mock_post:
        estado, msg = diag._check_opensubtitles()
    assert estado == diag.DISPONIBLE
    assert "OPENSUBTITLES_USER" in msg and "OPENSUBTITLES_PASSWORD" in msg
    mock_post.assert_not_called()  # sin usuario+contraseña no hay login que verificar


def test_opensubtitles_login_completo_disponible():
    with patch.object(diag.config, "OPENSUBTITLES_API_KEY", "clave"), \
         patch.object(diag.config, "OPENSUBTITLES_USER", "usuario"), \
         patch.object(diag.config, "OPENSUBTITLES_PASSWORD", "clave"), \
         patch.object(diag.requests, "post", return_value=_mock_response(200, {"token": "tok"})) as mock_post:
        estado, _ = diag._check_opensubtitles()
    assert estado == diag.DISPONIBLE
    kwargs = mock_post.call_args.kwargs
    assert kwargs["timeout"] == diag.CHECK_TIMEOUT_SECONDS
    assert kwargs["headers"]["Api-Key"] == "clave"
    assert kwargs["json"] == {"username": "usuario", "password": "clave"}


def test_opensubtitles_login_rechazado_no_disponible():
    with patch.object(diag.config, "OPENSUBTITLES_API_KEY", "clave"), \
         patch.object(diag.config, "OPENSUBTITLES_USER", "usuario"), \
         patch.object(diag.config, "OPENSUBTITLES_PASSWORD", "mala"), \
         patch.object(diag.requests, "post", return_value=_mock_response(401)):
        estado, _ = diag._check_opensubtitles()
    assert estado == diag.NO_DISPONIBLE


def test_opensubtitles_login_sin_token_no_disponible():
    with patch.object(diag.config, "OPENSUBTITLES_API_KEY", "clave"), \
         patch.object(diag.config, "OPENSUBTITLES_USER", "usuario"), \
         patch.object(diag.config, "OPENSUBTITLES_PASSWORD", "clave"), \
         patch.object(diag.requests, "post", return_value=_mock_response(200, {})):
        estado, _ = diag._check_opensubtitles()
    assert estado == diag.NO_DISPONIBLE


# --- Deluge -----------------------------------------------------------------

def test_deluge_sin_url_no_configurado():
    with patch.object(diag.config, "DELUGE_URL", ""), \
         patch.object(diag.config, "DELUGE_PASSWORD", "clave"), \
         patch.object(diag.requests, "post") as mock_post:
        estado, msg = diag._check_deluge()
    assert estado == diag.NO_CONFIGURADO
    assert "DELUGE_URL" in msg and "DELUGE_PASSWORD" in msg
    mock_post.assert_not_called()


def test_deluge_sin_credenciales_no_configurado():
    with patch.object(diag.config, "DELUGE_URL", "http://deluge:8112"), \
         patch.object(diag.config, "DELUGE_PASSWORD", ""), \
         patch.object(diag.requests, "post") as mock_post:
        estado, _ = diag._check_deluge()
    assert estado == diag.NO_CONFIGURADO
    mock_post.assert_not_called()


def test_deluge_login_ok_disponible():
    with patch.object(diag.config, "DELUGE_URL", "http://deluge:8112"), \
         patch.object(diag.config, "DELUGE_PASSWORD", "clave"), \
         patch.object(diag.requests, "post", return_value=_mock_response(200, {"result": True, "error": None})) as mock_post:
        estado, _ = diag._check_deluge()
    assert estado == diag.DISPONIBLE
    kwargs = mock_post.call_args.kwargs
    assert kwargs["timeout"] == diag.CHECK_TIMEOUT_SECONDS
    assert kwargs["json"]["method"] == "auth.login"
    assert kwargs["json"]["params"] == ["clave"]
    assert mock_post.call_args.args[0].endswith("/json")


def test_deluge_password_incorrecta_no_disponible():
    with patch.object(diag.config, "DELUGE_URL", "http://deluge:8112"), \
         patch.object(diag.config, "DELUGE_PASSWORD", "mala"), \
         patch.object(diag.requests, "post", return_value=_mock_response(200, {"result": False})):
        estado, msg = diag._check_deluge()
    assert estado == diag.NO_DISPONIBLE
    assert "DELUGE_PASSWORD" in msg


def test_deluge_timeout_no_disponible():
    with patch.object(diag.config, "DELUGE_URL", "http://deluge:8112"), \
         patch.object(diag.config, "DELUGE_PASSWORD", "clave"), \
         patch.object(diag.requests, "post", side_effect=requests.exceptions.Timeout("lento")):
        estado, _ = diag._check_deluge()
    assert estado == diag.NO_DISPONIBLE


def test_deluge_conexion_rechazada_no_disponible():
    with patch.object(diag.config, "DELUGE_URL", "http://deluge:8112"), \
         patch.object(diag.config, "DELUGE_PASSWORD", "clave"), \
         patch.object(diag.requests, "post", side_effect=requests.exceptions.ConnectionError("no")):
        estado, _ = diag._check_deluge()
    assert estado == diag.NO_DISPONIBLE


# --- Redis ------------------------------------------------------------------

def test_redis_no_configurado_almacenamiento_local():
    with patch.object(diag.config, "REDIS_URL", ""):
        estado, msg = diag._check_redis()
    assert estado == diag.NO_CONFIGURADO
    assert diag.STORAGE_LOCAL in msg


def test_redis_configurado_pero_no_disponible_distinto_de_no_configurado():
    """REDIS_URL definida pero Redis caído => no disponible, NO no configurado."""
    with patch.object(diag.config, "REDIS_URL", "redis://127.0.0.1:1/0"):
        estado, msg = diag._check_redis()
    assert estado == diag.NO_DISPONIBLE
    assert estado != diag.NO_CONFIGURADO
    assert "REDIS_URL" in msg or "Redis" in msg


def test_redis_configurado_y_disponible():
    redis = pytest.importorskip("redis")
    assert redis  # la librería está disponible

    cliente = MagicMock()
    cliente.ping.return_value = True
    modulo_fake = types.SimpleNamespace(Redis=types.SimpleNamespace(from_url=lambda *a, **k: cliente))
    with patch.object(diag.config, "REDIS_URL", "redis://redis-privado:6379/0"), \
         patch.dict(sys.modules, {"redis": modulo_fake}):
        estado, _ = diag._check_redis()
    assert estado == diag.DISPONIBLE


def test_redis_usa_timeouts_cortos():
    capturado = {}

    def fake_from_url(url, **kwargs):
        capturado.update(kwargs)
        cliente = MagicMock()
        cliente.ping.return_value = True
        return cliente

    modulo_fake = types.SimpleNamespace(Redis=types.SimpleNamespace(from_url=fake_from_url))
    with patch.object(diag.config, "REDIS_URL", "redis://x:6379/0"), \
         patch.dict(sys.modules, {"redis": modulo_fake}):
        estado, _ = diag._check_redis()
    assert estado == diag.DISPONIBLE
    assert capturado["socket_connect_timeout"] <= diag.CHECK_TIMEOUT_SECONDS
    assert capturado["socket_timeout"] <= diag.CHECK_TIMEOUT_SECONDS


def test_redis_error_no_expone_detalles():
    modulo_fake = types.SimpleNamespace(
        Redis=types.SimpleNamespace(
            from_url=lambda *a, **k: (_ for _ in ()).throw(
                Exception("conexion fallida a redis://user:REDIS-SECRETA@host-privado:6379"))
        )
    )
    with patch.object(diag.config, "REDIS_URL", "redis://user:REDIS-SECRETA@host-privado:6379/0"), \
         patch.dict(sys.modules, {"redis": modulo_fake}):
        estado, msg = diag._check_redis()
    assert estado == diag.NO_DISPONIBLE
    assert "REDIS-SECRETA" not in msg
    assert "host-privado" not in msg


# ---------------------------------------------------------------------------
# Seguridad: sin secretos, URLs sensibles, respuestas completas ni trazas
# ---------------------------------------------------------------------------

def test_no_se_exponen_secretos_urls_respuestas_ni_trazas():
    error_con_secretos = requests.exceptions.ConnectionError(
        f"fallo conectando a {URL_SENSIBLE} con key {SECRETO_PROWLARR} "
        f"token={SECRETO_TMDB} password={SECRETO_DELUGE}"
    )
    respuesta_completa = {"secreto_interno": SECRETO_OS, "detalle": "x" * 5000}

    with patch.object(diag.config, "PROWLARR_API_KEY", SECRETO_PROWLARR), \
         patch.object(diag.config, "PROWLARR_URL", URL_SENSIBLE), \
         patch.object(diag.config, "TMDB_API_KEY", SECRETO_TMDB), \
         patch.object(diag.config, "OPENSUBTITLES_API_KEY", SECRETO_OS), \
         patch.object(diag.config, "OPENSUBTITLES_USER", "usuario-secreto"), \
         patch.object(diag.config, "OPENSUBTITLES_PASSWORD", SECRETO_OS), \
         patch.object(diag.config, "DELUGE_URL", URL_SENSIBLE), \
         patch.object(diag.config, "DELUGE_PASSWORD", SECRETO_DELUGE), \
         patch.object(diag.config, "REDIS_URL", f"redis://user:{SECRETO_REDIS}@host-privado:6379/0"), \
         patch.object(diag.requests, "get", side_effect=error_con_secretos), \
         patch.object(diag.requests, "post", side_effect=error_con_secretos), \
         patch.dict(sys.modules, {"redis": types.SimpleNamespace(
             Redis=types.SimpleNamespace(from_url=lambda *a, **k: (_ for _ in ()).throw(Exception(SECRETO_REDIS))))}):
        payload = diag.collect_status()

    salida = json.dumps(payload)
    for secreto in (
        SECRETO_PROWLARR, SECRETO_TMDB, SECRETO_OS, SECRETO_DELUGE, SECRETO_REDIS,
        "contrasena-oculta", "host-privado-secreto", "usuario-secreto",
        "Traceback", "traceback", respuesta_completa["secreto_interno"],
    ):
        assert secreto not in salida, f"se filtró {secreto!r}"
    assert "x" * 5000 not in salida


def test_mensajes_no_incluyen_excepcion_original():
    with patch.object(diag.config, "PROWLARR_API_KEY", "clave"), \
         patch.object(diag.requests, "get",
                      side_effect=requests.exceptions.ConnectionError("DETALLE-INTERNO-XYZ http://x")):
        _, msg = diag._check_prowlarr()
    assert "DETALLE-INTERNO-XYZ" not in msg


def test_errores_no_filtran_valores_de_entorno(client):
    """Ni siquiera con todo configurado y fallando, la salida contiene valores."""
    with patch.object(diag.config, "PROWLARR_API_KEY", SECRETO_PROWLARR), \
         patch.object(diag.config, "TMDB_API_KEY", SECRETO_TMDB), \
         patch.object(diag.config, "DELUGE_PASSWORD", SECRETO_DELUGE), \
         patch.object(diag.requests, "get", side_effect=requests.exceptions.ConnectionError("x")), \
         patch.object(diag.requests, "post", side_effect=requests.exceptions.ConnectionError("x")):
        resp = client.get("/api/internal/status")
    assert resp.status_code == 200
    cuerpo = resp.get_data(as_text=True)
    assert SECRETO_PROWLARR not in cuerpo
    assert SECRETO_TMDB not in cuerpo
    assert SECRETO_DELUGE not in cuerpo


# ---------------------------------------------------------------------------
# Endpoint protegido: GET /api/internal/status
# ---------------------------------------------------------------------------

PAYLOAD_FAKE = {
    "generated_at": "2026-01-01T00:00:00+00:00",
    "timeout_seconds": diag.CHECK_TIMEOUT_SECONDS,
    "services": [
        {"name": n, "state": diag.NO_CONFIGURADO, "latency_ms": 0.1, "message": "x"}
        for n in ("Prowlarr", "TMDB", "OpenSubtitles", "Deluge", "Redis")
    ],
}


def test_endpoint_interno_responde_json_con_esquema(client):
    with patch.object(diag_routes, "collect_status", return_value=PAYLOAD_FAKE):
        resp = client.get("/api/internal/status")
    assert resp.status_code == 200
    datos = resp.get_json()
    assert datos["services"] and len(datos["services"]) == 5
    for servicio in datos["services"]:
        assert CAMPOS_MINIMOS <= set(servicio)
        assert servicio["state"] in ESTADOS


def test_endpoint_interno_solo_get(client):
    with patch.object(diag_routes, "collect_status", return_value=PAYLOAD_FAKE):
        assert client.post("/api/internal/status").status_code in (403, 404, 405)


def test_errores_no_tumban_la_app(client):
    with patch.object(diag_routes, "collect_status", side_effect=RuntimeError("boom")):
        resp = client.get("/api/internal/status")
    assert resp.status_code == 200
    assert resp.get_json()["services"] == []  # payload seguro de degradación


def test_app_sigue_disponible_con_integraciones_caidas(client):
    """La carga normal no depende de las comprobaciones de diagnóstico."""
    with patch.object(diag, "_check_prowlarr", side_effect=RuntimeError("x")), \
         patch.object(diag, "_check_tmdb", side_effect=RuntimeError("x")), \
         patch.object(diag, "_check_opensubtitles", side_effect=RuntimeError("x")), \
         patch.object(diag, "_check_deluge", side_effect=RuntimeError("x")), \
         patch.object(diag, "_check_redis", side_effect=RuntimeError("x")):
        assert client.get("/").status_code == 200
        resp = client.get("/api/internal/status")
    assert resp.status_code == 200
    assert len(resp.get_json()["services"]) == 5


def test_carga_normal_no_ejecuta_comprobaciones(client):
    """GET / no dispara ninguna comprobación de integraciones."""
    with patch.object(diag, "_check_prowlarr") as p, \
         patch.object(diag, "_check_tmdb") as t, \
         patch.object(diag, "_check_opensubtitles") as o, \
         patch.object(diag, "_check_deluge") as d, \
         patch.object(diag, "_check_redis") as r:
        assert client.get("/").status_code == 200
    for mock in (p, t, o, d, r):
        mock.assert_not_called()


# ---------------------------------------------------------------------------
# Autenticación: API_SECRET_TOKEN + token por sesión (patrones existentes)
# ---------------------------------------------------------------------------

def test_sin_api_secret_token_no_exige_token(client):
    with patch.object(diag_routes.config, "API_SECRET_TOKEN", ""), \
         patch.object(diag_routes, "collect_status", return_value=PAYLOAD_FAKE):
        resp = client.get("/api/internal/status")
    assert resp.status_code == 200


def test_con_api_secret_token_requiere_autorizacion(client):
    with patch.object(diag_routes.config, "API_SECRET_TOKEN", "secreto-servidor"), \
         patch.object(diag_routes, "collect_status", return_value=PAYLOAD_FAKE):
        assert client.get("/api/internal/status").status_code == 403
        assert client.get(
            "/api/internal/status", headers={"X-Api-Token": "malo"}).status_code == 403
        assert client.get(
            "/api/internal/status", headers={"X-Api-Token": "secreto-servidor"}).status_code == 200
        assert client.get(
            "/api/internal/status",
            headers={"Authorization": "Bearer secreto-servidor"}).status_code == 200


def test_token_por_sesion_valido_autoriza(client):
    with patch.object(diag_routes.config, "API_SECRET_TOKEN", "secreto-servidor"), \
         patch.object(diag_routes, "collect_status", return_value=PAYLOAD_FAKE):
        with client.session_transaction() as sess:
            sess["api_token"] = "token-de-sesion-aleatorio"
            sess["api_authenticated"] = True
        resp = client.get(
            "/api/internal/status", headers={"X-Api-Token": "token-de-sesion-aleatorio"})
    assert resp.status_code == 200


def test_no_autorizado_no_revela_detalles(client):
    with patch.object(diag_routes.config, "API_SECRET_TOKEN", "secreto-servidor"), \
         patch.object(diag_routes, "collect_status", return_value=PAYLOAD_FAKE) as mock_collect:
        resp = client.get("/api/internal/status")
    assert resp.status_code == 403
    assert "secreto-servidor" not in resp.get_data(as_text=True)
    mock_collect.assert_not_called()  # sin auth no se hacen comprobaciones


def test_token_de_sesion_de_visitante_no_autentica(client):
    with patch.object(diag_routes.config, "API_SECRET_TOKEN", "secreto-servidor"), \
         patch.object(diag_routes, "collect_status", return_value=PAYLOAD_FAKE) as collect:
        with client.session_transaction() as sess:
            sess["api_token"] = "token-de-visitante"
        response = client.get(
            "/api/internal/status",
            headers={"X-Api-Token": "token-de-visitante"},
        )
    assert response.status_code == 403
    collect.assert_not_called()


def test_diagnostico_protegido_sin_sesion_muestra_login(client, monkeypatch):
    monkeypatch.setattr(diag_routes.config, "API_SECRET_TOKEN", "secreto-servidor")
    response = client.get("/diagnostico")
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "authForm" in html
    assert "api-token" not in html
    assert "secreto-servidor" not in html


# ---------------------------------------------------------------------------
# Ruta de interfaz: GET /diagnostico
# ---------------------------------------------------------------------------

def test_ruta_diagnostico_renderiza_pagina_simple(client):
    resp = client.get("/diagnostico")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Diagnóstico" in html
    assert 'name="api-token"' in html
    assert 'src="/static/js/diagnostico.js"' in html


def test_pagina_diagnostico_no_muestra_valores_de_entorno(client):
    with patch.object(diag_routes.config, "PROWLARR_API_KEY", SECRETO_PROWLARR), \
         patch.object(diag_routes.config, "TMDB_API_KEY", SECRETO_TMDB), \
         patch.object(diag_routes.config, "DELUGE_PASSWORD", SECRETO_DELUGE), \
         patch.object(diag_routes.config, "API_SECRET_TOKEN", "secreto-servidor-no-renderizar"):
        resp = client.get("/diagnostico")
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert SECRETO_PROWLARR not in html
    assert SECRETO_TMDB not in html
    assert SECRETO_DELUGE not in html
    assert "secreto-servidor-no-renderizar" not in html


def test_diagnostico_no_rompe_carga_normal(client):
    assert client.get("/diagnostico").status_code == 200
    assert client.get("/").status_code == 200
