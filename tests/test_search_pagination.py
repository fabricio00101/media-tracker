"""Fase 3: paginación real de Prowlarr — investigación verificada + paginación local.

Conclusión de la investigación (código local + documentación oficial de Prowlarr,
ver sección "Investigación" en plan.md / spec.md):

Prowlarr `GET /api/v1/search` acepta *sintácticamente* `limit`/`offset`
(serializadores `SearchResource` + `SearchController` del código oficial), pero
NO ofrece paginación upstream GLOBAL compatible con este flujo:

- `limit`/`offset` se pasan a CADA indexer por separado; la respuesta combinada
  NO se vuelve a paginar ni se recorta globalmente (`ReleaseSearchService`).
- `offset > 0` devuelve VACÍO para indexers sin soporte de paginación
  (`SupportsPagination=false`, valor por defecto; solo p.ej. Newznab lo activa).
- No hay `totalCount` ni metadatos de página en la respuesta (lista `ReleaseResource`).
- No se garantiza orden estable entre llamadas; nuestros filtros
  (tamaño/calidad/HDR/HEVC/SDR/idioma/bpp), deduplicación y orden se aplican
  LOCALMENTE después, por lo que paginar upstream paginaría un conjunto distinto.

DECISIÓN (rama "no confirmado", Fase 3 L103-106):
Se mantiene la paginación ACTUAL como paginación LOCAL. No se rompe nada,
no se simula paginación upstream, no se reducen resultados solicitados a
Prowlarr, `PROWLARR_SEARCH_LIMIT` se conserva (500; 0 = sin límite).

Semántica de `/api/search` (definida en código `routes/search.py` y docs):
- `page`: página 1-based de GRUPOS ya procesados; `per_page` (def. 16, máx. 50).
- `total_groups`: nº total de grupos tras filtrar+agrupar+ordenar, SIN paginar
  (constante entre páginas para la misma búsqueda/filtros; incluye todas las páginas).
- `total_torrents`: nº total de torrents tras filtrar/deduplicar en TODOS los
  grupos (no solo la página actual; constante entre páginas; 0 si no hay nada).
- `has_more`: `end < total_groups`, i.e. hay grupos después de la página actual
  (`end = page*per_page`); false en la última página, en página vacía/fuera de
  rango y cuando `total_groups == 0`. NO indica más datos upstream en Prowlarr.
- Páginas son rebanadas disjuntas `[start:end]`; sin duplicados entre páginas.
- Filtros combinados idénticos en todas las páginas (clave de caché sin `page`;
  upstream Prowlarr recibe SIEMPRE los mismos params, nunca `page`/`offset`).

Mocks/fixtures (Fase 3): respuestas PARCIALES de Prowlarr (elementos inválidos,
campos ausentes, envoltorio `Results`, metadatos de página upstream que se
ignoran, respuestas truncadas) y MÚLTIPLES PÁGINAS (dataset multipágina sobre
nuestra paginación local + mock upstream por páginas para demostrar que no se
usa). Pruebas: primera página, página intermedia, última página, sin resultados.
Fallan sin la paginación local intacta (verificado contra una copia temporal sin
el slicing; sin tocar el árbol de trabajo).

Nada de esto modifica Fase 1 (diagnóstico) ni Fase 2 (frontend/orden/filtros).
"""

from unittest.mock import MagicMock, patch

import pytest

import config
import routes.search as rs
from extensions import cache

PER_PAGE = 5
GB = 1024**3

# Campos de paginación que NO se piden upstream a Prowlarr (no se finge).
UPSTREAM_PAGE_KEYS = ("page", "offset", "pageNumber", "page_number")


# ---------------------------------------------------------------------------
# Mocks / fixtures simulando respuestas parciales y múltiples páginas
# ---------------------------------------------------------------------------

def _mock_tmdb(title, year=None, is_tv=False):
    """TMDB determinista por título (sin red); runtime fijo para estimación técnica."""
    return {
        "id": abs(hash(title)) % 100000,
        "title": title,
        "overview": "Overview",
        "poster_url": None,
        "year": year or "2023",
        "media_type": "tv" if is_tv else "movie",
        "runtime": 100,
    }


