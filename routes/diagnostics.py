"""Rutas de diagnóstico de integraciones (Fase 1).

- GET /api/internal/status : JSON seguro con el estado de Prowlarr, TMDB,
  OpenSubtitles, Deluge y Redis. Protegido con los patrones de seguridad
  existentes: token opcional API_SECRET_TOKEN (X-Api-Token / Authorization
  Bearer, comparación en tiempo constante) o token aleatorio por sesión.
  Nunca expone secretos, credenciales, URLs sensibles, respuestas completas
  ni trazas. Las comprobaciones tienen timeout y no bloquean otras rutas;
  ningún error tumba la app.
- GET /diagnostico : página sencilla de diagnóstico (no muestra valores de
  variables de entorno; los datos se cargan de forma asíncrona desde el
  endpoint protegido).
"""

import hmac
import secrets

from flask import Blueprint, jsonify, render_template, request, session

import config
from extensions import limiter
from services.diagnostics import collect_status

diagnostics_bp = Blueprint("diagnostics", __name__)


def _extraer_token_pedido():
    """Token enviado en X-Api-Token o Authorization: Bearer (mismo patrón que Deluge)."""
    token = request.headers.get("X-Api-Token") or request.headers.get(
        "Authorization", ""
    )
    if token.startswith("Bearer "):
        token = token[7:].strip()
    return token


def _is_authorized():
    """True si hay token de sesión válido o, con API_SECRET_TOKEN configurado, el secreto correcto.

    Misma lógica que routes/deluge.py::_is_authorized + el wrapper de sesión
    de app.py: token por sesión aceptado; si API_SECRET_TOKEN está vacío no se
    exige nada (patrón existente de la app); comparación con hmac.compare_digest.
    """
    recibido = _extraer_token_pedido()

    # Token de una sesión que ya completó el login cuando hay secreto configurado.
    esperado_sesion = session.get("api_token")
    if (
        session.get("api_authenticated") is True
        and esperado_sesion
        and recibido
    ):
        try:
            if hmac.compare_digest(
                recibido.encode("utf-8"), esperado_sesion.encode("utf-8")
            ):
                return True
        except Exception:
            pass

    # Secreto estático opcional (API_SECRET_TOKEN), nunca se envía al navegador.
    if not config.API_SECRET_TOKEN:
        return True

    try:
        return hmac.compare_digest(
            recibido.encode("utf-8"), config.API_SECRET_TOKEN.encode("utf-8")
        )
    except Exception:
        return False


@diagnostics_bp.route("/api/internal/status", methods=["GET"])
@limiter.limit("30 per minute")
def internal_status():
    """Estado interno seguro de las integraciones; siempre responde JSON."""
    if not _is_authorized():
        return jsonify({"error": "No autorizado para ver el diagnóstico."}), 403

    try:
        payload = collect_status()
    except Exception:
        # Defensa en profundidad: ni un fallo inesperado tumba la app ni
        # filtra detalles. Los errores individuales ya se capturan por servicio.
        payload = {
            "generated_at": None,
            "timeout_seconds": None,
            "services": [],
            "error": "No se pudo recopilar el diagnóstico; la aplicación sigue disponible.",
        }

    return jsonify(payload)


@diagnostics_bp.route("/diagnostico", methods=["GET"])
def diagnostico_page():
    """Página sencilla de diagnóstico. No muestra valores de entorno."""
    if config.API_SECRET_TOKEN and session.get("api_authenticated") is not True:
        session.pop("api_token", None)
        return render_template("auth.html")
    if not session.get("api_token"):
        session["api_token"] = secrets.token_urlsafe(32)
    return render_template("diagnostico.html", api_token=session["api_token"])
