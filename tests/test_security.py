"""Tests de regresión de seguridad: SSRF, fuerza bruta y manejo de credenciales."""

import socket
from unittest.mock import patch, MagicMock

import pytest
import requests

import routes.deluge as deluge_mod
from utils.security import redact_secrets


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def fake_dns(mapping):
    """Devuelve un getaddrinfo falso: evita resolución DNS real en los tests."""

    def _getaddrinfo(host, port, *args, **kwargs):
        if host not in mapping:
            raise socket.gaierror(-2, "Name or service not known")
        ip = mapping[host]
        family = socket.AF_INET6 if ":" in ip else socket.AF_INET
        return [(family, socket.SOCK_STREAM, 6, "", (ip, 0))]

    return _getaddrinfo


# ---------------------------------------------------------------------------
# 1) SSRF: _is_safe_remote_url
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "url, mapping, esperado",
    [
        # Esquemas no web: siempre rechazados
        ("file:///C:/Windows/win.ini", {}, False),
        ("ftp://example.com/x.torrent", {}, False),
        ("javascript:alert(1)", {}, False),
        ("", {}, False),
        # Destinos link-local / metadata: rechazados
        ("http://169.254.169.254/latest/meta-data/", {"m": "169.254.169.254"}, False),
        ("http://metadata/", {"metadata": "169.254.169.254"}, False),
        ("http://[fe80::1]/", {"fe80::1": "fe80::1"}, False),
        # 0.0.0.0 apunta a localhost: rechazado
        ("http://0.0.0.0:80/", {"0.0.0.0": "0.0.0.0"}, False),
        # Host no resoluble: rechazado
        ("http://no-existe.invalid/", {}, False),
        # Hosts válidos: permitidos (Prowlarr suele estar en red privada)
        ("http://192.168.1.10:9696/api/v1/search", {"192.168.1.10": "192.168.1.10"}, True),
        ("http://localhost:9696/", {"localhost": "127.0.0.1"}, True),
        ("https://example.com/dl", {"example.com": "93.184.216.34"}, True),
    ],
)
def test_is_safe_remote_url(url, mapping, esperado):
    with patch("routes.deluge.socket.getaddrinfo", side_effect=fake_dns(mapping)):
        assert deluge_mod._is_safe_remote_url(url) is esperado


# ---------------------------------------------------------------------------
# 2) Endpoint Deluge: validaciones
# ---------------------------------------------------------------------------
@patch("routes.deluge.config.DELUGE_URL", "http://deluge:8112")
@patch("routes.deluge.config.DELUGE_PASSWORD", "mock_pass")
def test_deluge_rechaza_url_ssrf(client):
    """Un magnet que apunta a metadatos internos debe morir antes de tocar la red."""
    auth = MagicMock()
    auth.status_code = 200
    auth.json.return_value = {"result": True}

    mock_session = MagicMock()
    mock_session.post.return_value = auth

    with patch("routes.deluge.requests.Session", return_value=mock_session), patch(
        "routes.deluge.requests.get"
    ) as mock_get:
        resp = client.post(
            "/api/deluge/add",
            json={"magnet": "http://169.254.169.254/latest/meta-data/"},
        )
        assert resp.status_code == 502
        assert resp.get_json()["error"] == deluge_mod.SAFE_REMOTE_URL_ERROR
        assert "169.254.169.254" not in resp.get_data(as_text=True)
        assert "http://" not in resp.get_data(as_text=True)
        mock_get.assert_not_called()


@patch("routes.deluge.config.DELUGE_URL", "http://deluge:8112")
@patch("routes.deluge.config.DELUGE_PASSWORD", "mock_pass")
def test_deluge_sin_magnet_devuelve_400(client):
    resp = client.post("/api/deluge/add", json={})
    assert resp.status_code == 400
    assert "error" in resp.get_json()


@patch("routes.deluge.config.DELUGE_URL", "")
@patch("routes.deluge.config.DELUGE_PASSWORD", "")
def test_deluge_sin_credenciales_devuelve_500(client):
    resp = client.post("/api/deluge/add", json={"magnet": "magnet:?xt=urn:btih:123"})
    assert resp.status_code == 500
    assert ".env" in resp.get_json()["error"]


# ---------------------------------------------------------------------------
# 3) Fuerza bruta: el endpoint que recibe la contraseña tiene límite
# ---------------------------------------------------------------------------
@patch("routes.deluge.config.DELUGE_URL", "http://deluge:8112")
@patch("routes.deluge.config.DELUGE_PASSWORD", "mock_pass")
def test_deluge_tiene_rate_limit(client):
    """Era el único endpoint sin @limiter: la contraseña viaja en JSON-RPC."""

    def _conexion_rechazada(*args, **kwargs):
        raise requests.exceptions.ConnectionError("sin conexion")

    with patch("routes.deluge.requests.Session") as mock_session:
        mock_session.return_value.post.side_effect = _conexion_rechazada

        codes = [
            client.post(
                "/api/deluge/add", json={"magnet": "magnet:?xt=urn:btih:123"}
            ).status_code
            for _ in range(11)
        ]

    # 10 dentro de la cuota (fallan por conexión, no por límite), la 11.ª bloqueada
    assert codes[:10] == [503] * 10, codes
    assert codes[10] == 429, codes