def _prowlarr_ok(payload):
    """Respuesta HTTP 200 de Prowlarr con cuerpo `payload` (lista o dict)."""
    res = MagicMock()
    res.status_code = 200
    res.json.return_value = payload
    res.raise_for_status.return_value = None
    return res


def _item(i, title=None, size=15 * GB, seeders=None, **extra):
    """Item crudo de Prowlarr (torrent). `extra` permite claves desconocidas."""
    item = {
        "title": title if title is not None else f"Pelicula{i}.2023.1080p.WEB-DL.x264",
        "size": size,
        "seeders": i if seeders is None else seeders,
        "indexer": "TestTracker",
        "magnetUrl": f"magnet:?xt=urn:btih:{i:040x}",
    }
    item.update(extra)
    return item


def _make_dataset(n):
    return [_item(i) for i in range(n)]


@pytest.fixture
def multi_page_prowlarr():
    """Fixture: Prowlarr con un dataset multipágina.

    Devuelve (items, factory) donde `factory` construye el mock de `requests.get`.
    El mock emula un Prowlarr que ELLA MISMA paginaría (`offset`/`limit` sobre
    su propia salida por indexer) — pero nuestra app NO debe enviar `offset`,
    así que siempre se recibe la página 1 upstream y se pagina localmente.
    """
    items = _make_dataset(23)

    def factory(calls):
        def capture(url, params=None, **kwargs):
            params = dict(params or {})
            calls.append(params)
            # Emular un upstream que pagina por sí mismo IF le llegara `offset`:
            offset = int(params.get("offset", 0) or 0)
            limit = params.get("limit")
            page = items[offset:]
            if isinstance(limit, int) and limit > 0:
                page = page[:limit]
            return _prowlarr_ok(page)

        return capture

    return items, factory


@pytest.fixture
def partial_prowlarr_response():
    """Fixture: respuesta PARCIAL de Prowlarr.

    Mezcla elementos válidos con parciales/inválidos: `None`, sin título, sin
    tamaño, sin seeders, sin magnet (usa `downloadUrl`), claves desconocidas, y
    metadatos de paginación upstream (`totalCount`, `offset`, `limit`, `hasMore`)
    que NUESTRA app debe ignorar. Truncada: menos elementos que el límite pedido.
    """
    return {
        "Results": [
            _item(0, title="Pelicula0.2023.1080p.WEB-DL.x264", seeders=9),
            None,                                   # elemento no-dict
            {"size": 15 * GB, "seeders": 3},        # sin título -> se descarta
            _item(1, title="Pelicula1.2023.1080p.WEB-DL.x264", size=None, seeders=None),  # parcial
            _item(2, title="Pelicula2.2023.1080p.WEB-DL.x264", seeders=4,
                  magnetUrl=None, downloadUrl="http://x/dl.torrent",   # sin magnet
                  unknownField="algo"),                                 # clave desconocida
            {"title": "", "size": 15 * GB},         # título vacío -> se descarta
        ],
        # Metadatos de paginación upstream que NO se deben usar (no confirmados):
        "totalCount": 9999,
        "total": 9999,
        "offset": 0,
        "limit": 500,
        "page": 1,
        "hasMore": True,
    }


def _page(client, page, per_page=PER_PAGE, extra=""):
    r = client.get(f"/api/search?query=Test&min_size_gb=1&page={page}&per_page={per_page}{extra}")
    assert r.status_code == 200, r.get_data(as_text=True)
    return r.get_json()


def _titles(payload):
    return [g["group_info"]["title"] for g in payload["results"]]


def _prowlarr_params_capture(calls, payload_items):
    """Devuelve un mock de requests.get que registra params y sirve `payload_items`."""
    def capture(url, params=None, **kwargs):
        calls.append(dict(params or {}))
        return _prowlarr_ok(payload_items)
    return capture


