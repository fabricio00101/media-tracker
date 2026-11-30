"""Fase 4: selección y envío de MÚLTIPLES torrents a Deluge.

Cubre el endpoint de lote `POST /api/deluge/add-batch` (sin tocar
`/api/deluge/add`):

- **Lote vacío** -> error seguro (400), nada se envía.
- **Duplicados por magnet o infohash** -> `duplicado`, no se cuentan, no se
  envían dos veces (incluye mismo infohash con distinto magnet; base32 vs hex).
- **Resultado individual por torrent**: `enviado` | `duplicado` | `rechazado`
  (validación) | `error` (servicio).
- **Fallos parciales** NO hacen parecer exitoso todo el lote (`ok=false`).
- **Separación de lotes por obra/temporada** cuando corresponda (`lotes`).
- **Conserva protección**: `_is_authorized` (API_SECRET_TOKEN + token por
  sesión) -> 403 sin autorización y sin tocar Deluge.
- **Conserva validaciones**: SSRF (`_download_torrent`/`_is_safe_remote_url`),
  magnet, archivo `.torrent` (bencode/tamaño); **nada se envía a Deluge fuera
  de esas validaciones**; no se devuelve `str(e)` crudo; `redact_secrets`.
- Reutiliza UNA sesión Deluge + UN `auth.login`; mismos métodos JSON-RPC.

Falla sin la funcionalidad de Fase 4 (sin dependencias nuevas; sin red real).
"""

from unittest.mock import MagicMock, patch
import ipaddress
import socket

import pytest
import requests

import routes.deluge as deluge_mod

DELUGE_URL = "http://deluge:8112"
DELUGE_PW = "mock_pass"

MAGNET_A = "magnet:?xt=urn:btih:" + "a" * 40 + "&dn=Pelicula+A"
MAGNET_A_OTRO = "magnet:?xt=urn:btih:" + "a" * 40 + "&dn=Otro+nombre&tr=udp://tracker"
MAGNET_B = "magnet:?xt=urn:btih:" + "b" * 40 + "&dn=Pelicula+B"
MAGNET_C = "magnet:?xt=urn:btih:" + "c" * 40 + "&dn=Pelicula+C"

# base32 (RFC4648) del infohash 0xAAAA... (32 'A's hex == base32 '...'):
# infohash hex 'a'*40 <-> base32 de 20 bytes 0xAA.
INFOHASH_HEX_A = "a" * 40
# base32 para 20 bytes 0xAA = '5' repetido? '5' no; calculamos con base64.
import base64  # noqa: E402
BASE32_A = base64.b32encode(bytes([0xAA] * 20)).decode()  # 32 chars


def _mock_response(status_code=200, json_data=None, content=b"", headers=None):
    res = MagicMock()
    res.status_code = status_code
    res.json.return_value = json_data if json_data is not None else {}
    res.content = content
    res.headers = headers or {}
    res.raise_for_status.return_value = None
    res.iter_content.side_effect = lambda chunk_size=65536: iter([content])
    return res


def _ok_login():
    return _mock_response(json_data={"result": True})


def _add_ok():
    return _mock_response(json_data={"result": "id", "error": None})


def _session(login=None, adds=None):
    s = MagicMock()
    s.post.side_effect = [login or _ok_login()] + list(adds or [])
    return s


def _post(client, payload, headers=None):
    return client.post("/api/deluge/add-batch", json=payload, headers=headers or {})


def _sent_adds(mock_session):
    """Llamadas a session.post que NO son auth.login (envíos a Deluge)."""
    return [
        c for c in mock_session.post.call_args_list
        if c.kwargs.get("json", {}).get("method", "").startswith("core.add_torrent")
        or (len(c.args) >= 2 and isinstance(c.args[1], dict) and str(c.args[1].get("method", "")).startswith("core.add_torrent"))
    ]


@pytest.fixture
def deluge_env():
    def fake_dns(host, port, *args, **kwargs):
        try:
            resolved = str(ipaddress.ip_address(host))
        except ValueError:
            resolved = "93.184.216.34"
        family = socket.AF_INET6 if ":" in resolved else socket.AF_INET
        return [(family, socket.SOCK_STREAM, 6, "", (resolved, 0))]

    with patch.object(deluge_mod.config, "DELUGE_URL", DELUGE_URL), \
         patch.object(deluge_mod.config, "DELUGE_PASSWORD", DELUGE_PW), \
         patch.object(deluge_mod.config, "API_SECRET_TOKEN", ""), \
         patch.object(deluge_mod.socket, "getaddrinfo", side_effect=fake_dns):
        yield


# ===========================================================================
# Lote vacío -> error seguro; nada se envía
# ===========================================================================

