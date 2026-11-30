"""Diagnóstico de integraciones externas (Fase 1: Prowlarr, TMDB, OpenSubtitles, Deluge, Redis).

Cada comprobación devuelve solo un estado y un mensaje seguro y accionable.
Nunca se incluyen secretos, credenciales, URLs con información sensible,
respuestas completas de APIs ni trazas de error. Todo tiene timeout corto y
ningún error se propaga: una integración caída no puede tumbar la app ni
bloquear la carga normal de las demás rutas.
"""

import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeoutError
from datetime import datetime, timezone

import requests

import config

# Timeout (segundos) de CADA comprobación individual. No usa PROWLARR_TIMEOUT
# (300 s para búsquedas reales): el diagnóstico debe responder rápido.
CHECK_TIMEOUT_SECONDS = 3.0

# Margen extra para el límite duro total por servicio (sobre el timeout propio
# de cada llamada), para no esperar hilos rezagados.
RESULT_TIMEOUT_SLACK_SECONDS = 1.0

# Redis: timeouts cortos propios (socket_connect_timeout/socket_timeout).
REDIS_TIMEOUT_SECONDS = 1

# Estados posibles por servicio (valores literales del requisito).
DISPONIBLE = "disponible"
NO_DISPONIBLE = "no disponible"
NO_CONFIGURADO = "no configurado"

# Mensaje seguro y accionable si una comprobación falla de forma inesperada.
# Nunca incluye la excepción original (puede contener credenciales o URLs).
MSG_UNEXPECTED = (
    "No se pudo completar la comprobación de {name}. "
    "Verifica la configuración y que el servicio esté encendido. Reintenta más tarde."
)

# Comprobación que no terminó dentro del límite duro de tiempo.
MSG_TIMEOUT = (
    "La comprobación de {name} superó el timeout; "
    "verifica que el servicio esté encendido y responda. Reintenta más tarde."
)

# --- Mensajes seguros (nombres de variables, nunca valores) -------------------

# Prowlarr
PROWLARR_MSG_NOT_CONFIGURED = (
    "Prowlarr no está configurado: define PROWLARR_API_KEY "
    "(y PROWLARR_URL si no usas el valor por defecto)."
)
PROWLARR_MSG_OK = "Prowlarr responde correctamente."
PROWLARR_MSG_AUTH = (
    "Prowlarr rechazó la API key; revisa PROWLARR_API_KEY en la configuración."
)
PROWLARR_MSG_HTTP = (
    "Prowlarr respondió con un estado inesperado; verifica que la instancia esté sana."
)
PROWLARR_MSG_TIMEOUT = (
    "La comprobación de Prowlarr superó el timeout; verifica que Prowlarr esté encendido."
)
PROWLARR_MSG_CONNECTION = (
    "No se pudo conectar con Prowlarr; verifica que esté encendido y que PROWLARR_URL sea correcta."
)

# TMDB
TMDB_MSG_NOT_CONFIGURED = "TMDB no está configurado: define TMDB_API_KEY."
TMDB_MSG_OK = "TMDB responde correctamente."
TMDB_MSG_AUTH = "TMDB rechazó la API key; revisa TMDB_API_KEY en la configuración."
TMDB_MSG_HTTP = "TMDB respondió con un estado inesperado; verifica el servicio. Reintenta más tarde."
TMDB_MSG_TIMEOUT = "La comprobación de TMDB superó el timeout; verifica la conexión. Reintenta más tarde."
TMDB_MSG_CONNECTION = "No se pudo conectar con TMDB; verifica la conexión a internet. Reintenta más tarde."

