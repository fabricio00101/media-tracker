import base64
import hashlib
import hmac
import ipaddress
import logging
import re
import socket
import time
from urllib.parse import urljoin, urlparse

import requests
from flask import Blueprint, request, jsonify

from extensions import limiter
import config
from utils.dedupe import extract_infohash
from utils.security import redact_secrets

deluge_bp = Blueprint("deluge", __name__)

REDIRECT_STATUSES = {301, 302, 303, 307, 308}
MAX_REDIRECTS = 5
TORRENT_MAX_BYTES = config.TORRENT_MAX_BYTES
SAFE_REMOTE_URL_ERROR = "No se pudo validar o descargar la URL de origen."
MAX_BATCH_ITEMS = 100
MAX_BATCH_TORRENT_DOWNLOADS = 20
MAX_MAGNET_LENGTH = 4096
MAX_TITLE_LENGTH = 500
MAX_GRUPO_KEY_LENGTH = 500
MAX_OBRA_LENGTH = 500
MAX_TEMPORADA_LENGTH = 50
BATCH_TOTAL_TIMEOUT_SECONDS = 120


class TorrentDownloadError(Exception):
    """Falla controlada al descargar un .torrent (mensaje apto para el cliente)."""

    def __init__(self, message, status=502, service_error=False):
        super().__init__(message)
        self.message = message
        self.status = status
        self.service_error = service_error


def _json_error(message, status):
    """Respuesta JSON de error uniforme en español."""
    return jsonify({"error": message}), status


def _ip_is_blocked(ip_text):
    """True si la IP es un destino que nunca debe descargarse.

    Bloquea link-local (metadatos de cloud), no especificadas, multicast y
    reservadas, incluidos los equivalentes IPv4-mapeados en IPv6
    (::ffff:169.254.169.254). La política sobre rangos privados/loopback se
    documenta en config.py (SSRF_ALLOW_PRIVATE_TARGETS).
    """
    try:
        # Quita la zona IPv6 (fe80::1%eth0) antes de parsear
        addr = ipaddress.ip_address(str(ip_text).split("%")[0])
    except ValueError:
        return True

    # ::ffff:x.x.x.x debe evaluarse como la IPv4 subyacente
    mapped = getattr(addr, "ipv4_mapped", None)
    if mapped is not None:
        addr = mapped

    if addr.is_loopback:
        # En algunas versiones de Python ::1 también se marca como reservado.
        # Loopback se rige por la política de destinos privados configurada.
        return not config.SSRF_ALLOW_PRIVATE_TARGETS

    if (
        addr.is_link_local
        or addr.is_unspecified
        or addr.is_multicast
        or addr.is_reserved
    ):
        return True

    if not config.SSRF_ALLOW_PRIVATE_TARGETS and addr.is_private:
        return True

    return False


def _is_safe_remote_url(url):
    """Valida que una URL remota sea descargable sin exponer SSRF.

    Bloquea esquemas no web y destinos de metadatos (169.254.0.0/16 incluye
    169.254.169.254, fe80::/10, 0.0.0.0/8 y sus formas IPv4-mapeadas). Los
    hosts privados/loopback se permiten según la política configurada.
    """
    return _remote_url_rejection_reason(url) is None


def _remote_url_rejection_reason(url):
    """Devuelve una razón genérica; el detalle de red solo queda en logs."""
    try:
        parsed = urlparse(url)
    except Exception:
        return "la URL tiene un formato inválido"

    if parsed.scheme not in ("http", "https"):
        return "solo se permiten URLs HTTP o HTTPS"
    if not parsed.hostname:
        return "la URL no contiene un host"

    try:
        infos = socket.getaddrinfo(parsed.hostname, None)
    except socket.gaierror as exc:
        logging.warning(
            "No se pudo resolver el destino de descarga (host=%s, url=%s): %s",
            parsed.hostname,
            redact_secrets(url),
            redact_secrets(exc),
        )
        return "la URL no pudo resolverse"

    for info in infos:
        resolved_ip = info[4][0]
        if _ip_is_blocked(resolved_ip):
            logging.warning(
                "URL bloqueada por SSRF: host=%s ip=%s url=%s",
                parsed.hostname,
                resolved_ip,
                redact_secrets(url),
            )
            return "la URL apunta a un destino no permitido"

    return None