@pytest.mark.parametrize("payload", [
    {},                              # sin items
    {"items": []},                   # lista vacía
    {"items": None},                 # null
    {"items": "magnet:?xt=urn:btih:" + "a" * 40},  # no es lista
    {"items": {}},                   # no es lista
    [],                              # cuerpo no es objeto
    None,                            # sin cuerpo JSON
])
def test_lote_vacio_error_seguro(client, deluge_env, payload):
    with patch.object(deluge_mod.requests, "Session") as mock_session:
        if payload is None:
            resp = client.post("/api/deluge/add-batch", data="", content_type="application/json")
        else:
            resp = _post(client, payload)
    assert resp.status_code == 400
    body = resp.get_json()
    assert "error" in body
    # lote vacío NO es éxito
    assert body.get("ok") is not True
    # no se toca Deluge en absoluto
    mock_session.assert_not_called()


def test_supera_maximo_de_items_sin_llamar_servicios(client, deluge_env, monkeypatch):
    monkeypatch.setattr(deluge_mod, "MAX_BATCH_ITEMS", 2)
    with patch.object(deluge_mod.requests, "Session") as session, \
         patch.object(deluge_mod.requests, "get") as download:
        response = _post(client, {"items": [{"magnet": MAGNET_A}] * 3})
    assert response.status_code == 400
    assert "máximo permitido" in response.get_json()["error"]
    session.assert_not_called()
    download.assert_not_called()


def test_supera_maximo_de_descargas_sin_descargar_ni_enviar(
    client, deluge_env, monkeypatch
):
    monkeypatch.setattr(deluge_mod, "MAX_BATCH_TORRENT_DOWNLOADS", 2)
    urls = [{"magnet": f"https://prowlarr.example/{i}.torrent"} for i in range(3)]
    with patch.object(deluge_mod.requests, "Session") as session, \
         patch.object(deluge_mod.requests, "get") as download:
        response = _post(client, {"items": urls})
    assert response.status_code == 400
    session.assert_not_called()
    download.assert_not_called()


def test_campos_largos_se_rechazan_y_el_lote_continua(
    client, deluge_env, monkeypatch
):
    monkeypatch.setattr(deluge_mod, "MAX_TITLE_LENGTH", 5)
    s = _session(adds=[_add_ok()])
    with patch.object(deluge_mod.requests, "Session", return_value=s):
        response = _post(client, {"items": [
            {"magnet": MAGNET_A, "titulo": "titulo demasiado largo"},
            {"magnet": MAGNET_B, "titulo": "ok"},
        ]})
    body = response.get_json()
    assert response.status_code == 200
    assert [item["resultado"] for item in body["resultados"]] == [
    "rechazado",
    "enviado",
    ]
    assert body["resultados"][0]["titulo"] is None
    assert body["resultados"][0]["magnet"] is None


def test_deadline_total_agotado_no_envia_items_restantes(
    client, deluge_env, monkeypatch
):
    now = [0.0]
    monkeypatch.setattr(deluge_mod, "BATCH_TOTAL_TIMEOUT_SECONDS", 1)
    monkeypatch.setattr(deluge_mod.time, "monotonic", lambda: now[0])

    s = MagicMock()

    def post(_url, json, timeout):
        if json["method"] == "auth.login":
            now[0] = 2.0
            return _ok_login()
        raise AssertionError("El deadline vencido debe impedir envíos")

    s.post.side_effect = post
    with patch.object(deluge_mod.requests, "Session", return_value=s):
        response = _post(
            client,
            {"items": [{"magnet": MAGNET_A}, {"magnet": MAGNET_B}]},
        )
    body = response.get_json()
    assert response.status_code == 200
    assert body["ok"] is False
    assert body["estado"] == "error"
    assert [item["resultado"] for item in body["resultados"]] == ["error", "error"]
    assert all(
        "límite total de tiempo" in item["detalle"] for item in body["resultados"]
    )
    assert not _sent_adds(s)


def test_lote_vacio_auth_requerida_primero(client, deluge_env):
    """Sin autorización se devuelve 403 (no se revela validación de lote)."""
    with patch.object(deluge_mod.config, "API_SECRET_TOKEN", "secreto"), \
         patch.object(deluge_mod.requests, "Session") as mock_session:
        resp = _post(client, {"items": []})
    assert resp.status_code == 403
    mock_session.assert_not_called()


# ===========================================================================
# Protección: _is_authorized (API_SECRET_TOKEN + token por sesión)
# ===========================================================================

def test_sin_api_secret_token_no_exige_token(client, deluge_env):
    s = _session(adds=[_add_ok()])
    with patch.object(deluge_mod.requests, "Session", return_value=s):
        resp = _post(client, {"items": [{"magnet": MAGNET_A}]})
    assert resp.status_code == 200