def _run(client, mock_get, path):
    """GET con Prowlarr + TMDB mockeados. `client` trae app con NullCache."""
    with patch.object(rs.config, "PROWLARR_API_KEY", "mock_key"), \
         patch("services.prowlarr_service.requests.get", side_effect=mock_get), \
         patch.object(rs, "get_tmdb_info", side_effect=_mock_tmdb):
        r = client.get(path)
    assert r.status_code == 200, r.get_data(as_text=True)
    return r.get_json()


# ---------------------------------------------------------------------------
# Primera página / página intermedia / última página / sin resultados
# (dataset multipágina + mocks; fallan sin la paginación local intacta)
# ---------------------------------------------------------------------------

class TestPaginas:
    PER = PER_PAGE

    def _run_pages(self, client, n, per_page, pages, extra="", calls=None):
        items = _make_dataset(n)
        calls = calls if calls is not None else []
        mock = _prowlarr_params_capture(calls, items)
        out = []
        for p in pages:
            out.append(_run(client, mock, f"/api/search?query=Test&min_size_gb=1&page={p}&per_page={per_page}{extra}"))
        return out, calls

    def test_primera_pagina(self, client):
        (d1,), _ = self._run_pages(client, 23, self.PER, [1])
        assert d1["page"] == 1
        assert d1["per_page"] == self.PER
        assert len(d1["results"]) == self.PER
        assert d1["total_groups"] == 23
        assert d1["total_torrents"] == 23
        assert d1["has_more"] is True
        # La primera página empieza por el grupo con más seeders (sort seeders_desc).
        assert _titles(d1)[0] == "Pelicula22"

    def test_pagina_intermedia(self, client):
        (d1, dmid, dlast, _), calls = self._run_pages(client, 23, self.PER, [1, 2, 3, 4])
        # Página intermedia: rebanada disjunta [per_page:2*per_page].
        assert dmid["page"] == 2
        assert len(dmid["results"]) == self.PER
        assert dmid["has_more"] is True
        assert dmid["total_groups"] == d1["total_groups"] == dlast["total_groups"] == 23
        assert dmid["total_torrents"] == d1["total_torrents"] == 23
        # Sin solapamiento con la página 1 ni con la 3.
        p1, p2, p3 = set(_titles(d1)), set(_titles(dmid)), set(_titles(dlast))
        assert p1.isdisjoint(p2) and p2.isdisjoint(p3) and p1.isdisjoint(p3)

    def test_ultima_pagina(self, client):
        # 13 elementos, per_page=5 -> última página (3) con 3 resultados, has_more False.
        (d1, _, d3), _ = self._run_pages(client, 13, self.PER, [1, 2, 3])
        assert d3["page"] == 3
        assert len(d3["results"]) == 13 - 2 * self.PER
        assert d3["has_more"] is False
        assert d3["total_groups"] == d1["total_groups"] == 13

    def test_ultima_pagina_completa(self, client):
        # 20 elementos, per_page=5 -> última página (4) completa, has_more False.
        (d4,), _ = self._run_pages(client, 20, self.PER, [4])
        assert len(d4["results"]) == self.PER
        assert d4["has_more"] is False
        assert d4["total_groups"] == 20

    def test_pagina_fuera_de_rango_vacia(self, client):
        # Más allá de la última página: vacía, has_more False, totales estables.
        (d1, dx), _ = self._run_pages(client, 20, self.PER, [1, 5])
        assert dx["results"] == []
        assert dx["has_more"] is False
        assert dx["total_groups"] == d1["total_groups"] == 20
        assert dx["total_torrents"] == d1["total_torrents"] == 20

    def test_sin_resultados(self, client):
        calls = []
        mock = _prowlarr_params_capture(calls, [])  # Prowlarr: lista vacía
        d = _run(client, mock, "/api/search?query=zzz&min_size_gb=1&page=1&per_page=5")
        assert d["results"] == []
        assert d["page"] == 1 and d["per_page"] == 5
        assert d["total_groups"] == 0
        assert d["total_torrents"] == 0
        assert d["has_more"] is False

    def test_sin_resultados_tras_filtros(self, client):
        # Prowlarr devuelve datos, pero los filtros combinados los eliminan todos.
        items = [_item(0, title="Pelicula.2023.720p.WEB-DL.x264")]
        calls = []
        mock = _prowlarr_params_capture(calls, items)
        d = _run(client, mock,
                 "/api/search?query=Test&min_size_gb=1&page=1&per_page=5&quality_tag=1080p&hdr=true&hevc=true")
        assert d["results"] == []
        assert d["total_groups"] == 0 and d["total_torrents"] == 0 and d["has_more"] is False

    def test_pagina_invalida_se_normaliza(self, client):
        # page=0/negativo/no-numérico -> 1; per_page máximo 50; no rompe.
        items = _make_dataset(3)
        mock = _prowlarr_params_capture([], items)
        d0 = _run(client, mock, "/api/search?query=Test&min_size_gb=1&page=0&per_page=999")
        assert d0["page"] == 1 and d0["per_page"] == 50
        dneg = _run(client, mock, "/api/search?query=Test&min_size_gb=1&page=-4&per_page=-2")
        assert dneg["page"] == 1 and dneg["per_page"] == 1
        dstr = _run(client, mock, "/api/search?query=Test&min_size_gb=1&page=abc&per_page=xyz")
        assert dstr["page"] == 1 and dstr["per_page"] == 16