def _pinned_targets(url):
    """Devuelve (lista_destinos, headers) resolviendo la URL en el momento.

    La validación SSRF resuelve el host con getaddrinfo y luego `requests`
    vuelve a resolver al conectar: entre ambas la respuesta DNS puede cambiar
    (TOCTOU / DNS rebinding). Para cerrar esa ventana se reconecta usando las
    IP recién resueltas y validadas, conservando el nombre original en el
    header Host.

    - Solo se fija en HTTP: en HTTPS el certificado TLS ya vincula el nombre
      del host, y fijar la IP rompería la verificación.
    - Si el host no se puede volver a resolver (o la URL tiene credenciales
      embebidas), se devuelve la URL original: la validación previa ya
      rechazó los destinos bloqueados.
    """
    try:
        parsed = urlparse(url)
        if parsed.scheme != "http" or not parsed.hostname or parsed.username:
            return [url], {}
        puerto = parsed.port
    except (ValueError, UnicodeError) as exc:
        logging.warning(
            "No se pudo preparar el destino de descarga (url=%s): %s",
            redact_secrets(url),
            redact_secrets(exc),
        )
        raise TorrentDownloadError(SAFE_REMOTE_URL_ERROR, 502) from exc

    try:
        infos = socket.getaddrinfo(parsed.hostname, None)
    except socket.gaierror as exc:
        logging.warning(
            "No se pudo fijar el destino de descarga (host=%s, url=%s): %s",
            parsed.hostname,
            redact_secrets(url),
            redact_secrets(exc),
        )
        raise TorrentDownloadError(
            SAFE_REMOTE_URL_ERROR, 502, service_error=True
        ) from exc

    if not infos:
        logging.warning(
            "La resolución del destino no devolvió direcciones (host=%s, url=%s)",
            parsed.hostname,
            redact_secrets(url),
        )
        raise TorrentDownloadError(SAFE_REMOTE_URL_ERROR, 502)

    destinos = []
    for info in infos:
        resolved_ip = info[4][0]
        if _ip_is_blocked(resolved_ip):
            # El DNS cambió a un destino bloqueado entre validar y conectar.
            logging.warning(
                "El destino cambió a una IP bloqueada (host=%s, ip=%s, url=%s)",
                parsed.hostname,
                resolved_ip,
                redact_secrets(url),
            )
            raise TorrentDownloadError(SAFE_REMOTE_URL_ERROR, 502)
        netloc = f"[{resolved_ip}]" if ":" in resolved_ip else resolved_ip
        if puerto is not None:
            netloc = f"{netloc}:{puerto}"
        destinos.append(parsed._replace(netloc=netloc).geturl())

    # Host original (nombre + puerto) para que el servidor siga atendiendo
    # el virtual host correctamente.
    host_header = parsed.netloc.rsplit("@", 1)[-1]
    return destinos, {"Host": host_header}


def _get_validado(destinos, headers, timeout=120):
    """GET probando cada IP validada en orden; propaga el último fallo.

    Permite el mismo failover que tendría `requests` al resolver un hostname
    (p. ej. ::1 sin servicio y 127.0.0.1 activo), pero sin salirse de las
    IP que pasaron la validación SSRF.
    """
    ultimo_error = None
    for destino in destinos:
        try:
            return requests.get(
                destino,
                timeout=timeout,
                allow_redirects=False,
                stream=True,
                headers=headers,
            )
        except requests.exceptions.ConnectionError as e:
            ultimo_error = e
    raise ultimo_error


def _looks_like_torrent(content):
    """Validación mínima de bencode: diccionario con la clave 'info'."""
    return content[:1] == b"d" and b"4:info" in content[:4096]


def _bencode_parse(data, pos=0):
    """Parser bencode MÍNIMO (sin dependencias). Devuelve (objeto, fin).

    Soporta int `i...e`, bytes `<len>:...`, lista `l...e`, dict `d...e`.
    Lanza ValueError ante entrada malformada (siempre tratada como no-dedupe;
    NO afecta a la validación existente `_looks_like_torrent`).
    """
    if pos >= len(data):
        raise ValueError("fin inesperado")
    c = data[pos:pos + 1]
    if c == b"i":
        end = data.index(b"e", pos + 1)
        return int(data[pos + 1:end]), end + 1
    if c == b"l":
        items = []
        pos += 1
        while data[pos:pos + 1] != b"e":
            obj, pos = _bencode_parse(data, pos)
            items.append(obj)
        return items, pos + 1
    if c == b"d":
        out = {}
        pos += 1
        while data[pos:pos + 1] != b"e":
            key, pos = _bencode_parse(data, pos)
            obj, pos = _bencode_parse(data, pos)
            out[key] = obj
        return out, pos + 1
    # bytes: <len>:<payload>
    colon = data.index(b":", pos)
    length = int(data[pos:colon])
    start = colon + 1
    end = start + length
    if end > len(data):
        raise ValueError("longitud fuera de rango")
    return data[start:end], end


def _infohash_torrent(content):
    """Infohash (SHA-1 hex minusculas) del diccionario `info` de un `.torrent`.

    None si no se puede extraer. SOLO se usa para DEDUPLICAR; la validez del
    `.torrent` la sigue decidiendo `_looks_like_torrent` (`_download_torrent`).
    """
    try:
        marker = b"4:info"
        idx = content.find(marker)
        if idx < 0:
            return None
        start = idx + len(marker)
        _, end = _bencode_parse(content, start)
        return hashlib.sha1(content[start:end]).hexdigest()
    except Exception:
        return None


def _too_large_error():
    return TorrentDownloadError(
        f"El archivo .torrent supera el tamaño máximo permitido "
        f"({TORRENT_MAX_BYTES // (1024 * 1024)} MB).",
        502,
    )