def test_con_api_secret_token_requiere_autorizacion(client, deluge_env):
    s = _session(adds=[_add_ok()])
    with patch.object(deluge_mod.config, "API_SECRET_TOKEN", "secreto-servidor"), \
         patch.object(deluge_mod.requests, "Session", return_value=s) as mock_session:
        # sin token -> 403, no se toca Deluge, no se valida el lote
        assert _post(client, {"items": [{"magnet": MAGNET_A}]}).status_code == 403
        mock_session.assert_not_called()
        # token malo -> 403
        assert _post(client, {"items": [{"magnet": MAGNET_A}]},
                     headers={"X-Api-Token": "malo"}).status_code == 403
        # secreto estático por X-Api-Token -> 200
        assert _post(client, {"items": [{"magnet": MAGNET_A}]},
                     headers={"X-Api-Token": "secreto-servidor"}).status_code == 200
        # secreto estático por Bearer -> 200
        assert _post(client, {"items": [{"magnet": MAGNET_A}]},
                     headers={"Authorization": "Bearer secreto-servidor"}).status_code == 200
    # no se filtra el secreto en la respuesta
    resp = _post(client, {"items": [{"magnet": MAGNET_A}]})
    assert "secreto-servidor" not in resp.get_data(as_text=True)


def test_token_por_sesion_valido_autoriza(client, deluge_env):
    """Token aleatorio por sesión (el mismo `_is_authorized`, vía app.py)."""
    s = _session(adds=[_add_ok()])
    with patch.object(deluge_mod.config, "API_SECRET_TOKEN", "secreto-servidor"), \
         patch.object(deluge_mod.requests, "Session", return_value=s):
        with client.session_transaction() as sess:
            sess["api_token"] = "token-de-sesion-aleatorio"
            sess["api_authenticated"] = True
        resp = _post(client, {"items": [{"magnet": MAGNET_A}]},
                     headers={"X-Api-Token": "token-de-sesion-aleatorio"})
    assert resp.status_code == 200
    assert resp.get_json()["ok"] is True


def test_usa_is_authorized_de_routes_deluge(client, deluge_env):
    """El endpoint reutiliza exactamente `_is_authorized` de routes/deluge.py."""
    s = _session(adds=[_add_ok()])
    with patch.object(deluge_mod, "_is_authorized", return_value=False) as mock_auth, \
         patch.object(deluge_mod.requests, "Session", return_value=s):
        resp = _post(client, {"items": [{"magnet": MAGNET_A}]})
    assert resp.status_code == 403
    mock_auth.assert_called_once()
    s.post.assert_not_called()


def test_credenciales_deluge_ausentes_error_seguro(client):
    with patch.object(deluge_mod.config, "DELUGE_URL", ""), \
         patch.object(deluge_mod.config, "DELUGE_PASSWORD", ""), \
         patch.object(deluge_mod.config, "API_SECRET_TOKEN", ""), \
         patch.object(deluge_mod.requests, "Session") as mock_session:
        resp = _post(client, {"items": [{"magnet": MAGNET_A}]})
    assert resp.status_code == 500
    mock_session.assert_not_called()


# ===========================================================================
# Resultado individual por torrent
# ===========================================================================

def test_resultado_individual_por_torrent(client, deluge_env):
    s = _session(adds=[_add_ok()])
    with patch.object(deluge_mod.requests, "Session", return_value=s):
        resp = _post(client, {"items": [{"magnet": MAGNET_A, "titulo": "Película A"}]})
    body = resp.get_json()
    assert resp.status_code == 200
    assert body["ok"] is True
    assert body["total"] == 1 and body["recibidos"] == 1
    assert len(body["resultados"]) == 1
    r = body["resultados"][0]
    assert r["resultado"] == "enviado"
    assert r["titulo"] == "Película A"
    assert r["magnet"] == MAGNET_A
    assert r["indice"] == 0
    assert r["detalle"]
    assert body["resumen"]["enviado"] == 1
    # mismos métodos JSON-RPC existentes
    add = _sent_adds(s)
    assert len(add) == 1
    assert add[0].kwargs["json"]["method"] == "core.add_torrent_magnet"
    assert add[0].kwargs["json"]["params"][0] == MAGNET_A


def test_token_de_visitante_no_autoriza_api_sensible(client, deluge_env):
    with patch.object(deluge_mod.config, "API_SECRET_TOKEN", "secreto-servidor"), \
         patch.object(deluge_mod.requests, "Session") as mock_session, \
         patch("routes.diagnostics.collect_status") as mock_status:
        with client.session_transaction() as sess:
            sess["api_token"] = "token-de-visitante"
        headers = {"X-Api-Token": "token-de-visitante"}
        assert client.post(
            "/api/deluge/add", json={"magnet": MAGNET_A}, headers=headers
        ).status_code == 403
        assert _post(
            client, {"items": [{"magnet": MAGNET_A}]}, headers=headers
        ).status_code == 403
        assert client.get("/api/internal/status", headers=headers).status_code == 403
    mock_session.assert_not_called()
    mock_status.assert_not_called()