# ---------------------------------------------------------------------------
# 4) La API key de Prowlarr viaja por header, nunca por query string
# ---------------------------------------------------------------------------
@patch("routes.search.config.PROWLARR_API_KEY", "super-secreta")
@patch("services.prowlarr_service.requests.get")
def test_prowlarr_api_key_por_header(mock_get, client):
    mock_res = mock_get.return_value
    mock_res.status_code = 200
    mock_res.json.return_value = []
    mock_res.raise_for_status.return_value = None

    resp = client.get("/api/search?query=matrix&min_size_gb=1")
    assert resp.status_code == 200

    _url, kwargs = mock_get.call_args
    assert kwargs["headers"]["X-Api-Key"] == "super-secreta"
    assert "apikey" not in kwargs["params"]


# ---------------------------------------------------------------------------
# 5) Cabeceras de seguridad y autenticación opcional de Deluge (Etapa 4)
# ---------------------------------------------------------------------------
def test_security_headers_present(client):
    res = client.get("/")
    assert res.status_code == 200
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "SAMEORIGIN"
    assert res.headers.get("X-XSS-Protection") == "1; mode=block"
    assert res.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"


@patch("routes.deluge.config.API_SECRET_TOKEN", "token-secreto-123")
@patch("routes.deluge.config.DELUGE_URL", "http://localhost:8112")
@patch("routes.deluge.config.DELUGE_PASSWORD", "pwd")
def test_deluge_token_authorization(client):
    # 1) Sin token -> 403
    res_no_auth = client.post("/api/deluge/add", json={"magnet": "magnet:?xt=urn:btih:1"})
    assert res_no_auth.status_code == 403

    # 2) Token inválido -> 403
    res_bad_auth = client.post(
        "/api/deluge/add",
        json={"magnet": "magnet:?xt=urn:btih:1"},
        headers={"X-Api-Token": "token-falso"},
    )
    assert res_bad_auth.status_code == 403

    # 3) Token correcto vía Bearer -> pasa la autorización (devuelve 401 por password falsa de Deluge o 503 por conexión)
    res_ok_auth = client.post(
        "/api/deluge/add",
        json={"magnet": "magnet:?xt=urn:btih:1"},
        headers={"Authorization": "Bearer token-secreto-123"},
    )
    assert res_ok_auth.status_code in (401, 503)


@pytest.mark.parametrize(
    "source,secrets",
    [
        ("https://usuario:clave-url@media.example/dl", ["usuario:clave-url"]),
        ("redis://:clave-redis@cache.example:6379/0", ["clave-redis"]),
        ("Authorization: Bearer token-bearer-123", ["token-bearer-123"]),
        ('{"password": "clave-json", "token": "token-json"}', ["clave-json", "token-json"]),
        ("api_key=clave-api&access_token=token-acceso", ["clave-api", "token-acceso"]),
        (
            'https://u:pw@host/x?api_key=api-secret Authorization: Bearer bearer-secret '
            '{"client_secret": "json-secret"}',
            ["u:pw", "api-secret", "bearer-secret", "json-secret"],
        ),
    ],
)
def test_redact_secrets_cubre_formatos_comunes(source, secrets):
    result = redact_secrets(source)
    for secret in secrets:
        assert secret not in result
    assert "***" in result


def test_ssrf_error_no_revela_destino_y_log_conserva_detalle(client, caplog):
    def fake_dns(host, port, *args, **kwargs):
        destinos = {
            "127.0.0.1": "127.0.0.1",
            "localhost": "127.0.0.1",
            "metadata.example": "169.254.169.254",
            "slow.example": "93.184.216.34",
        }
        if host == "invalid.example":
            raise socket.gaierror(-2, "Name or service not known")
        ip = destinos.get(host, "93.184.216.34")
        family = socket.AF_INET6 if ":" in ip else socket.AF_INET
        return [(family, socket.SOCK_STREAM, 6, "", (ip, 0))]

    login = MagicMock()
    login.json.return_value = {"result": True}
    mock_session = MagicMock()
    mock_session.post.return_value = login

    def download(url, **kwargs):
        if "slow.example" in url:
            raise requests.Timeout(
                "https://usuario:clave-url@slow.example/dl?api_key=clave-api"
            )
        raise AssertionError("El destino bloqueado no debe iniciar una descarga")

    targets = [
        ("http://127.0.0.1/private", "127.0.0.1"),
        ("http://localhost/private", "localhost"),
        ("http://metadata.example/latest", "169.254.169.254"),
        ("http://invalid.example/private", "invalid.example"),
        ("https://slow.example/dl?api_key=clave-api", "slow.example"),
    ]
    with patch.object(deluge_mod.config, "DELUGE_URL", "http://deluge:8112"), \
         patch.object(deluge_mod.config, "DELUGE_PASSWORD", "mock_pass"), \
         patch.object(deluge_mod.config, "SSRF_ALLOW_PRIVATE_TARGETS", False), \
         patch.object(deluge_mod.requests, "Session", return_value=mock_session), \
         patch.object(deluge_mod.socket, "getaddrinfo", side_effect=fake_dns), \
         patch.object(deluge_mod.requests, "get", side_effect=download):
        for url, detail in targets:
            response = client.post("/api/deluge/add", json={"magnet": url})
            assert response.status_code == 502
            assert response.get_json()["error"] == deluge_mod.SAFE_REMOTE_URL_ERROR
            body = response.get_data(as_text=True)
            assert detail not in body
            assert "http://" not in body and "https://" not in body
            assert "clave-api" not in body and "clave-url" not in body

        invalid_scheme = client.post(
            "/api/deluge/add", json={"magnet": "file:///C:/private/file.torrent"}
        )
        assert invalid_scheme.status_code == 400
        assert "file:///C:/private" not in invalid_scheme.get_data(as_text=True)

    assert "127.0.0.1" in caplog.text
    assert "169.254.169.254" in caplog.text
    assert "invalid.example" in caplog.text
    assert "clave-api" not in caplog.text
    assert "clave-url" not in caplog.text