def _read_limited(response, limit):
    """Lee el cuerpo en bloques y aborta si supera el tope indicado."""
    content_length = response.headers.get("Content-Length")
    if content_length is not None:
        try:
            if int(content_length) > limit:
                raise _too_large_error()
        except (TypeError, ValueError):
            # Cabecera ausente o malformada: el tope se controla al leer
            pass

    chunks = []
    total = 0
    for chunk in response.iter_content(chunk_size=65536):
        if not chunk:
            continue
        total += len(chunk)
        if total > limit:
            raise _too_large_error()
        chunks.append(chunk)
    return b"".join(chunks)


def _download_torrent(url, timeout=120):
    """Descarga un .torrent validando cada salto de redirección.

    Devuelve ("magnet", magnet_url) si una redirección apunta a un magnet, o
    ("torrent", bytes) con el contenido ya validado.
    """
    if not _is_safe_remote_url(url):
        rejection_reason = _remote_url_rejection_reason(url)
        if not rejection_reason:
            rejection_reason = "la URL apunta a un destino no permitido"
        if rejection_reason in (
            "la URL no pudo resolverse",
            "la URL apunta a un destino no permitido",
        ):
            raise TorrentDownloadError(SAFE_REMOTE_URL_ERROR, 502)
        raise TorrentDownloadError(
            f"URL de descarga rechazada: {rejection_reason}.", 400
        )

    current = url
    for _ in range(MAX_REDIRECTS + 1):
        # allow_redirects=False SIEMPRE: cada Location se valida por separado.
        # Se conecta a las IP resueltas y validadas en este momento (anti
        # TOCTOU/DNS rebinding), con el hostname original en el header Host.
        destinos, headers = _pinned_targets(current)
        try:
            response = _get_validado(destinos, headers, timeout=timeout)
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as exc:
            logging.warning(
                "No se pudo descargar el recurso de origen (url=%s): %s",
                redact_secrets(current),
                redact_secrets(exc),
            )
            raise TorrentDownloadError(
                SAFE_REMOTE_URL_ERROR, 502, service_error=True
            ) from exc

        if response.status_code in REDIRECT_STATUSES:
            raw_location = response.headers.get("Location", "")
            if not raw_location:
                raise TorrentDownloadError(
                    "Prowlarr devolvió una redirección sin destino.", 502
                )
            location = urljoin(current, raw_location)

            if location.lower().startswith("magnet:"):
                return "magnet", location
            rejection_reason = _remote_url_rejection_reason(location)
            if rejection_reason in (
                "la URL no pudo resolverse",
                "la URL apunta a un destino no permitido",
            ):
                raise TorrentDownloadError(SAFE_REMOTE_URL_ERROR, 502)
            if rejection_reason:
                raise TorrentDownloadError(
                    "Redirección rechazada: el destino no está permitido.", 400
                )
            current = location
            continue

        response.raise_for_status()
        content = _read_limited(response, TORRENT_MAX_BYTES)
        if not _looks_like_torrent(content):
            raise TorrentDownloadError(
                "El contenido descargado no parece un archivo .torrent válido.", 502
            )
        return "torrent", content

    raise TorrentDownloadError(
        "Demasiadas redirecciones al descargar el .torrent.", 502
    )


def _is_authorized():
    """Comprueba el token opcional en tiempo constante."""
    if not config.API_SECRET_TOKEN:
        return True

    auth_header = request.headers.get("X-Api-Token") or request.headers.get(
        "Authorization", ""
    )
    if auth_header.startswith("Bearer "):
        auth_header = auth_header[7:].strip()

    try:
        return hmac.compare_digest(
            auth_header.encode("utf-8"), config.API_SECRET_TOKEN.encode("utf-8")
        )
    except Exception:
        return False