def test_una_sola_sesion_y_un_login_para_todo_el_lote(client, deluge_env):
    s = _session(adds=[_add_ok(), _add_ok(), _add_ok()])
    with patch.object(deluge_mod.requests, "Session", return_value=s) as mock_session:
        resp = _post(client, {"items": [
            {"magnet": MAGNET_A}, {"magnet": MAGNET_B}, {"magnet": MAGNET_C},
        ]})
    assert resp.status_code == 200
    mock_session.assert_called_once()
    logins = [c for c in s.post.call_args_list if c.kwargs.get("json", {}).get("method") == "auth.login"]
    assert len(logins) == 1
    assert len(_sent_adds(s)) == 3
    s.close.assert_called_once()


# ===========================================================================
# Duplicados por magnet o infohash: no contados, no enviados dos veces
# ===========================================================================

def test_duplicado_magnet_identico_no_se_cuenta_ni_envia(client, deluge_env):
    s = _session(adds=[_add_ok()])
    with patch.object(deluge_mod.requests, "Session", return_value=s):
        resp = _post(client, {"items": [
            {"magnet": MAGNET_A, "titulo": "original"},
            {"magnet": MAGNET_A, "titulo": "copia"},
            {"magnet": MAGNET_A + "&extra=1", "titulo": "copia con extra"},  # mismo infohash
        ]})
    body = resp.get_json()
    assert resp.status_code == 200
    # un solo envío real a Deluge
    assert len(_sent_adds(s)) == 1
    # resultados individuales: 1 enviado + 2 duplicado
    res = body["resultados"]
    assert [r["resultado"] for r in res] == ["enviado", "duplicado", "duplicado"]
    assert res[0]["titulo"] == "original"
    # no se cuentan los duplicados
    assert body["total"] == 1
    assert body["duplicados"] == 2
    assert body["resumen"]["duplicado"] == 2
    assert body["resumen"]["enviado"] == 1
    assert body["resumen"]["total"] == 1
    assert body["recibidos"] == 3
    # `ok` no se ve afectado por duplicados legítimos
    assert body["ok"] is True


def test_duplicado_mismo_infohash_distinto_magnet(client, deluge_env):
    """Dos magnets distintos con el mismo infohash son el mismo torrent."""
    s = _session(adds=[_add_ok()])
    with patch.object(deluge_mod.requests, "Session", return_value=s):
        resp = _post(client, {"items": [
            {"magnet": MAGNET_A},        # urn:btih:aaaa...&dn=...
            {"magnet": MAGNET_A_OTRO},   # mismo btih, distinto dn/tr
        ]})
    body = resp.get_json()
    assert len(_sent_adds(s)) == 1
    assert [r["resultado"] for r in body["resultados"]] == ["enviado", "duplicado"]
    assert body["duplicados"] == 1


def test_duplicado_infohash_base32_y_hex(client, deluge_env):
    """Mismo infohash en base32 y en hex se deduplica (no se envía dos veces)."""
    magnet_hex = "magnet:?xt=urn:btih:" + INFOHASH_HEX_A
    magnet_b32 = "magnet:?xt=urn:btih:" + BASE32_A
    s = _session(adds=[_add_ok()])
    with patch.object(deluge_mod.requests, "Session", return_value=s):
        resp = _post(client, {"items": [{"magnet": magnet_hex}, {"magnet": magnet_b32}]})
    body = resp.get_json()
    assert len(_sent_adds(s)) == 1
    assert [r["resultado"] for r in body["resultados"]] == ["enviado", "duplicado"]


def test_clave_dedupe_infohash_prioridad():
    k_hex = deluge_mod._clave_dedupe("magnet:?xt=urn:btih:" + "a" * 40 + "&dn=x")
    k_otro = deluge_mod._clave_dedupe("magnet:?xt=urn:btih:" + "a" * 40 + "&dn=y")
    assert k_hex == k_otro == ("infohash", "a" * 40)
    assert deluge_mod._clave_dedupe("magnet:?xt=urn:btih:" + BASE32_A) == ("infohash", "a" * 40)
    # sin infohash -> magnet normalizado
    assert deluge_mod._clave_dedupe("MAGNET:?dn=x") == ("magnet", "magnet:?dn=x")
    # http(s) -> url normalizada
    assert deluge_mod._clave_dedupe("HTTP://Example.com/x.torrent") == ("url", "http://example.com/x.torrent")


def test_duplicado_url_torrent_identica(client, deluge_env):
    s = _session(adds=[_add_ok()])
    t = _mock_response(content=b"d8:announce4:test4:infod4:name4:teste")
    with patch.object(deluge_mod.requests, "Session", return_value=s), \
         patch.object(deluge_mod, "_is_safe_remote_url", return_value=True), \
         patch.object(deluge_mod.requests, "get", return_value=t):
        resp = _post(client, {"items": [
            {"magnet": "http://prowlarr:9696/api/download/123"},
            {"magnet": "http://prowlarr:9696/api/download/123"},
        ]})
    body = resp.get_json()
    assert len(_sent_adds(s)) == 1
    assert [r["resultado"] for r in body["resultados"]] == ["enviado", "duplicado"]


