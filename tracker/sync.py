"""Le bot : récupère les nouvelles parties, télécharge les démos et les analyse.

Lancé par l'application (à intervalle régulier ou sur demande) dans un processus
séparé, ou à la main : python -m tracker.sync
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import db, demos, parser, stats, steam_api
from .config import ROOT, load_config

MAX_ATTEMPTS = 3
BATCH = 20


class BotError(Exception):
    pass


@contextmanager
def single_instance(path):
    """Verrou fichier : une seule synchro à la fois. Donne False si déjà prise."""
    handle = open(path, "a+b")
    try:
        try:
            if sys.platform == "win32":
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        yield True
    finally:
        handle.close()


def is_running(config):
    with single_instance(config.data_dir / "sync.lock") as free:
        return not free


def resolve_codes(config, codes):
    """Demande au bot Node les liens de démo. Renvoie {code: résultat}."""
    try:
        process = subprocess.run(
            [config.node_bin, str(ROOT / "bot" / "resolve.js"), *codes],
            capture_output=True, text=True, timeout=90 + 25 * len(codes),
            env={**os.environ, "DATA_DIR": str(config.data_dir)},
        )
        output, errors, status = process.stdout, process.stderr, process.returncode
    except FileNotFoundError:
        raise BotError("Node.js introuvable : installe-le ou règle NODE_BIN.") from None
    except subprocess.TimeoutExpired as exc:
        output = exc.stdout.decode() if isinstance(exc.stdout, bytes) else exc.stdout or ""
        errors, status = "Le bot Steam n'a pas répondu à temps.", 1
    results = {}
    for line in output.splitlines():
        if line.startswith("{"):
            item = json.loads(line)
            results[item["code"]] = item
    if not results and status != 0:
        lines = errors.strip().splitlines()
        message = next((l for l in lines if "Cannot find module" in l), None)
        if message:
            raise BotError('Bot non installé : lance "npm install" dans le dossier bot/.')
        raise BotError(lines[-1] if lines else "Le bot Steam a échoué.")
    return results


def _fail(config, match_id, message, expired=False):
    with db.connect(config.db_path) as conn:
        conn.execute(
            "UPDATE matches SET attempts = attempts + 1, error = ?, status = ? WHERE id = ?",
            (message[:300], "expired" if expired else "error", match_id),
        )


def analyze_file(config, row, source, played_at):
    """Décompresse, analyse et enregistre une démo. Renvoie True si ajoutée."""
    with tempfile.TemporaryDirectory(dir=config.data_dir) as workdir:
        demo = Path(workdir) / "match.dem"
        sha256 = demos.unpack(source, demo)
        with db.connect(config.db_path) as conn:
            twin = conn.execute(
                "SELECT id, source FROM matches WHERE demo_sha256 = ? AND id != ?",
                (sha256, row["id"]),
            ).fetchone()
            if twin and row["source"] == "upload":
                conn.execute("DELETE FROM matches WHERE id = ?", (row["id"],))
                return False
        analysis = stats.analyze(parser.read_demo(demo), config.steam_id)
        with db.connect(config.db_path) as conn:
            if twin:  # déjà envoyée à la main : la version Steam (datée) la remplace
                conn.execute("DELETE FROM matches WHERE id = ?", (twin["id"],))
            db.save_analysis(conn, row["id"], analysis, sha256, played_at)
        if config.keep_demos:
            config.demos_dir.mkdir(exist_ok=True)
            demo.replace(config.demos_dir / f"{row['id']}.dem")
    return True


def process_uploads(config):
    added = 0
    with db.connect(config.db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM matches WHERE source = 'upload' AND status = 'pending'"
        ).fetchall()
    for row in rows:
        source = config.inbox_dir / row["file_name"]
        try:
            added += analyze_file(config, row, source, row["played_at"] or row["added_at"])
        except (parser.DemoError, demos.DownloadError, stats.PlayerNotFound, OSError) as exc:
            _fail(config, row["id"], str(exc))
        except Exception as exc:  # une démo inattendue ne doit pas bloquer les autres
            _fail(config, row["id"], f"Analyse impossible ({type(exc).__name__}: {exc})")
        source.unlink(missing_ok=True)
    return added


def fetch_new_codes(config):
    with db.connect(config.db_path) as conn:
        auth_code = db.get_setting(conn, "auth_code")
        last_code = db.get_setting(conn, "last_share_code")
    if not (config.steam_api_key and auth_code and last_code):
        return 0
    found = 0
    for code in steam_api.next_share_codes(
        config.steam_api_key, config.steam_id, auth_code, last_code
    ):
        # Enregistré au fur et à mesure : une coupure ne fait rien perdre.
        with db.connect(config.db_path) as conn:
            found += db.add_share_code(conn, code)
            db.set_setting(conn, "last_share_code", code)
    return found


def process_share_codes(config, resolve=resolve_codes):
    with db.connect(config.db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM matches WHERE source = 'steam' AND status IN ('pending', 'error') "
            "AND attempts < ? ORDER BY id DESC LIMIT ?",
            (MAX_ATTEMPTS, BATCH),
        ).fetchall()
    if not rows:
        return 0
    results = resolve(config, [row["share_code"] for row in rows])
    added = 0
    for row in rows:
        result = results.get(row["share_code"])
        if result is None:
            continue
        if "url" not in result:
            # Sans réponse après plusieurs essais, la partie est trop ancienne.
            gone = result["error"] != "timeout" or row["attempts"] + 1 >= MAX_ATTEMPTS
            _fail(config, row["id"], "Pas de démo disponible pour cette partie.", expired=gone)
            continue
        played_at = None
        if result.get("matchtime"):
            played_at = datetime.fromtimestamp(result["matchtime"], timezone.utc).isoformat()
        try:
            with tempfile.TemporaryDirectory(dir=config.data_dir) as workdir:
                archive = Path(workdir) / "demo.download"
                demos.download(result["url"], archive)
                added += analyze_file(config, row, archive, played_at or row["added_at"])
        except demos.DemoUnavailable as exc:
            _fail(config, row["id"], str(exc), expired=True)
        except Exception as exc:
            _fail(config, row["id"], str(exc) or type(exc).__name__)
    return added


def run(config):
    db.init(config.db_path)
    messages = []
    with db.connect(config.db_path) as conn:
        db.set_setting(conn, "last_sync_at", db.now_iso())
        db.set_setting(conn, "last_sync_message", "Synchro en cours…")
    if not config.steam_id:
        messages.append("STEAM_ID manquant dans le fichier .env.")
    else:
        added = process_uploads(config)
        try:
            fetch_new_codes(config)
        except steam_api.SteamError as exc:
            messages.append(str(exc))
        try:
            added += process_share_codes(config)
        except BotError as exc:
            messages.append(str(exc))
        messages.insert(0, f"{added} partie(s) ajoutée(s).")
    message = " ".join(messages)
    with db.connect(config.db_path) as conn:
        db.set_setting(conn, "last_sync_message", message)
    return message


def is_due(config):
    db.init(config.db_path)
    with db.connect(config.db_path) as conn:
        last = db.get_setting(conn, "last_sync_at")
        queued = conn.execute(
            "SELECT 1 FROM matches WHERE source = 'upload' AND status = 'pending'"
        ).fetchone()
    if queued or not last:
        return True
    elapsed = datetime.now(timezone.utc) - datetime.fromisoformat(last)
    return elapsed >= timedelta(minutes=config.sync_interval_minutes)


def main(argv=None):
    args = argparse.ArgumentParser(description="Synchronise les parties CS2.")
    args.add_argument("--if-due", action="store_true", help="seulement si l'intervalle est écoulé")
    options = args.parse_args(argv)
    config = load_config()
    with single_instance(config.data_dir / "sync.lock") as free:
        if not free:
            print("Une synchro est déjà en cours.")
            return
        if options.if_due and not is_due(config):
            return
        print(run(config))
        # Fichiers envoyés pendant la synchro.
        db.init(config.db_path)
        process_uploads(config)


if __name__ == "__main__":
    main()