# OpenSubtitles
OPENSUBTITLES_MSG_NOT_CONFIGURED = (
    "OpenSubtitles no está configurado: define OPENSUBTITLES_API_KEY. "
    "Sin clave, la búsqueda de subtítulos está desactivada."
)
OPENSUBTITLES_MSG_KEY_ONLY = (
    "OpenSubtitles configurado con OPENSUBTITLES_API_KEY; sin OPENSUBTITLES_USER y "
    "OPENSUBTITLES_PASSWORD la descarga de subtítulos no estará disponible. "
    "No se pudo verificar el inicio de sesión completo."
)
OPENSUBTITLES_MSG_OK = "OpenSubtitles responde y el inicio de sesión es correcto."
OPENSUBTITLES_MSG_AUTH = (
    "OpenSubtitles rechazó las credenciales; revisa OPENSUBTITLES_API_KEY, "
    "OPENSUBTITLES_USER y OPENSUBTITLES_PASSWORD."
)
OPENSUBTITLES_MSG_NO_TOKEN = (
    "OpenSubtitles no devolvió un token de sesión; verifica las credenciales configuradas."
)
OPENSUBTITLES_MSG_HTTP = (
    "OpenSubtitles respondió con un estado inesperado; verifica el servicio. Reintenta más tarde."
)
OPENSUBTITLES_MSG_TIMEOUT = (
    "La comprobación de OpenSubtitles superó el timeout; verifica la conexión. Reintenta más tarde."
)
OPENSUBTITLES_MSG_CONNECTION = (
    "No se pudo conectar con OpenSubtitles; verifica la conexión a internet. Reintenta más tarde."
)

# Deluge
DELUGE_MSG_NOT_CONFIGURED = (
    "Deluge no está configurado: define DELUGE_URL y DELUGE_PASSWORD."
)
DELUGE_MSG_OK = "Deluge responde y el inicio de sesión es correcto."
DELUGE_MSG_AUTH = "Deluge rechazó la contraseña; revisa DELUGE_PASSWORD en la configuración."
DELUGE_MSG_HTTP = (
    "Deluge respondió con un estado inesperado; verifica que la Web UI esté sana."
)
DELUGE_MSG_TIMEOUT = (
    "La comprobación de Deluge superó el timeout; verifica que Deluge Web UI esté encendido."
)
DELUGE_MSG_CONNECTION = (
    "No se pudo conectar con Deluge; verifica que Deluge Web UI esté encendido y que DELUGE_URL sea correcta."
)

# Redis
REDIS_MSG_LOCAL = (
    "Redis no está configurado (REDIS_URL vacía); se usa almacenamiento local "
    "en memoria para caché y rate-limiting."
)
REDIS_MSG_OK = "Redis responde correctamente; caché y rate-limiting pueden usar Redis."
REDIS_MSG_UNAVAILABLE = (
    "Redis está configurado pero no responde; verifica que Redis esté encendido y "
    "que REDIS_URL sea correcta. Reintenta más tarde."
)
REDIS_MSG_NO_LIBRARY = (
    "Redis está configurado pero la librería redis no está instalada; "
    "se usa almacenamiento local en memoria."
)

# Nombre público de cada servicio (no incluye hosts ni credenciales).
PROWLARR_NAME = "Prowlarr"
TMDB_NAME = "TMDB"
OPENSUBTITLES_NAME = "OpenSubtitles"
DELUGE_NAME = "Deluge"
REDIS_NAME = "Redis"

# Endpoints mínimos confirmados por la implementación local del repo:
# - Prowlarr: {PROWLARR_URL}/api/v1/search con header X-Api-Key (prowlarr_service.py).
#   Para no disparar búsquedas en indexers, se usa el endpoint de estado de la
#   API Servarr {PROWLARR_URL}/api/v1/system/status con el mismo header; su
#   existencia se verificó contra la instancia Prowlarr local (responde 401 sin
#   API key). No se asume nada más de su respuesta: solo se exige HTTP 200.
# - TMDB: https://api.themoviedb.org/3 con api_key; endpoint de estado ligera
#   GET /3/configuration (services/tmdb.py usa /3/search/* y /3/{media}/{id}).
# - OpenSubtitles v3: POST https://api.opensubtitles.com/api/v1/login con
#   Api-Key + usuario/contraseña, token en la respuesta (services/subtitles.py).
# - Deluge: POST {DELUGE_URL}/json JSON-RPC method auth.login con la contraseña
#   (routes/deluge.py).
# - Redis: redis.Redis.from_url(...).ping() con timeouts (app.py::_redis_available).
PROWLARR_STATUS_PATH = "/api/v1/system/status"
TMDB_CONFIGURATION_URL = "https://api.themoviedb.org/3/configuration"
OPENSUBTITLES_LOGIN_URL = "https://api.opensubtitles.com/api/v1/login"
OPENSUBTITLES_USER_AGENT = "RastreadorTorrents/1.0"  # mismo User-Agent que la app

# Nombre de almacenamiento informado para Redis.
STORAGE_LOCAL = "almacenamiento local"