# ===========================================================================
# Fallos parciales NO hacen parecer exitoso todo el lote
# ===========================================================================

def test_fallo_parcial_no_es_exito_total(client, deluge_env):
    """Un item enviado + uno rechazado + uno con error del servicio."""
    s = _session(adds=[
        _add_ok(),                                        # A -> enviado
        _mock_response(json_data={"error": "boom"}),      # C -> error del servicio
    ])
    with patch.object(deluge_mod.requests, "Session", return_value=s):
        resp = _post(client, {"items": [
            {"magnet": MAGNET_A},
            {"magnet": "no-es-un-magnet-ni-url"},         # B -> rechazado validación
            {"magnet": MAGNET_C},
        ]})
    body = resp.get_json()
    assert resp.status_code == 200
    assert body["ok"] is False
    assert body["estado"] != "ok"
    assert body["estado"] == "parcial"
    res = {r["indice"]: r["resultado"] for r in body["resultados"]}
    assert res == {0: "enviado", 1: "rechazado", 2: "error"}
    r = body["resumen"]
    assert r["enviado"] == 1 and r["rechazado"] == 1 and r["error"] == 1
    assert body["mensaje"]  # no se dice éxito total
    assert "éxito total" in body["mensaje"] or "fallos" in body["mensaje"].lower()


def test_un_error_no_detiene_el_resto_del_lote(client, deluge_env):
    """Un fallo del servicio en un item no impide enviar los demás."""
    s = _session(adds=[
        _mock_response(json_data={"error": "Torrent ya existe"}),  # A -> error
        _add_ok(),                                                 # B -> enviado
    ])
    with patch.object(deluge_mod.requests, "Session", return_value=s):
        resp = _post(client, {"items": [{"magnet": MAGNET_A}, {"magnet": MAGNET_B}]})
    body = resp.get_json()
    assert body["ok"] is False
    assert [r["resultado"] for r in body["resultados"]] == ["error", "enviado"]
    assert body["resumen"]["enviado"] == 1 and body["resumen"]["error"] == 1


def test_error_conexion_en_un_item_no_tumba_lote(client, deluge_env):
    s = MagicMock()
    s.post.side_effect = [
        _ok_login(),
        requests.exceptions.ConnectionError("x"),  # A falla
        _add_ok(),                                 # B ok
    ]
    with patch.object(deluge_mod.requests, "Session", return_value=s):
        resp = _post(client, {"items": [{"magnet": MAGNET_A}, {"magnet": MAGNET_B}]})
    body = resp.get_json()
    assert resp.status_code == 200
    assert [r["resultado"] for r in body["resultados"]] == ["error", "enviado"]
    assert body["ok"] is False


def test_todo_rechazado_no_es_exito(client, deluge_env):
    s = _session()
    with patch.object(deluge_mod.requests, "Session", return_value=s) as mock_session:
        resp = _post(client, {"items": [{"magnet": "x"}, {"magnet": ""}, {"magnet": 123}]})
    body = resp.get_json()
    assert resp.status_code == 200
    assert body["ok"] is False
    assert body["estado"] == "error"
    assert body["resumen"]["rechazado"] == 3
    assert body["resumen"]["enviado"] == 0
    # no hay nada válido: no se abre sesión Deluge
    mock_session.assert_not_called()


def test_login_falla_ningun_item_enviado(client, deluge_env):
    s = MagicMock()
    s.post.return_value = _mock_response(json_data={"result": False})
    with patch.object(deluge_mod.requests, "Session", return_value=s):
        resp = _post(client, {"items": [{"magnet": MAGNET_A}, {"magnet": MAGNET_B}]})
    body = resp.get_json()
    assert body["ok"] is False
    assert [r["resultado"] for r in body["resultados"]] == ["error", "error"]
    assert len(_sent_adds(s)) == 0


def test_no_se_devuelve_str_excepcion_cruda(client, deluge_env):
    s = MagicMock()
    s.post.side_effect = Exception("fallo con PASSWORD=secreto-123 http://interno:8112")
    with patch.object(deluge_mod.requests, "Session", return_value=s):
        resp = _post(client, {"items": [{"magnet": MAGNET_A}]})
    txt = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert resp.get_json()["ok"] is False
    assert "secreto-123" not in txt
    assert "interno:8112" not in txt


# ===========================================================================
# Conserva validaciones SSRF / magnet / .torrent; nada se envía sin validar
# ===========================================================================