@deluge_bp.route("/api/deluge/add", methods=["POST"])
@limiter.limit("10 per minute")
def add_to_deluge():
    # Autorización opcional por token: si se configuró API_SECRET_TOKEN, se exige
    if not _is_authorized():
        return _json_error("No autorizado para interactuar con Deluge.", 403)

    if not config.DELUGE_URL or not config.DELUGE_PASSWORD:
        return _json_error(
            "Las credenciales de Deluge no están configuradas en .env "
            "(DELUGE_URL y DELUGE_PASSWORD).",
            500,
        )

    # M1: cualquier cuerpo que no sea un objeto JSON con "magnet" texto → 400 JSON
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return _json_error(
            "El cuerpo debe ser un objeto JSON con el campo 'magnet'.", 400
        )

    magnet_url = data.get("magnet")
    if not isinstance(magnet_url, str) or not magnet_url.strip():
        return _json_error("Se requiere un magnet válido (texto no vacío).", 400)

    magnet_url = magnet_url.strip()
    json_rpc_url = f"{config.DELUGE_URL}/json"

    try:
        # La sesión se cierra siempre, incluso ante errores.
        session = requests.Session()
        try:
            login_payload = {
                "method": "auth.login",
                "params": [config.DELUGE_PASSWORD],
                "id": 1,
            }
            login_res = session.post(json_rpc_url, json=login_payload, timeout=10)
            login_res.raise_for_status()
            login_data = login_res.json()

            if not login_data.get("result"):
                return _json_error("Contraseña de Deluge incorrecta.", 401)

            if magnet_url.lower().startswith("magnet:"):
                add_payload = {
                    "method": "core.add_torrent_magnet",
                    "params": [magnet_url, {}],
                    "id": 2,
                }
            else:
                try:
                    tipo, valor = _download_torrent(magnet_url)
                except TorrentDownloadError as e:
                    return _json_error(e.message, e.status)
                except Exception as e:
                    logging.error(
                        "Fallo interceptando .torrent desde Prowlarr: %s",
                        redact_secrets(e),
                    )
                    return _json_error(
                        "Fallo interceptando .torrent desde Prowlarr local.", 500
                    )

                if tipo == "magnet":
                    add_payload = {
                        "method": "core.add_torrent_magnet",
                        "params": [valor, {}],
                        "id": 2,
                    }
                else:
                    b64_torrent = base64.b64encode(valor).decode("utf-8")
                    add_payload = {
                        "method": "core.add_torrent_file",
                        "params": ["descarga.torrent", b64_torrent, {}],
                        "id": 2,
                    }

            add_res = session.post(json_rpc_url, json=add_payload, timeout=10)
            add_res.raise_for_status()
            add_data = add_res.json()

            if add_data.get("error"):
                return _json_error(
                    "Error del servicio Deluge al añadir el torrent.", 500
                )

            return jsonify({"message": "Añadido exitosamente a Deluge."})
        finally:
            session.close()

    except requests.exceptions.ConnectionError:
        return _json_error("No se pudo conectar al servicio Deluge.", 503)
    except TorrentDownloadError as e:
        return _json_error(e.message, e.status)
    except Exception as e:
        # A3: nunca se devuelve str(e) al cliente (puede incluir credenciales)
        logging.error("Error al contactar Deluge Web UI: %s", redact_secrets(e))
        return _json_error("Error interno contactando con Deluge.", 500)


# =============================================================================
# Fase 4: selección y envío de MULTIPLES torrents a Deluge
#
# POST /api/deluge/add-batch
#
# Decisión de diseño (justificada en spec.md/plan.md): se crea UN endpoint
# nuevo `/api/deluge/add-batch`, SIN modificar `/api/deluge/add`. El endpoint
# existente recibe UN magnet y responde éxito/error agregado; no puede expresar
# resultados por torrent, no puede evitar duplicados dentro de un mismo lote ni
# distinguir "rechazado por validación" de "error del servicio" en una sola
# respuesta, y un fallo parcial sería indistinguible de un lote completo. En
# cambio, el endpoint de lote REUTILIZA toda la lógica existente: `_is_authorized`
# (API_SECRET_TOKEN + token por sesión vía app.py), `_download_torrent` (SSRF,
# re-validación de redirecciones, `.torrent` bencode + tope de tamaño +
# anti TOCTOU/DNS rebinding), la misma comprobación de esquema magnet, los
# mismos métodos JSON-RPC de Deluge y `redact_secrets`. NINGÚN magnet se envía
# a Deluge fuera de esas validaciones: primero se valida/resuelve TODO el lote
# (fase de preparación, sin tocar Deluge), y solo después se abre sesión, se
# hace `auth.login` UNA vez y se envían los torrents ya validados.
# =============================================================================

# Resultados individuales por torrent (valores estables para la API/UI).
BATCH_ENVIADO = "enviado"            # enviado a Deluge sin error
BATCH_DUPLICADO = "duplicado"        # ya existente / duplicado por magnet o infohash: NO contado, NO reenviado
BATCH_RECHAZADO = "rechazado"        # rechazado por validación (magnet/SSRF/.torrent/lote); NO enviado
BATCH_ERROR = "error"                # error del servicio (Deluge/descarga); NO cuenta como éxito

# Un lote vacío (o sin `items`) es un error seguro, nunca un éxito vacío.
MSG_LOTE_VACIO = (
    "El lote está vacío: proporciona una lista 'items' no vacía con al menos "
    "un torrent (campo 'magnet')."
)

# Infohash base32 (BitTorrent) <-> hex: 32 chars A-Z2-7 (no hex estricto).
_INFOHASH_BASE32_RE = re.compile(r"^[a-zA-Z2-7]{32}$")
_INFOHASH_BTIH_RE = re.compile(r"urn:btih:([a-zA-Z0-9]+)", re.IGNORECASE)


def _extraer_infohash(magnet):
    """Infohash normalizado (hex minúsculas) de `xt=urn:btih:...`, o None.

    Reutiliza `utils.dedupe.extract_infohash` (hex, longitud conservadora) y
    añade conversión base32 -> hex para detectar duplicados cuyo magnet use
    una u otra forma del MISMO infohash.
    """
    if not magnet or not isinstance(magnet, str):
        return None
    ih = extract_infohash(magnet)
    if ih:
        return ih
    m = _INFOHASH_BTIH_RE.search(magnet)
    if m:
        raw = m.group(1)
        if _INFOHASH_BASE32_RE.match(raw):
            try:
                return base64.b32decode(raw.upper()).hex()
            except Exception:
                return None
    return None