def _check_prowlarr():
    """Prowlarr: no configurado sin API key; disponible si /api/v1/system/status responde 200."""
    if not config.PROWLARR_API_KEY:
        return NO_CONFIGURADO, PROWLARR_MSG_NOT_CONFIGURED

    url = f"{config.PROWLARR_URL}{PROWLARR_STATUS_PATH}"
    try:
        response = requests.get(
            url,
            headers={"X-Api-Key": config.PROWLARR_API_KEY},
            timeout=CHECK_TIMEOUT_SECONDS,
        )
    except requests.exceptions.Timeout:
        return NO_DISPONIBLE, PROWLARR_MSG_TIMEOUT
    except requests.exceptions.RequestException:
        return NO_DISPONIBLE, PROWLARR_MSG_CONNECTION

    if response.status_code == 200:
        return DISPONIBLE, PROWLARR_MSG_OK
    if response.status_code in (401, 403):
        return NO_DISPONIBLE, PROWLARR_MSG_AUTH
    return NO_DISPONIBLE, PROWLARR_MSG_HTTP


def _check_tmdb():
    """TMDB: no configurado sin API key; disponible si /3/configuration responde 200."""
    if not config.TMDB_API_KEY:
        return NO_CONFIGURADO, TMDB_MSG_NOT_CONFIGURED

    try:
        response = requests.get(
            TMDB_CONFIGURATION_URL,
            params={"api_key": config.TMDB_API_KEY},
            timeout=CHECK_TIMEOUT_SECONDS,
        )
    except requests.exceptions.Timeout:
        return NO_DISPONIBLE, TMDB_MSG_TIMEOUT
    except requests.exceptions.RequestException:
        return NO_DISPONIBLE, TMDB_MSG_CONNECTION

    if response.status_code == 200:
        return DISPONIBLE, TMDB_MSG_OK
    if response.status_code in (401, 403):
        return NO_DISPONIBLE, TMDB_MSG_AUTH
    return NO_DISPONIBLE, TMDB_MSG_HTTP