def test_esquema_no_valido_rechazado_no_toca_red(client, deluge_env):
    s = _session()
    with patch.object(deluge_mod.requests, "Session", return_value=s), \
         patch.object(deluge_mod.requests, "get") as mock_get:
        resp = _post(client, {"items": [
            {"magnet": "ftp://example.com/x.torrent"},
            {"magnet": "javascript:alert(1)"},
            {"magnet": "file:///etc/passwd"},
            {"magnet": "no-tiene-esquema"},
            {"magnet": "magnet sin dos puntos"},
        ]})
    body = resp.get_json()
    assert all(r["resultado"] == "rechazado" for r in body["resultados"])
    mock_get.assert_not_called()           # no se descarga nada
    s.post.assert_not_called()             # no se toca Deluge


def test_magnet_obligatorio_no_vacio(client, deluge_env):
    s = _session()
    with patch.object(deluge_mod.requests, "Session", return_value=s):
        resp = _post(client, {"items": [{"magnet": ""}, {"magnet": "   "}, {}, {"titulo": "x"}]})
    body = resp.get_json()
    assert all(r["resultado"] == "rechazado" for r in body["resultados"])
    s.post.assert_not_called()


def test_item_invalido_rechazado_no_rompe_lote(client, deluge_env):
    s = _session(adds=[_add_ok()])
    with patch.object(deluge_mod.requests, "Session", return_value=s):
        resp = _post(client, {"items": [
            None, 42, "magnet:?xt=urn:btih:" + "a" * 40, "string-suelta-invalida",
        ]})
    body = resp.get_json()
    res = [r["resultado"] for r in body["resultados"]]
    assert res[0] == "rechazado" and res[1] == "rechazado"
    assert res[2] == "enviado"           # cadena magnet directa aceptada
    assert res[3] == "rechazado"
    assert body["ok"] is False


def test_ssrf_rechazado_nada_se_envia(client, deluge_env):
    """URL que apunta a metadatos internos muere antes de tocar la red/Deluge."""
    s = _session()
    with patch.object(deluge_mod.requests, "Session", return_value=s), \
         patch.object(deluge_mod.requests, "get") as mock_get:
        resp = _post(client, {"items": [
            {"magnet": "http://169.254.169.254/latest/meta-data/"},
        ]})
    body = resp.get_json()
    assert body["resultados"][0]["resultado"] == "rechazado"
    response_text = resp.get_data(as_text=True)
    assert "169.254.169.254" not in response_text
    assert "http://" not in response_text
    mock_get.assert_not_called()           # no se descarga el destino bloqueado
    s.post.assert_not_called()             # no se envía nada a Deluge
    s.post.assert_not_called()


def test_ssrf_rechazado_no_envia_item_valido_hermano_no_se_mezcla(client, deluge_env):
    """Un item SSRF rechazado no afecta al item válido; el válido sí se envía."""
    s = _session(adds=[_add_ok()])
    with patch.object(deluge_mod.requests, "Session", return_value=s), \
         patch.object(deluge_mod.requests, "get") as mock_get:
        resp = _post(client, {"items": [
            {"magnet": "http://169.254.169.254/latest/meta-data/"},
            {"magnet": MAGNET_B},
        ]})
    body = resp.get_json()
    assert [r["resultado"] for r in body["resultados"]] == ["rechazado", "enviado"]
    # el único `requests.get` real no se llama para el host bloqueado
    mock_get.assert_not_called()
    assert len(_sent_adds(s)) == 1


def test_torrent_invalido_rechazado_nada_se_envia(client, deluge_env):
    """URL HTTP que NO devuelve un `.torrent` bencode válido -> rechazado."""
    s = _session()
    t = _mock_response(content=b"<html>no es torrent</html>")
    with patch.object(deluge_mod.requests, "Session", return_value=s), \
         patch.object(deluge_mod, "_is_safe_remote_url", return_value=True), \
         patch.object(deluge_mod.requests, "get", return_value=t):
        resp = _post(client, {"items": [{"magnet": "http://prowlarr:9696/api/download/123"}]})
    body = resp.get_json()
    assert body["resultados"][0]["resultado"] == "rechazado"
    assert len(_sent_adds(s)) == 0


def test_torrent_valido_usa_add_torrent_file(client, deluge_env):
    """`.torrent` validado se envía con `core.add_torrent_file` (como el endpoint único)."""
    s = _session(adds=[_add_ok()])
    t = _mock_response(content=b"d8:announce4:test4:infod4:name4:teste")
    with patch.object(deluge_mod.requests, "Session", return_value=s), \
         patch.object(deluge_mod, "_is_safe_remote_url", return_value=True), \
         patch.object(deluge_mod.requests, "get", return_value=t):
        resp = _post(client, {"items": [{"magnet": "http://prowlarr:9696/api/download/123"}]})
    body = resp.get_json()
    assert body["ok"] is True
    add = _sent_adds(s)
    assert len(add) == 1
    assert add[0].kwargs["json"]["method"] == "core.add_torrent_file"


