"""Autenticación de sesión para la interfaz web."""

import hmac
import secrets
from urllib.parse import urlsplit

from flask import Blueprint, jsonify, request, session

import config
from extensions import limiter

auth_bp = Blueprint("auth", __name__)


def _same_origin_request():
    """Rechaza formularios o fetches originados desde otro origen."""
    origin = request.headers.get("Origin")
    if not origin:
        return True
    try:
        parsed = urlsplit(origin)
        return (
            parsed.scheme.lower() == request.scheme.lower()
            and parsed.netloc.lower() == request.host.lower()
        )
    except ValueError:
        return False


@auth_bp.route("/api/auth/session", methods=["POST"])
@limiter.limit("5 per minute")
def create_session():
    if not _same_origin_request():
        return jsonify({"error": "Solicitud no permitida."}), 403

    data = request.get_json(silent=True)
    token = data.get("token") if isinstance(data, dict) else request.form.get("token")
    if (
        not config.API_SECRET_TOKEN
        or not isinstance(token, str)
        or not token
        or len(token) > 4096
    ):
        return jsonify({"error": "Credencial inválida."}), 401

    try:
        valid = hmac.compare_digest(
            token.encode("utf-8"), config.API_SECRET_TOKEN.encode("utf-8")
        )
    except (UnicodeEncodeError, TypeError):
        valid = False

    if not valid:
        return jsonify({"error": "Credencial inválida."}), 401

    session.clear()
    session["api_authenticated"] = True
    session["api_token"] = secrets.token_urlsafe(32)
    return "", 204


@auth_bp.route("/api/auth/logout", methods=["POST"])
def logout():
    if not _same_origin_request():
        return jsonify({"error": "Solicitud no permitida."}), 403
    session.clear()
    return "", 204