def _normalizar_magnet(magnet):
    """Forma canónica mínima para comparar magnets sin infohash."""
    return magnet.strip().lower()


def _normalizar_url_descarga(url):
    """Forma canónica mínima para comparar URLs de `.torrent`."""
    return url.strip().lower()


def _clave_dedupe(magnet):
    """Clave de deduplicación de un torrent dentro del lote.

    Prioridad: infohash normalizado (`infohash`) > magnet normalizado
    (`magnet`) > URL de `.torrent` normalizada (`url`). Dos entradas con la
    misma clave se cuentan UNA vez y se envían UNA vez.
    """
    m = magnet.strip()
    if m.lower().startswith("magnet:"):
        ih = _extraer_infohash(m)
        if ih:
            return ("infohash", ih)
        return ("magnet", _normalizar_magnet(m))
    return ("url", _normalizar_url_descarga(m))


def _clasificar_magnet(magnet):
    """('magnet'|'url', valor) o (None, valor) si el esquema no es válido.

    Conserva la validación existente: magnet URI (`magnet:`) o URL HTTP(S)
    descargable; todo lo demás se rechaza ANTES de tocar la red ni Deluge.
    """
    m = magnet.strip()
    low = m.lower()
    if low.startswith("magnet:"):
        return "magnet", m
    if low.startswith("http://") or low.startswith("https://"):
        return "url", m
    return None, m


def _texto_o_none(valor):
    if valor is None:
        return None
    if isinstance(valor, str):
        valor = valor.strip()
        return valor or None
    return valor


def _grupo_de_item(item):
    """Separación de lote por obra/temporada (cuando corresponda).

    Se conservan los datos de agrupación del release para NO mezclar obras
    ni temporadas; no se rellena nada que no venga.
    """
    return {
        "grupo_key": _texto_o_none(item.get("grupo_key")),
        "obra": _texto_o_none(item.get("obra")),
        "temporada": item.get("temporada"),
        "es_temporada_completa": bool(item.get("es_temporada_completa")),
    }


def _clave_lote(grupo):
    """Clave de separación de lotes por obra + temporada (+pack de temporada)."""
    return (
        # str(): un valor no-string (list/dict) nunca debe romper el diccionario
        # de agrupación con "unhashable type".
        str(grupo.get("grupo_key") or grupo.get("obra") or ""),
        str(grupo.get("temporada")) if grupo.get("temporada") not in (None, "") else "",
        bool(grupo.get("es_temporada_completa")),
    )


