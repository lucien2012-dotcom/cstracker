"""Application Flask : connexion Steam, API JSON, fichiers statiques et bot périodique."""
import secrets
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from functools import wraps

from flask import Flask, abort, jsonify, redirect, request, send_from_directory, session
from werkzeug.middleware.proxy_fix import ProxyFix

from . import auth, db, demos, steam_api, sync, views
from .config import ROOT, load_config

MAX_UPLOAD = 1024 ** 3


def spawn_sync(if_due=False):
    command = [sys.executable, "-m", "tracker.sync"] + (["--if-due"] if if_due else [])
    process = subprocess.Popen(command, cwd=ROOT)
    threading.Thread(target=process.wait, daemon=True).start()


def start_scheduler(config):
    def loop():
        while True:
            try:
                if sync.is_due(config) and not sync.is_running(config):
                    spawn_sync(if_due=True)
            except Exception as exc:  # le bot ne doit jamais mourir sur une erreur
                print(f"Planificateur : {exc}", file=sys.stderr)
            time.sleep(60)

    threading.Thread(target=loop, daemon=True, name="scheduler").start()


def create_app(config=None, scheduler=True):
    config = config or load_config()
    db.init(config.db_path)
    config.inbox_dir.mkdir(exist_ok=True)

    app = Flask(__name__, static_folder=str(ROOT / "static"), static_url_path="/static")
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)
    app.config.update(
        SECRET_KEY=config.secret_key,
        SESSION_COOKIE_NAME="cstracker_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=config.base_url.startswith("https://"),
        PERMANENT_SESSION_LIFETIME=30 * 24 * 3600,
        MAX_CONTENT_LENGTH=MAX_UPLOAD,
    )
    app.config["TRACKER"] = config

    def base_url():
        return config.base_url or request.url_root.rstrip("/")

    def is_owner():
        return bool(config.steam_id) and session.get("steam_id") == config.steam_id

    def api(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if not is_owner():
                return jsonify(error="Connexion requise."), 401
            # Un autre site ne peut pas ajouter cet en-tête : protection CSRF.
            if request.method != "GET" and request.headers.get("X-Requested-With") != "cstracker":
                abort(403)
            return view(*args, **kwargs)

        return wrapper

    @app.after_request
    def security_headers(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; base-uri 'self'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/")
    def index():
        return send_from_directory(app.static_folder, "index.html")

    @app.get("/design/<path:name>")
    def design(name):
        return send_from_directory(ROOT / "design", name)

    @app.get("/auth/login")
    def login():
        if not config.steam_id:
            return "STEAM_ID manquant dans le fichier .env.", 500
        session["state"] = secrets.token_urlsafe(16)
        return_to = f"{base_url()}/auth/callback?state={session['state']}"
        return redirect(auth.login_url(return_to, base_url() + "/"))

    @app.get("/auth/callback")
    def callback():
        state = session.pop("state", None)
        if not state or request.args.get("state") != state:
            return "Connexion expirée, recommence.", 400
        steam_id = auth.verify(request.args.to_dict(), f"{base_url()}/auth/callback?state={state}")
        if not steam_id:
            return "Steam n'a pas confirmé la connexion.", 403
        if steam_id != config.steam_id:
            return "Ce tracker est privé.", 403
        session.clear()
        session.permanent = True
        session["steam_id"] = steam_id
        return redirect(base_url() + "/")

    @app.post("/auth/logout")
    @api
    def logout():
        session.clear()
        return jsonify(ok=True)

    @app.get("/api/me")
    def me():
        return jsonify(logged_in=is_owner())

    @app.get("/api/stats")
    @api
    def overview():
        return jsonify(views.overview(config, request.args.get("map") or None))

    @app.get("/api/matches/<int:match_id>")
    @api
    def match(match_id):
        detail = views.match_detail(config, match_id)
        return jsonify(detail) if detail else (jsonify(error="Partie inconnue."), 404)

    @app.get("/api/status")
    @api
    def status():
        with db.connect(config.db_path) as conn:
            auth_code = db.get_setting(conn, "auth_code")
            info = {
                "share_code": db.get_setting(conn, "last_share_code"),
                "auth_code_set": bool(auth_code),
                "last_sync_at": db.get_setting(conn, "last_sync_at"),
                "last_sync_message": db.get_setting(conn, "last_sync_message"),
            }
        info.update(
            api_key_set=bool(config.steam_api_key),
            bot_logged_in=(config.data_dir / "bot_refresh_token").is_file(),
            running=sync.is_running(config),
            interval=config.sync_interval_minutes,
            **views.queue(config),
        )
        return jsonify(info)

    @app.post("/api/settings")
    @api
    def settings():
        body = request.get_json(silent=True) or {}
        auth_code = str(body.get("auth_code") or "").strip().upper()
        share_code = str(body.get("share_code") or "").strip()
        if share_code.startswith("steam://"):  # lien « match » copié depuis CS2
            share_code = "CSGO" + share_code.split("CSGO", 1)[-1]
        if auth_code and not steam_api.AUTH_CODE_RE.match(auth_code):
            return jsonify(error="Code d'authentification : format XXXX-XXXXX-XXXX."), 400
        if share_code and not steam_api.SHARE_CODE_RE.match(share_code):
            return jsonify(error="Code de partage : format CSGO-xxxxx-xxxxx-xxxxx-xxxxx-xxxxx."), 400
        with db.connect(config.db_path) as conn:
            if auth_code:
                db.set_setting(conn, "auth_code", auth_code)
            if share_code and share_code != db.get_setting(conn, "last_share_code"):
                db.add_share_code(conn, share_code)
                db.set_setting(conn, "last_share_code", share_code)
        return jsonify(ok=True)

    @app.post("/api/sync")
    @api
    def sync_now():
        if sync.is_running(config):
            return jsonify(ok=True, already_running=True)
        spawn_sync()
        return jsonify(ok=True)

    @app.post("/api/upload")
    @api
    def upload():
        file = request.files.get("demo")
        name = (file.filename or "").lower() if file else ""
        if not name.endswith(demos.EXTENSIONS):
            return jsonify(error="Fichier attendu : .dem, .dem.bz2, .dem.gz ou .dem.zst."), 400
        played_at = None
        modified = request.form.get("modified", "")
        if modified.isdigit():
            try:
                played_at = datetime.fromtimestamp(
                    int(modified) / 1000, timezone.utc).isoformat(timespec="seconds")
            except (OverflowError, OSError, ValueError):
                pass
        stored = uuid.uuid4().hex  # le nom d'origine n'est jamais utilisé comme chemin
        file.save(config.inbox_dir / stored)
        with db.connect(config.db_path) as conn:
            db.add_upload(conn, stored, played_at)
        if not sync.is_running(config):
            spawn_sync()
        return jsonify(ok=True)

    @app.errorhandler(413)
    def too_large(_error):
        return jsonify(error="Fichier trop gros (1 Go maximum)."), 413

    if scheduler and config.sync_interval_minutes > 0:
        start_scheduler(config)
    return app