# ---------------------------------------------------------------------------
# Conteos coherentes + sin duplicados entre páginas + filtros idénticos
# ---------------------------------------------------------------------------

def test_conteos_estables_entre_paginas_y_sin_duplicados(client):
    n = 17
    items = _make_dataset(n)
    calls = []
    mock = _prowlarr_params_capture(calls, items)
    pages = []
    for p in (1, 2, 3, 4, 5):
        pages.append(_run(client, mock, f"/api/search?query=Test&min_size_gb=1&page={p}&per_page=4"))
        cache.clear()  # forzar re-consulta upstream por página: params deben ser idénticos
    total_groups = pages[0]["total_groups"]
    total_torrents = pages[0]["total_torrents"]
    assert total_groups == n and total_torrents == n
    for d in pages:
        assert d["total_groups"] == total_groups
        assert d["total_torrents"] == total_torrents
    # has_more coherente por página
    assert [d["has_more"] for d in pages] == [True, True, True, True, False]
    # rebanadas disjuntas: sin duplicados entre páginas
    seen = [t for d in pages for t in _titles(d)]
    assert len(seen) == n and len(set(seen)) == n
    # `has_more=True` iff end < total_groups
    for d in pages:
        end = d["page"] * d["per_page"]
        assert d["has_more"] == (end < total_groups)


def test_filtros_combinados_iguales_en_todas_las_paginas(client):
    # Dataset con ruido: solo 12 cumplen TODOS los filtros combinados.
    match = [_item(i, title=f"Pelicula{i}.2023.1080p.WEB-DL.x265.HDR", seeders=100 + i) for i in range(12)]
    noise = [
        _item(100, title="Ruido.2023.1080p.WEB-DL.x264", seeders=9999),       # sin HDR/x265
        _item(101, title="Ruido.2023.1080p.WEB-DL.x265", seeders=9999),       # sin HDR
        _item(102, title="Ruido.2023.720p.WEB-DL.x265.HDR", seeders=9999),    # no 1080p
    ]
    calls = []
    mock = _prowlarr_params_capture(calls, match + noise)
    extra = ("&category=movies&quality_tag=1080p&hdr=true&hevc=true&sdr_only=false"
             "&min_size_gb=1&lang_filter=all&min_bpp=0&sort=seeders_desc")
    pages = []
    for p in (1, 2, 3):
        pages.append(_run(client, mock, f"/api/search?query=Test&page={p}&per_page=5{extra}"))
        cache.clear()  # forzar re-consulta upstream por página: params deben ser idénticos
    # Filtros aplicados antes de paginar; el ruido nunca aparece.
    assert all(d["total_groups"] == 12 for d in pages)
    assert all(d["total_torrents"] == 12 for d in pages)
    seen = [t for d in pages for t in _titles(d)]
    assert len(set(seen)) == 12 and not any(t.startswith("Ruido") for t in seen)
    # `categories` se envía upstream igual en todas las páginas; sin page/offset upstream.
    assert all(c.get("categories") == [2000] for c in calls)  # category=movies -> [2000]
    assert all("quality_tag" not in c and "hdr" not in c and "min_bpp" not in c for c in calls)
    assert all(not any(k in c for k in UPSTREAM_PAGE_KEYS) for c in calls)
    assert {c.get("limit") for c in calls} == {config.PROWLARR_SEARCH_LIMIT}
    # params idénticos en todas las llamadas (query + categorías + limit).
    assert len({json_key(c) for c in calls}) == 1


