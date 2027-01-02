"""Flask entry point. Run locally with python app.py or import app for WSGI."""

import json
import os
import secrets
from pathlib import Path

from flask import Flask, abort, jsonify, redirect, render_template, request, session, url_for
from werkzeug.exceptions import HTTPException
from werkzeug.security import generate_password_hash

import storage
from api import Services, api, service
from market import market, latest_listings
from services.location_service import ROOT
from services.prediction_service import BASES, BUILT, CATEGORIES, DETACHED, HOMES, SQFT, USES

BUILD_VERSION = "2026.12.28-discovery.3"


def local_secret(instance_path):
    path = Path(instance_path) / "session.key"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        return path.read_text(encoding="ascii")
    with os.fdopen(descriptor, "w", encoding="ascii") as target:
        secret = secrets.token_hex(32)
        target.write(secret)
    return secret


def create_app(config=None):
    app = Flask(__name__)
    production = os.environ.get("ESTATEWISE_ENV") == "production"
    secret = os.environ.get("ESTATEWISE_SECRET_KEY")
    if production and (not secret or len(secret) < 32):
        raise RuntimeError("Set ESTATEWISE_SECRET_KEY to a strong random secret before production startup.")
    app.config.from_mapping(
        SECRET_KEY=secret,
        DATABASE_URL=os.environ.get("DATABASE_URL"),
        DATABASE=os.environ.get("ESTATEWISE_DATABASE", str(Path(app.instance_path) / "estatewise.sqlite3")),
        MAX_CONTENT_LENGTH=64 * 1024,
        SESSION_COOKIE_NAME="estatewise_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=production,
        DEBUG=False,
    )
    if config:
        app.config.update(config)
        if "DATABASE" in config and "DATABASE_URL" not in config:
            app.config["DATABASE_URL"] = None
    if not app.config["SECRET_KEY"]:
        app.config["SECRET_KEY"] = local_secret(app.instance_path)
    app.extensions["estate_services"] = Services()
    app.jinja_env.globals["build_version"] = BUILD_VERSION
    app.teardown_appcontext(storage.close)
    app.register_blueprint(api)
    app.register_blueprint(market)
    app.config["MARKET_DUMMY_HASH"] = generate_password_hash(secrets.token_urlsafe(32))

    @app.after_request
    def response_headers(response):
        response.headers["X-EstateWise-Build"] = BUILD_VERSION
        if not request.path.startswith("/static/") and request.path != "/service-worker.js":
            response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' https://tile.openstreetmap.org; style-src 'self'; script-src 'self'; "
            "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        )
        return response

    @app.errorhandler(HTTPException)
    def http_error(error):
        if request.path.startswith("/api/"):
            message = error.description if error.code < 500 or error.code == 503 else "The request could not be completed."
            return jsonify(error=message), error.code
        language = session.get("lang", "en")
        labels = app.extensions["estate_translations"] if language == "te" else {}
        return render_template("error.html", code=error.code, page="error", lang=language, labels=labels,
                               csrf=session.get("csrf", ""), categories={},
                               t=lambda value: labels.get(value, value)), error.code

    translations = json.loads((ROOT / "translations_te.json").read_text(encoding="utf-8"))
    app.extensions["estate_translations"] = translations
    pages = {"/": "home", "/find": "find", "/estimate": "estimate", "/compare": "compare",
             "/history": "history", "/forecast": "forecast", "/saved": "saved",
             "/about": "about", "/data": "data", "/decision": "decision"}

    def page(property_id=None):
        if request.args.get("lang") in ("en", "te"):
            session["lang"] = request.args["lang"]
            query = request.args.to_dict()
            query.pop("lang")
            for key in request.view_args or {}:
                query.pop(key, None)
            return redirect(url_for(request.endpoint, **(request.view_args or {}), **query), code=303)
        if "owner" not in session:
            session["owner"] = secrets.token_urlsafe(24)
            session["csrf"] = secrets.token_urlsafe(32)
        metadata_path = ROOT / "models/model_metadata.json"
        metadata = json.loads(metadata_path.read_text(encoding="utf-8-sig")) if metadata_path.is_file() else None
        categories = {
            name: dict(bases=sorted(BASES[name]), residential=name in HOMES, built=name in BUILT,
                       detached=name in DETACHED, use=USES.get(name))
            for name in CATEGORIES
        }
        if property_id is not None:
            try:
                service("recommendations").property(property_id)
            except ValueError:
                abort(404)
        language = session.get("lang", "en")
        labels = translations if language == "te" else {}
        template = "decision.html" if request.endpoint == "decision" else "portal.html"
        return render_template(template, featured=latest_listings() if request.endpoint == "home" else [],
                               page=request.endpoint, property_id=property_id,
                               csrf=session["csrf"], categories=categories, units=SQFT, metadata=metadata,
                               lang=language, labels=labels, t=lambda value: labels.get(value, value),
                               selected_category=request.args.get("category", "Apartments"))

    for path, name in pages.items():
        app.add_url_rule(path, endpoint=name, view_func=page)
    app.add_url_rule("/property/<property_id>", endpoint="property_page", view_func=page)

    @app.get("/manifest.webmanifest")
    def manifest():
        response = app.send_static_file("pwa/manifest.webmanifest")
        response.mimetype = "application/manifest+json"
        return response

    @app.get("/service-worker.js")
    def worker():
        response = app.send_static_file("pwa/service-worker.js")
        response.headers["Cache-Control"] = "no-cache"
        return response

    @app.get("/api/status")
    def status():
        return jsonify(status="success", message="EstateWise AI Backend Connected Successfully!", build=BUILD_VERSION)

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