def test_redireccion_302_a_magnet_se_valida_y_envia(client, deluge_env):
    """Una URL HTTP(S) que redirige a magnet: pasa la validación y se envía como magnet."""
    s = _session(adds=[_add_ok()])
    t = MagicMock(); t.status_code = 302; t.headers = {"Location": MAGNET_B}
    with patch.object(deluge_mod.requests, "Session", return_value=s), \
         patch.object(deluge_mod, "_is_safe_remote_url", return_value=True), \
         patch.object(deluge_mod.requests, "get", return_value=t):
        resp = _post(client, {"items": [{"magnet": "http://prowlarr:9696/api/download/123"}]})
    body = resp.get_json()
    assert body["ok"] is True
    add = _sent_adds(s)
    assert add[0].kwargs["json"]["method"] == "core.add_torrent_magnet"
    assert add[0].kwargs["json"]["params"][0] == MAGNET_B


def test_magnet_no_http_no_se_envia_a_deluge_si_falla_validacion(client, deluge_env):
    """Nada se envía a Deluge sin pasar `_download_torrent`/validación de magnet."""
    s = _session()
    with patch.object(deluge_mod.requests, "Session", return_value=s), \
         patch.object(deluge_mod, "_download_torrent", side_effect=deluge_mod.TorrentDownloadError("no", 400)) as mock_dl:
        resp = _post(client, {"items": [{"magnet": "http://prowlarr:9696/api/download/123"}]})
    assert resp.get_json()["resultados"][0]["resultado"] == "rechazado"
    mock_dl.assert_called_once()
    assert len(_sent_adds(s)) == 0


# ===========================================================================
# Separación de lotes por obra o temporada cuando corresponda
# ===========================================================================

def test_lotes_separados_por_obra_y_temporada(client, deluge_env):
    items = [
        {"magnet": MAGNET_A, "grupo_key": "pelicula_a", "obra": "Película A", "temporada": None},
        {"magnet": MAGNET_B, "grupo_key": "serie_x", "obra": "Serie X", "temporada": 1, "es_temporada_completa": False},
        {"magnet": MAGNET_C, "grupo_key": "serie_x", "obra": "Serie X", "temporada": 1, "es_temporada_completa": False},
    ]
    s = _session(adds=[_add_ok(), _add_ok(), _add_ok()])
    with patch.object(deluge_mod.requests, "Session", return_value=s):
        resp = _post(client, {"items": items})
    body = resp.get_json()
    lotes = body["lotes"]
    assert len(lotes) == 2  # Película A separada de Serie X temporada 1
    serie = [l for l in lotes if l["obra"] == "Serie X"][0]
    peli = [l for l in lotes if l["obra"] == "Película A"][0]
    assert serie["temporada"] == 1 and serie["total"] == 2
    assert peli["total"] == 1
    # los índices originales se preservan; no se mezclan obras
    assert sorted(serie["resultados"]) == [1, 2]


def test_lotes_separados_temporada_completa_vs_episodio(client, deluge_env):
    items = [
        {"magnet": MAGNET_A, "grupo_key": "serie_x", "obra": "Serie X", "temporada": 1, "es_temporada_completa": True},
        {"magnet": MAGNET_B, "grupo_key": "serie_x", "obra": "Serie X", "temporada": 1, "es_temporada_completa": False},
    ]
    s = _session(adds=[_add_ok(), _add_ok()])
    with patch.object(deluge_mod.requests, "Session", return_value=s):
        resp = _post(client, {"items": items})
    lotes = resp.get_json()["lotes"]
    assert len(lotes) == 2  # temporada completa separada de episodio/release
    assert sorted(l["es_temporada_completa"] for l in lotes) == [False, True]


def test_duplicado_en_otro_lote_sigue_dedupeado_global(client, deluge_env):
    """Aunque separa por obra/temporada, un duplicado global no se envía dos veces."""
    items = [
        {"magnet": MAGNET_A, "obra": "A", "temporada": None},
        {"magnet": MAGNET_A, "obra": "B", "temporada": 2},  # mismo magnet/infohash
    ]
    s = _session(adds=[_add_ok()])
    with patch.object(deluge_mod.requests, "Session", return_value=s):
        resp = _post(client, {"items": items})
    body = resp.get_json()
    assert len(_sent_adds(s)) == 1
    assert body["duplicados"] == 1


# ===========================================================================
# No se rompe el endpoint existente /api/deluge/add (Fase previa intacta)
# ===========================================================================

def test_endpoint_unico_sigue_existiendo(client, deluge_env):
    s = MagicMock()
    s.post.side_effect = [_ok_login(), _add_ok()]
    with patch.object(deluge_mod.requests, "Session", return_value=s):
        resp = client.post("/api/deluge/add", json={"magnet": MAGNET_A})
    assert resp.status_code == 200
    assert resp.get_json()["message"] == "Añadido exitosamente a Deluge."



# ===========================================================================
# `.torrent` validado: infohash real también deduplica (no solo la URL)
# ===========================================================================