def test_orden_igual_entre_paginas(client):
    n = 14
    items = _make_dataset(n)
    mock = _prowlarr_params_capture([], items)
    pages = [
        _run(client, mock, f"/api/search?query=Test&min_size_gb=1&page={p}&per_page=4&sort=seeders_desc")
        for p in (1, 2, 3, 4)
    ]
    concatenated = [t for d in pages for t in _titles(d)]
    # Orden global por seeders desc: Pelicula13, Pelicula12, ..., Pelicula0.
    assert concatenated == [f"Pelicula{i}" for i in range(n - 1, -1, -1)]


# ---------------------------------------------------------------------------
# No se finge paginación upstream (Prowlarr no confirmado -> local)
# ---------------------------------------------------------------------------

def test_no_se_solicita_paginacion_upstream_a_prowlarr(client):
    calls = []
    items = _make_dataset(30)
    mock = _prowlarr_params_capture(calls, items)
    # varias páginas de NUESTRA API; upstream debe recibir SIEMPRE lo mismo.
    for p in (1, 2, 3):
        _run(client, mock, f"/api/search?query=Test&min_size_gb=1&page={p}&per_page=4")
        cache.clear()  # forzar re-consulta upstream en cada página
    assert len(calls) >= 3
    for c in calls:
        assert not any(k in c for k in UPSTREAM_PAGE_KEYS), c
        assert c["query"] == "Test" and c["type"] == "search"
        assert c.get("limit") == config.PROWLARR_SEARCH_LIMIT
    # params idénticos en todas las llamadas (query + categorías + limit).
    assert len({json_key(c) for c in calls}) == 1


def json_key(d):
    return tuple(sorted((k, repr(v)) for k, v in d.items()))


def test_no_se_envia_offset_upstream_en_pagina_intermedia(client):
    calls = []
    mock = _prowlarr_params_capture(calls, _make_dataset(30))
    _run(client, mock, "/api/search?query=Test&min_size_gb=1&page=2&per_page=4")
    _run(client, mock, "/api/search?query=Test&min_size_gb=1&page=3&per_page=4")
    for c in calls:
        assert "offset" not in c and "page" not in c


def test_prowlarr_search_limit_se_conserva(client, monkeypatch):
    calls = []
    mock = _prowlarr_params_capture(calls, [])
    # página cualquiera NO reduce ni cambia el límite solicitado a Prowlarr.
    monkeypatch.setattr(config, "PROWLARR_SEARCH_LIMIT", 123)
    _run(client, mock, "/api/search?query=Test&min_size_gb=1&page=7&per_page=3")
    assert calls[-1].get("limit") == 123
    # PROWLARR_SEARCH_LIMIT=0 -> no se envía `limit` (sin límite upstream),
    # y la paginación sigue siendo local.
    monkeypatch.setattr(config, "PROWLARR_SEARCH_LIMIT", 0)
    cache.clear()  # evitar cache-hit; forzar nueva consulta upstream
    _run(client, mock, "/api/search?query=Test&min_size_gb=1&page=2&per_page=3")
    assert "limit" not in calls[-1]
    assert not any(k in calls[-1] for k in UPSTREAM_PAGE_KEYS)