@deluge_bp.route("/api/deluge/add-batch", methods=["POST"])
@limiter.limit("10 per minute")
def add_batch_to_deluge():
    """Fase 4: enviar VARIOS torrents a Deluge con resultado individual.

    Cuerpo JSON: {"items": [ {"magnet": "...", "titulo"?:..., "grupo_key"?:...,
    "obra"?:..., "temporada"?:..., "es_temporada_completa"?:bool}, ... ]}.
    Una cadena simple como `magnet` también se acepta como item.

    - Autorización idéntica a `/api/deluge/add` (`_is_authorized`: API_SECRET_TOKEN
      + token por sesión; 403 sin autorización, sin tocar nada).
    - Lote vacío / `items` ausente / no lista / lista vacía -> 400 seguro.
    - Duplicados por magnet o infohash dentro del lote -> `duplicado`, no se
      cuentan ni se envían dos veces.
    - Cada torrent: resultado individual `enviado` | `duplicado` | `rechazado`
      | `error`. Fallos parciales -> `ok=false`, `estado!="ok"`; nada se
      reporta como éxito total.
    - `lotes`: separación por obra/temporada cuando corresponda.
    - Nada se envía a Deluge fuera de las validaciones existentes (SSRF, magnet,
      `.torrent`, `_download_torrent`); un item rechazado no llega a Deluge.
    """
    # 1) Autorización (mismo patrón que /api/deluge/add; sin auth no se hace nada)
    if not _is_authorized():
        return _json_error("No autorizado para interactuar con Deluge.", 403)

    # 2) Cuerpo: objeto JSON con `items`, lista NO vacía (lote vacío = error seguro)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return _json_error(
            "El cuerpo debe ser un objeto JSON con el campo 'items' (lista no vacía).",
            400,
        )

    items = data.get("items")
    if items is None:
        return _json_error(MSG_LOTE_VACIO, 400)
    if not isinstance(items, list):
        return _json_error(MSG_LOTE_VACIO, 400)
    if len(items) == 0:
        return _json_error(MSG_LOTE_VACIO, 400)
    if len(items) > MAX_BATCH_ITEMS:
        return _json_error(
            f"El lote supera el máximo permitido de {MAX_BATCH_ITEMS} elementos.",
            400,
        )

    def _raw_magnet(raw):
        if isinstance(raw, str):
            return raw
        if isinstance(raw, dict):
            value = raw.get("magnet")
            return value if value is not None else raw.get("magnetUrl")
        return None

    torrent_downloads = sum(
        1
        for raw in items
        if isinstance(_raw_magnet(raw), str)
        and _raw_magnet(raw).strip().lower().startswith(("http://", "https://"))
    )
    if torrent_downloads > MAX_BATCH_TORRENT_DOWNLOADS:
        return _json_error(
            "El lote supera el máximo de descargas de archivos .torrent permitido.",
            400,
        )

    # 3) Credenciales de Deluge
    if not config.DELUGE_URL or not config.DELUGE_PASSWORD:
        return _json_error(
            "Las credenciales de Deluge no están configuradas en .env "
            "(DELUGE_URL y DELUGE_PASSWORD).",
            500,
        )


    json_rpc_url = f"{config.DELUGE_URL}/json"

    # Resultado por índice de entrada; `None` se rellena más abajo.
    resultados = [None] * len(items)
    # Preparados para la fase de envío; ninguno se envía sin pasar validación.
    listo = []  # (indice, clave_dedupe, add_payload, grupo, titulo, magnet, base)
    vistos = set()  # claves de deduplicación ya contadas en este lote
    deadline = time.monotonic() + BATCH_TOTAL_TIMEOUT_SECONDS

    def _error_tiempo(indice, base=None):
        datos = base or {
            "indice": indice,
            "titulo": None,
            "grupo_key": None,
            "obra": None,
            "temporada": None,
            "es_temporada_completa": False,
        }
        return {
            **datos,
            "magnet": None,
            "resultado": BATCH_ERROR,
            "detalle": "Se agotó el límite total de tiempo del lote.",
        }

    def _agotar_preparacion(desde):
        for pendiente in listo:
            resultados[pendiente["indice"]] = _error_tiempo(
                pendiente["indice"], pendiente["base"]
            )
        listo.clear()
        for indice in range(desde, len(items)):
            if resultados[indice] is None:
                resultados[indice] = _error_tiempo(indice)

    # ------------------------------------------------------------------
    # Fase A: validar + resolver TODO el lote SIN tocar Deluge.
    # Nada se envía a Deluge antes de que el item pase TODAS las validaciones
    # (esquema magnet, SSRF `_download_torrent`, `.torrent` bencode/tamaño...).
    # ------------------------------------------------------------------
    for i, raw in enumerate(items):
        if time.monotonic() >= deadline:
            _agotar_preparacion(i)
            break

        # Normalizar item: objeto con `magnet` o cadena magnet/URL directa.
        if isinstance(raw, str):
            item = {"magnet": raw}
        elif isinstance(raw, dict):
            item = raw
        else:
            resultados[i] = _resultado_batch(
                i, {}, None, BATCH_RECHAZADO,
                "Item inválido: se espera un objeto con campo 'magnet' o una cadena magnet/URL.",
            )
            continue

        # Los campos de agrupación/título son texto (o ausentes). Un list/dict
        # aquí rompería la agrupación de la respuesta ("unhashable type") y no
        # es un dato válido del release: se rechaza antes de la Fase B.
        if any(
            item.get(name) is not None and not isinstance(item.get(name), str)
            for name in ("titulo", "title", "grupo_key", "obra")
        ):
            resultados[i] = _resultado_batch(
                i, {}, None, BATCH_RECHAZADO,
                "Campos de texto inválidos: 'titulo'/'title', 'grupo_key' y 'obra' deben ser texto (o ausentes).",
            )
            continue

        raw_magnet = _raw_magnet(raw)
        oversized = (
            isinstance(raw_magnet, str) and len(raw_magnet) > MAX_MAGNET_LENGTH
        ) or any(
            isinstance(item.get(name), str) and len(item[name]) > limit
            for name, limit in (
                ("titulo", MAX_TITLE_LENGTH),
                ("title", MAX_TITLE_LENGTH),
                ("grupo_key", MAX_GRUPO_KEY_LENGTH),
                ("obra", MAX_OBRA_LENGTH),
            )
        ) or (
            item.get("temporada") is not None
            and len(str(item.get("temporada"))) > MAX_TEMPORADA_LENGTH
        )
        if oversized:
            resultados[i] = _resultado_batch(
                i,
                {},
                None,
                BATCH_RECHAZADO,
                "Uno o más campos superan el límite permitido.",
            )
            continue

        titulo = _texto_o_none(item.get("titulo")) or _texto_o_none(item.get("title"))
        grupo = _grupo_de_item(item)
        base = {"indice": i, "titulo": titulo, **grupo}

        magnet_url = item.get("magnet")
        if magnet_url is None and isinstance(raw, dict):
            magnet_url = item.get("magnetUrl")
        if not isinstance(magnet_url, str) or not magnet_url.strip():
            resultados[i] = {**base, "magnet": None, "resultado": BATCH_RECHAZADO,
                             "detalle": "Se requiere un magnet válido (texto no vacío)."}
            continue

        magnet_url = magnet_url.strip()
        kind, valor = _clasificar_magnet(magnet_url)
        if kind is None:
            # No se admite nada que no sea magnet: o URL HTTP(S); no toca la red.
            resultados[i] = {**base, "magnet": None, "resultado": BATCH_RECHAZADO,
                             "detalle": "Esquema no válido: solo se permiten URIs magnet: o URLs HTTP(S)."}
            continue

        # --- resolución + validación (SSRF / redirecciones / .torrent) -------
        if kind == "magnet":
            clave = _clave_dedupe(valor)
            add_payload = {
                "method": "core.add_torrent_magnet",
                "params": [valor, {}],
                "id": 2,
            }
            magnet_reportado = valor
        else:
            try:
                # EXACTAMENTE la validación existente de `/api/deluge/add`.
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    resultados[i] = _error_tiempo(i, base)
                    _agotar_preparacion(i + 1)
                    break
                tipo, contenido = _download_torrent(
                    valor, timeout=min(120, remaining)
                )
            except TorrentDownloadError as e:
                # Rechazo de validación determinista (SSRF, URL, redirección,
                # bencode inválido, tamaño...): NO se envía nada a Deluge.
                resultados[i] = {
                    **base,
                    "magnet": None,
                    "resultado": BATCH_ERROR if e.service_error else BATCH_RECHAZADO,
                    "detalle": (
                        "Error del servicio al obtener el .torrent."
                        if e.service_error
                        else e.message
                    ),
                }
                continue
            except Exception as e:
                # Fallo de red/descarga (no es una validación): error del servicio.
                logging.error(
                    "Fallo interceptando .torrent para lote de Deluge: %s",
                    redact_secrets(e),
                )
                resultados[i] = {**base, "magnet": None, "resultado": BATCH_ERROR,
                                 "detalle": "Error del servicio al obtener el .torrent."}
                continue

            if tipo == "magnet":
                # Una URL HTTP(S) que redirige a magnet: se trata como magnet.
                magnet_real = contenido.strip()
                clave = _clave_dedupe(magnet_real)
                add_payload = {
                    "method": "core.add_torrent_magnet",
                    "params": [magnet_real, {}],
                    "id": 2,
                }
                magnet_reportado = magnet_real
            else:
                b64_torrent = base64.b64encode(contenido).decode("utf-8")
                # Preferir infohash real del `.torrent` validado; fallback URL.
                ih_torrent = _infohash_torrent(contenido)
                clave = ("infohash", ih_torrent) if ih_torrent else _clave_dedupe(magnet_url)
                add_payload = {
                    "method": "core.add_torrent_file",
                    "params": ["descarga.torrent", b64_torrent, {}],
                    "id": 2,
                }
                magnet_reportado = magnet_url

        # --- deduplicación por magnet o infohash dentro del lote -------------
        if clave in vistos:
            resultados[i] = {**base, "magnet": redact_secrets(magnet_reportado), "resultado": BATCH_DUPLICADO,
                             "detalle": "Duplicado por magnet o infohash: no se cuenta ni se envía dos veces."}
            continue
        vistos.add(clave)

        listo.append({
            "indice": i,
            "clave": clave,
            "add_payload": add_payload,
            "grupo": grupo,
            "titulo": titulo,
            "magnet": redact_secrets(magnet_reportado),
            "base": base,
        })

    # ------------------------------------------------------------------
    # Fase B: UNA sesión Deluge + UN login; envío por item YA validado.
    # Cada item se trata de forma independiente: un fallo parcial no tumba el
    # resto del lote ni hace parecer exitoso todo el lote.
    # ------------------------------------------------------------------
    if listo and time.monotonic() >= deadline:
        _agotar_preparacion(len(items))

    if listo:
        session = requests.Session()
        try:
            login_ok = False
            login_error = None
            try:
                login_remaining = deadline - time.monotonic()
                if login_remaining <= 0:
                    login_error = "Se agotó el límite total de tiempo del lote."
                else:
                    login_res = session.post(
                        json_rpc_url,
                        json={
                            "method": "auth.login",
                            "params": [config.DELUGE_PASSWORD],
                            "id": 1,
                        },
                        timeout=min(10, login_remaining),
                    )
                    login_res.raise_for_status()
                    login_ok = bool(login_res.json().get("result"))
                    if not login_ok:
                        login_error = "Contraseña de Deluge incorrecta."
            except requests.exceptions.ConnectionError:
                login_error = "No se pudo conectar a Deluge."
            except Exception as e:
                logging.error(
                    "Error en auth.login de Deluge (lote): %s", redact_secrets(e)
                )
                login_error = "Error interno contactando con Deluge."

            if not login_ok:
                # Nada se envía: todos los items validados quedan como error.
                for pendiente in listo:
                    resultados[pendiente["indice"]] = {
                        **pendiente["base"],
                        "magnet": pendiente["magnet"],
                        "resultado": BATCH_ERROR,
                        "detalle": login_error or "No se pudo iniciar sesión en Deluge.",
                    }
            else:
                for position, pendiente in enumerate(listo):
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        for restantes in listo[position:]:
                            resultados[restantes["indice"]] = _error_tiempo(
                                restantes["indice"], restantes["base"]
                            )
                        break
                    i = pendiente["indice"]
                    try:
                        add_res = session.post(
                            json_rpc_url,
                            json=pendiente["add_payload"],
                            timeout=min(10, remaining),
                        )
                        add_res.raise_for_status()
                        add_data = add_res.json()
                        if add_data.get("error"):
                            resultados[i] = {
                                **pendiente["base"],
                                "magnet": pendiente["magnet"],
                                "resultado": BATCH_ERROR,
                                "detalle": "Error del servicio Deluge al añadir el torrent.",
                            }
                        else:
                            resultados[i] = {
                                **pendiente["base"],
                                "magnet": pendiente["magnet"],
                                "resultado": BATCH_ENVIADO,
                                "detalle": "Enviado a Deluge.",
                            }
                    except Exception as e:
                        # Un item que falla NO hace parecer exitoso todo el lote
                        # ni detiene a los demás. No se devuelve str(e) crudo.
                        logging.error(
                            "Error añadiendo torrent a Deluge (lote): %s",
                            redact_secrets(e),
                        )
                        resultados[i] = {
                            **pendiente["base"],
                            "magnet": pendiente["magnet"],
                            "resultado": BATCH_ERROR,
                            "detalle": "Error del servicio Deluge al añadir el torrent.",
                        }
        finally:
            session.close()

    resultados = [r for r in resultados if r is not None]

    # Orden estable por índice de entrada.
    resultados.sort(key=lambda r: r.get("indice", 0))

    resumen = {
        BATCH_ENVIADO: sum(1 for r in resultados if r["resultado"] == BATCH_ENVIADO),
        BATCH_DUPLICADO: sum(1 for r in resultados if r["resultado"] == BATCH_DUPLICADO),
        BATCH_RECHAZADO: sum(1 for r in resultados if r["resultado"] == BATCH_RECHAZADO),
        BATCH_ERROR: sum(1 for r in resultados if r["resultado"] == BATCH_ERROR),
    }
    # Los duplicados NO se cuentan: total contado = enviado + rechazado + error.
    total_contado = resumen[BATCH_ENVIADO] + resumen[BATCH_RECHAZADO] + resumen[BATCH_ERROR]
    duplicados = resumen[BATCH_DUPLICADO]
    ok = resumen[BATCH_RECHAZADO] == 0 and resumen[BATCH_ERROR] == 0
    if ok:
        estado = "ok"
    elif resumen[BATCH_ENVIADO] > 0 or duplicados > 0:
        estado = "parcial"
    else:
        estado = "error"

    # La agrupación es informativa: si fallara, un envío YA realizado no debe
    # convertirse en un 500 sin resultados individuales. Se degrada a [].
    try:
        lotes = _agrupar_lotes(resultados)
    except Exception as e:
        logging.error(
            "No se pudo agrupar el lote de Deluge para la respuesta: %s",
            redact_secrets(e),
        )
        lotes = []

    return jsonify(
        {
            "ok": ok,
            "estado": estado,
            "mensaje": (
                "Todos los torrents procesados sin fallos."
                if ok
                else "Lote procesado con fallos parciales o rechazos; no se reporta éxito total."
            ),
            "recibidos": len(items),
            "total": total_contado,            # contados (sin duplicados)
            "duplicados": duplicados,          # no contados ni reenviados
            "resumen": {**resumen, "total": total_contado, "duplicados": duplicados},
            "resultados": resultados,
            "lotes": lotes,
        }
    )