def test_torrent_y_magnet_mismo_infohash_dedup(client, deluge_env):
    """`.torrent` (infohash real SHA-1) + magnet con el mismo infohash -> un solo envío."""
    import hashlib
    info = b"d4:name4:teste"
    ih = hashlib.sha1(info).hexdigest()
    torrent_bytes = b"d8:announce4:test4:info" + info + b"e"
    s = _session(adds=[_add_ok()])
    t = _mock_response(content=torrent_bytes)
    with patch.object(deluge_mod.requests, "Session", return_value=s), \
         patch.object(deluge_mod, "_is_safe_remote_url", return_value=True), \
         patch.object(deluge_mod.requests, "get", return_value=t):
        resp = _post(client, {"items": [
            {"magnet": "http://prowlarr:9696/api/download/123"},
            {"magnet": "magnet:?xt=urn:btih:" + ih},
        ]})
    body = resp.get_json()
    assert len(_sent_adds(s)) == 1
    assert body["duplicados"] == 1
    assert body["total"] == 1


def test_infohash_torrent_extrae_sha1_info():
    info = b"d4:name4:teste"
    torrent_bytes = b"d8:announce4:test4:info" + info + b"e"
    import hashlib
    assert deluge_mod._infohash_torrent(torrent_bytes) == hashlib.sha1(info).hexdigest()
    assert deluge_mod._infohash_torrent(b"no es torrent") is None
    assert deluge_mod._infohash_torrent(b"") is None


# ===========================================================================
# Campos de agrupación/título no-string: rechazo seguro ANTES de la Fase B
# ===========================================================================

@pytest.mark.parametrize("campo", ["grupo_key", "obra", "titulo", "title"])
@pytest.mark.parametrize("valor", [["x"], {"a": 1}, 123])
def test_campo_texto_no_string_se_rechaza_sin_tocar_deluge(
    client, deluge_env, campo, valor
):
    """Un list/dict/int en grupo_key/obra/titulo no debe llegar a Deluge ni red."""
    with patch.object(deluge_mod.requests, "Session") as mock_session, \
         patch.object(deluge_mod.requests, "get") as download:
        resp = _post(client, {"items": [{"magnet": MAGNET_A, campo: valor}]})
    body = resp.get_json()
    assert resp.status_code == 200
    assert body["resultados"][0]["resultado"] == "rechazado"
    assert body["resultados"][0]["magnet"] is None
    assert body["ok"] is False
    # El item inválido nunca se envía: no se abre sesión ni se descarga nada.
    mock_session.assert_not_called()
    download.assert_not_called()


def test_grupo_key_lista_rechazado_no_rompe_respuesta(client, deluge_env):
    """El bug original: grupo_key no hashable producía 500 al agrupar lotes."""
    with patch.object(deluge_mod.requests, "Session") as mock_session:
        resp = _post(client, {"items": [{"magnet": MAGNET_A, "grupo_key": ["x"]}]})
    # Ya no hay 500: se informa el rechazo individual y la agrupación no falla.
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["resultados"][0]["resultado"] == "rechazado"
    assert body["resumen"]["rechazado"] == 1
    assert isinstance(body["lotes"], list)
    mock_session.assert_not_called()


def test_item_tipo_invalido_no_impide_enviar_hermano_valido(client, deluge_env):
    """Un rechazo por tipo no bloquea al resto del lote ni lo cuenta como envío."""
    s = _session(adds=[_add_ok()])
    with patch.object(deluge_mod.requests, "Session", return_value=s):
        resp = _post(client, {"items": [
            {"magnet": MAGNET_A, "grupo_key": ["x"]},
            {"magnet": MAGNET_B, "grupo_key": "ok"},
        ]})
    body = resp.get_json()
    assert [r["resultado"] for r in body["resultados"]] == ["rechazado", "enviado"]
    assert len(_sent_adds(s)) == 1
    assert _sent_adds(s)[0].kwargs["json"]["params"][0] == MAGNET_B


def test_clave_lote_y_agrupar_no_lanzan_con_valores_no_string():
    """_clave_lote/_agrupar_lotes son robustos aunque se cuele un valor no-string."""
    clave = deluge_mod._clave_lote({
        "grupo_key": ["x"],
        "obra": {"a": 1},
        "temporada": [1],
        "es_temporada_completa": True,
    })
    assert isinstance(clave, tuple)
    hash(clave)  # hashable: no debe lanzar "unhashable type"

    resultados = [
        {
            "indice": 0, "grupo_key": ["x"], "obra": None, "temporada": None,
            "es_temporada_completa": False, "resultado": deluge_mod.BATCH_RECHAZADO,
        },
        {
            "indice": 1, "grupo_key": None, "obra": {"b": 2}, "temporada": [3],
            "es_temporada_completa": False, "resultado": deluge_mod.BATCH_ENVIADO,
        },
    ]
    lotes = deluge_mod._agrupar_lotes(resultados)
    assert isinstance(lotes, list) and len(lotes) == 2
    assert all(isinstance(l["resultados"], list) for l in lotes)