def test_upstream_multiples_paginas_no_se_usan(client, multi_page_prowlarr):
    """Mock upstream que pagina por sí mismo: sin `offset`, siempre página 1 upstream."""
    items, factory = multi_page_prowlarr
    calls = []
    mock = factory(calls)
    # Nuestra página 2 NO pide offset upstream; paginamos localmente.
    d2 = _run(client, mock, "/api/search?query=Test&min_size_gb=1&page=2&per_page=5")
    assert not any("offset" in c for c in calls)
    assert d2["total_groups"] == len(items)   # no confiamos en metadatos upstream
    assert d2["has_more"] is True


# ---------------------------------------------------------------------------
# Respuestas parciales de Prowlarr (mocks) — robustez, sin inventar datos
# ---------------------------------------------------------------------------

def test_respuesta_parcial_de_prowlarr(client, partial_prowlarr_response):
    calls = []
    def mock(url, params=None, **kwargs):
        calls.append(dict(params or {}))
        return _prowlarr_ok(partial_prowlarr_response)
    d = _run(client, mock, "/api/search?query=Test&min_size_gb=0&page=1&per_page=16")
    # Sin paginación upstream; metadatos de página upstream ignorados.
    assert not any(k in calls[0] for k in UPSTREAM_PAGE_KEYS)
    assert "totalCount" not in d and "total" not in d
    # totals reflejan lo REALMENTE procesado, no `totalCount=9999` del upstream.
    assert d["total_groups"] == d["total_torrents"] == len(d["results"])
    assert d["total_groups"] < 9999
    assert d["has_more"] is False
    # Elementos inválidos descartados; campos ausentes no inventados.
    assert all(g["group_info"]["title"] for g in d["results"])
    titles = {t["title"] for g in d["results"] for t in g["torrents"]}
    assert any(t.startswith("Pelicula1.") for t in titles)  # parcial conservado
    for g in d["results"]:
        for t in g["torrents"]:
            assert isinstance(t["seeders"], int)   # seeders ausente -> 0, no inventado
            assert "magnet" in t                    # clave presente; null si no hay
            assert t["size_gb"] >= 0


def test_respuesta_parcial_envoltorio_results_y_lista_truncada(client):
    # Prowlarr trunca (menos de lo pedido) y envuelve en `Results`.
    payload = {"Results": [_item(0), _item(1)], "totalCount": 100, "hasMore": True}
    mock = lambda url, params=None, **kwargs: _prowlarr_ok(payload)  # noqa: E731
    d = _run(client, mock, "/api/search?query=Test&min_size_gb=1&page=1&per_page=16")
    assert d["total_groups"] == 2 and d["total_torrents"] == 2   # no usa totalCount=100
    assert d["has_more"] is False                                # no usa hasMore upstream


def test_sin_duplicados_upstream_y_local(client):
    # Mismo torrent repetido (mismo infohash) en varios indexers + repetido en
    # páginas: la app deduplica; no se cuenta ni se muestra dos veces.
    base = _item(0, title="Pelicula.2023.1080p.WEB-DL.x264", seeders=10)
    dup_high = _item(1, title="Pelicula.2023.1080p.WEB-DL.x264", seeders=50,
                     magnetUrl=base["magnetUrl"], indexer="OtroTracker")
    items = [base, dup_high, base]
    mock = _prowlarr_params_capture([], items)
    d = _run(client, mock, "/api/search?query=Test&min_size_gb=1&page=1&per_page=16")
    assert d["total_torrents"] == 1 and d["total_groups"] == 1
    assert len(d["results"][0]["torrents"]) == 1
    assert d["results"][0]["torrents"][0]["seeders"] == 50  # gana más seeders


def test_definiciones_en_codigo():
    """La semántica de paginación está documentada en el código (routes/search.py)."""
    src = (rs.__file__ and open(rs.__file__, encoding="utf-8").read()) or ""
    for token in ("total_groups", "total_torrents", "has_more", "PROWLARR_SEARCH_LIMIT",
                  "page_results = final_results[start:end]", "sort_results(final_results, sort)"):
        assert token in src