def _check_opensubtitles():
    """OpenSubtitles según su configuración real.

    - Sin OPENSUBTITLES_API_KEY: no configurado (la búsqueda real lo exige;
      routes/subtitles.py responde 401 sin ella).
    - API key + usuario + contraseña: se verifica con el login real
      POST /api/v1/login (mismo check que services/subtitles.py) →
      disponible si hay token; no disponible si falla.
    - Solo API key: la búsqueda real funciona con solo la clave, pero la
      descarga no; no hay login completo que verificar → disponible con
      mensaje accionable (no se afirma más de lo confirmado).
    """
    api_key = config.OPENSUBTITLES_API_KEY
    user = config.OPENSUBTITLES_USER
    password = config.OPENSUBTITLES_PASSWORD

    if not api_key:
        return NO_CONFIGURADO, OPENSUBTITLES_MSG_NOT_CONFIGURED

    if not (user and password):
        return DISPONIBLE, OPENSUBTITLES_MSG_KEY_ONLY

    headers = {
        "Api-Key": api_key,
        "User-Agent": OPENSUBTITLES_USER_AGENT,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    payload = {"username": user, "password": password}
    try:
        response = requests.post(
            OPENSUBTITLES_LOGIN_URL,
            headers=headers,
            json=payload,
            timeout=CHECK_TIMEOUT_SECONDS,
        )
    except requests.exceptions.Timeout:
        return NO_DISPONIBLE, OPENSUBTITLES_MSG_TIMEOUT
    except requests.exceptions.RequestException:
        return NO_DISPONIBLE, OPENSUBTITLES_MSG_CONNECTION

    if response.status_code in (401, 403):
        return NO_DISPONIBLE, OPENSUBTITLES_MSG_AUTH
    if response.status_code != 200:
        return NO_DISPONIBLE, OPENSUBTITLES_MSG_HTTP

    try:
        token = response.json().get("token")
    except ValueError:
        token = None
    if not token:
        return NO_DISPONIBLE, OPENSUBTITLES_MSG_NO_TOKEN
    return DISPONIBLE, OPENSUBTITLES_MSG_OK


def _check_deluge():
    """Deluge: no configurado sin DELUGE_URL + DELUGE_PASSWORD; disponible si auth.login da result=true."""
    if not config.DELUGE_URL or not config.DELUGE_PASSWORD:
        return NO_CONFIGURADO, DELUGE_MSG_NOT_CONFIGURED

    json_rpc_url = f"{config.DELUGE_URL}/json"
    payload = {"method": "auth.login", "params": [config.DELUGE_PASSWORD], "id": 1}
    try:
        response = requests.post(json_rpc_url, json=payload, timeout=CHECK_TIMEOUT_SECONDS)
    except requests.exceptions.Timeout:
        return NO_DISPONIBLE, DELUGE_MSG_TIMEOUT
    except requests.exceptions.RequestException:
        return NO_DISPONIBLE, DELUGE_MSG_CONNECTION

    if response.status_code != 200:
        return NO_DISPONIBLE, DELUGE_MSG_HTTP
    try:
        data = response.json()
    except ValueError:
        return NO_DISPONIBLE, DELUGE_MSG_HTTP
    if not isinstance(data, dict) or not data.get("result"):
        return NO_DISPONIBLE, DELUGE_MSG_AUTH
    return DISPONIBLE, DELUGE_MSG_OK


def _check_redis():
    """Redis: no configurado = almacenamiento local; configurado pero sin respuesta = no disponible."""
    redis_url = config.REDIS_URL
    if not redis_url:
        return NO_CONFIGURADO, REDIS_MSG_LOCAL

    try:
        import redis  # import local: la app funciona sin la librería redis
    except ImportError:
        return NO_DISPONIBLE, REDIS_MSG_NO_LIBRARY

    try:
        client = redis.Redis.from_url(
            redis_url,
            socket_connect_timeout=REDIS_TIMEOUT_SECONDS,
            socket_timeout=REDIS_TIMEOUT_SECONDS,
        )
        client.ping()
    except Exception:
        # Sin detalles del error: podría incluir la URL con credenciales.
        return NO_DISPONIBLE, REDIS_MSG_UNAVAILABLE

    return DISPONIBLE, REDIS_MSG_OK


def _run_check(name, fn):
    """Ejecuta una comprobación midiendo latencia; nunca propaga errores."""
    start = time.perf_counter()
    try:
        state, message = fn()
    except Exception:
        # Defensa en profundidad: cualquier fallo inesperado → no disponible,
        # mensaje seguro sin excepción ni traza. La app no cae.
        state, message = NO_DISPONIBLE, MSG_UNEXPECTED.format(name=name)
    latency_ms = round((time.perf_counter() - start) * 1000, 1)
    return {"name": name, "state": state, "latency_ms": latency_ms, "message": message}


def collect_status():
    """Estado actual de las 5 integraciones, con comprobaciones concurrentes con timeout.

    Cada comprobación tiene timeout propio (requests/socket) Y un límite duro
    de tiempo total por servicio: si no termina a tiempo se marca no disponible
    y no se espera; el hilo rezagado no bloquea la respuesta ni la app.
    """
    checks = [
        (PROWLARR_NAME, _check_prowlarr),
        (TMDB_NAME, _check_tmdb),
        (OPENSUBTITLES_NAME, _check_opensubtitles),
        (DELUGE_NAME, _check_deluge),
        (REDIS_NAME, _check_redis),
    ]

    hard_timeout = CHECK_TIMEOUT_SECONDS + RESULT_TIMEOUT_SLACK_SECONDS
    results = [None] * len(checks)
    pool = ThreadPoolExecutor(max_workers=len(checks))
    try:
        futures = {
            pool.submit(_run_check, name, fn): (index, name)
            for index, (name, fn) in enumerate(checks)
        }
        # Recolectar en orden de inserción; _run_check nunca lanza.
        for future, (index, name) in futures.items():
            try:
                results[index] = future.result(timeout=hard_timeout)
            except FuturesTimeoutError:
                # Límite duro por servicio: no se espera más.
                results[index] = {
                    "name": name,
                    "state": NO_DISPONIBLE,
                    "latency_ms": round(hard_timeout * 1000, 1),
                    "message": MSG_TIMEOUT.format(name=name),
                }
            except Exception:
                results[index] = {
                    "name": name,
                    "state": NO_DISPONIBLE,
                    "latency_ms": None,
                    "message": MSG_UNEXPECTED.format(name=name),
                }
    finally:
        # No esperar hilos rezagados; cancelar los que aún no arrancaron.
        pool.shutdown(wait=False, cancel_futures=True)

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "timeout_seconds": CHECK_TIMEOUT_SECONDS,
        "services": results,
    }