def _resultado_batch(indice, grupo, magnet, resultado, detalle, titulo=None):
    """Resultado individual por torrent (esquema común)."""
    return {
        "indice": indice,
        "titulo": titulo,
        **grupo,
        "magnet": magnet,
        "resultado": resultado,
        "detalle": detalle,
    }


def _agrupar_lotes(resultados):
    """Agrupa resultados por obra + temporada + pack de temporada (no se mezclan)."""
    lotes = {}
    orden = []
    for r in resultados:
        grupo = {
            "grupo_key": r.get("grupo_key"),
            "obra": r.get("obra"),
            "temporada": r.get("temporada"),
            "es_temporada_completa": r.get("es_temporada_completa", False),
        }
        clave = _clave_lote(grupo)
        if clave not in lotes:
            lotes[clave] = {
                **grupo,
                "total": 0,
                BATCH_ENVIADO: 0,
                BATCH_DUPLICADO: 0,
                BATCH_RECHAZADO: 0,
                BATCH_ERROR: 0,
                "resultados": [],
            }
            orden.append(clave)
        lote = lotes[clave]
        lote["resultados"].append(r["indice"])
        # Los duplicados no se cuentan en `total`.
        if r["resultado"] != BATCH_DUPLICADO:
            lote["total"] += 1
        lote[r["resultado"]] = lote.get(r["resultado"], 0) + 1
    return [lotes[c] for c in orden]
