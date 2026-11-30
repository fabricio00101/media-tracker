"""Tests de la aplicación: página principal, handlers de error y Redis."""

import pytest

import config
from app import app, _redis_available, USE_REDIS, error_page_context


# ---------------------------------------------------------------------------
# Página principal
# ---------------------------------------------------------------------------
def test_index_devuelve_200(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert b'id="searchForm"' in resp.data


def test_index_sin_secreto_sigue_emitiendo_token_de_sesion(client, monkeypatch):
    monkeypatch.setattr(config, "API_SECRET_TOKEN", "")
    response = client.get("/")
    assert response.status_code == 200
    assert b'name="api-token"' in response.data
    assert response.headers.get("Set-Cookie", "").lower().find("httponly") >= 0
    assert "samesite=lax" in response.headers.get("Set-Cookie", "").lower()


def test_index_protegido_muestra_login_sin_token(client, monkeypatch):
    monkeypatch.setattr(config, "API_SECRET_TOKEN", "secreto-no-renderizar")
    with client.session_transaction() as sess:
        sess["api_token"] = "token-antiguo-no-valido"

    response = client.get("/")
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "authForm" in html
    assert "api-token" not in html
    assert "secreto-no-renderizar" not in html
    with client.session_transaction() as sess:
        assert "api_token" not in sess


def test_login_incorrecto_no_autentica_ni_revela_secreto(client, monkeypatch):
    monkeypatch.setattr(config, "API_SECRET_TOKEN", "secreto-servidor")
    response = client.post("/api/auth/session", json={"token": "token-incorrecto"})
    assert response.status_code == 401
    assert "secreto-servidor" not in response.get_data(as_text=True)
    with client.session_transaction() as sess:
        assert sess.get("api_authenticated") is not True


def test_login_correcto_emite_token_de_sesion(client, monkeypatch):
    monkeypatch.setattr(config, "API_SECRET_TOKEN", "secreto-servidor")
    response = client.post("/api/auth/session", json={"token": "secreto-servidor"})
    assert response.status_code == 204
    page = client.get("/")
    html = page.get_data(as_text=True)
    assert page.status_code == 200
    assert 'name="api-token"' in html
    assert "secreto-servidor" not in html
    with client.session_transaction() as sess:
        assert sess.get("api_authenticated") is True
        assert sess.get("api_token")


def test_logout_invalida_la_sesion_autenticada(client, monkeypatch):
    monkeypatch.setattr(config, "API_SECRET_TOKEN", "secreto-servidor")
    assert client.post(
        "/api/auth/session", json={"token": "secreto-servidor"}
    ).status_code == 204
    with client.session_transaction() as sess:
        token = sess["api_token"]

    assert client.post("/api/auth/logout").status_code == 204
    with client.session_transaction() as sess:
        assert not sess
    page = client.get("/")
    assert b"authForm" in page.data
    assert b'name="api-token"' not in page.data
    assert client.get(
        "/api/internal/status", headers={"X-Api-Token": token}
    ).status_code == 403


def test_login_rechaza_origen_distinto(client, monkeypatch):
    monkeypatch.setattr(config, "API_SECRET_TOKEN", "secreto-servidor")
    response = client.post(
        "/api/auth/session",
        json={"token": "secreto-servidor"},
        headers={"Origin": "https://evil.example"},
    )
    assert response.status_code == 403
    with client.session_transaction() as sess:
        assert sess.get("api_authenticated") is not True


def test_validate_config_rechaza_secret_key_default_en_produccion(monkeypatch):
    monkeypatch.setattr(config, "SECRET_KEY", config.DEFAULT_SECRET_KEY)
    monkeypatch.setenv("FLASK_ENV", "production")
    monkeypatch.delenv("APP_ENV", raising=False)
    with pytest.raises(RuntimeError, match="SECRET_KEY debe configurarse"):
        config.validate_config()


def test_validate_config_advierte_secret_key_default_en_desarrollo(
    monkeypatch, caplog
):
    monkeypatch.setattr(config, "SECRET_KEY", config.DEFAULT_SECRET_KEY)
    monkeypatch.delenv("FLASK_ENV", raising=False)
    monkeypatch.delenv("APP_ENV", raising=False)
    config.validate_config()
    assert "SECRET_KEY usa el valor de desarrollo" in caplog.text


# ---------------------------------------------------------------------------
# Handlers de error: HTML para la web, JSON para la API
# ---------------------------------------------------------------------------
def test_404_html_usa_pagina_de_error(client):
    resp = client.get("/ruta-que-no-existe")
    assert resp.status_code == 404
    assert b"Error del Servidor" not in resp.data, "un 404 no debe decir 500"
    assert "Página no encontrada".encode() in resp.data
    assert "404 - No encontramos lo que buscas".encode() in resp.data


def test_404_api_devuelve_json(client):
    resp = client.get("/api/que-no-existe")
    assert resp.status_code == 404

    data = resp.get_json()
    assert data is not None, "las rutas /api/* deben responder JSON, no HTML"
    assert "error" in data
    assert data["error"]


# ---------------------------------------------------------------------------
# Contexto dinámico de la página de error
# ---------------------------------------------------------------------------
def test_contexto_error_404():
    ctx = error_page_context(404)
    assert ctx["code"] == 404
    assert ctx["title"] == "Página no encontrada"
    assert ctx["subtitle"].startswith("404")


def test_contexto_error_500():
    ctx = error_page_context(500)
    assert ctx["code"] == 500
    assert ctx["title"] == "Error del Servidor"
    assert ctx["subtitle"].startswith("500")


def test_contexto_error_desconocido_usa_el_codigo():
    """Códigos no previstos (429, 503, ...) deben mostrar su propio número."""
    ctx = error_page_context(503, "Servicio caído")
    assert ctx["code"] == 503
    assert "503" in ctx["subtitle"]
    assert ctx["description"] == "Servicio caído"


def test_contexto_error_sin_description_no_falla():
    ctx = error_page_context(418)
    assert ctx["code"] == 418
    assert ctx["description"]


# ---------------------------------------------------------------------------
# Detección de Redis con degradación a memoria
# ---------------------------------------------------------------------------
def test_redis_sin_url_devuelve_false():
    assert _redis_available("") is False


def test_redis_inaccesible_devuelve_false():
    # Puerto 1: conexión rechazada al instante, sin esperas de timeout
    assert _redis_available("redis://127.0.0.1:1/0") is False


def test_use_redis_es_booleano():
    """USE_REDIS se calcula al arrancar y debe ser un booleano, no una cadena."""
    assert isinstance(USE_REDIS, bool)


def test_sin_redis_url_no_usa_redis():
    """Si no hay REDIS_URL declarada, el arranque debe degradar a memoria."""
    import config

    if not config.REDIS_URL:
        assert USE_REDIS is False
