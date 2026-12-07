"""Health endpoints used by VibeHub (liveness and readiness probes)."""
from flask import Blueprint, jsonify
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .db import db

bp = Blueprint("health", __name__)


@bp.route("/healthz")
@bp.route("/health")
def healthz():
    return jsonify({"status": "healthy"}), 200


@bp.route("/readyz")
def readyz():
    try:
        db.session.execute(text("SELECT 1"))
    except SQLAlchemyError:  # database not reachable yet
        return jsonify({"status": "not ready"}), 503
    return jsonify({"status": "ready"}), 200
