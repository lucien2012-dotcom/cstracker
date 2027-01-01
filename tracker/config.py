"""Configuration lue dans l'environnement et le fichier .env (jamais commité)."""
import os
import secrets
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _read_env_file(path):
    values = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key.strip()] = value
    return values


def _secret_key(data_dir):
    """Clé de session générée au premier lancement et gardée hors git."""
    path = data_dir / "secret_key"
    try:
        with open(path, "x", encoding="ascii") as handle:
            handle.write(secrets.token_hex(32))
        os.chmod(path, 0o600)
    except FileExistsError:
        pass
    return path.read_text(encoding="ascii").strip()


@dataclass
class Config:
    data_dir: Path
    steam_id: str
    steam_api_key: str
    secret_key: str
    base_url: str
    sync_interval_minutes: int
    keep_demos: bool
    node_bin: str

    @property
    def db_path(self):
        return self.data_dir / "tracker.db"

    @property
    def inbox_dir(self):
        return self.data_dir / "inbox"

    @property
    def demos_dir(self):
        return self.data_dir / "demos"


def load_config(env_file=None, environ=None):
    environ = os.environ if environ is None else environ
    values = _read_env_file(Path(env_file) if env_file else ROOT / ".env")
    values.update(environ)

    data_dir = Path(values.get("DATA_DIR") or ROOT / "data").resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    return Config(
        data_dir=data_dir,
        steam_id=values.get("STEAM_ID", "").strip(),
        steam_api_key=values.get("STEAM_API_KEY", "").strip(),
        secret_key=values.get("SECRET_KEY") or _secret_key(data_dir),
        base_url=values.get("BASE_URL", "").strip().rstrip("/"),
        sync_interval_minutes=int(values.get("SYNC_INTERVAL_MINUTES") or 30),
        keep_demos=values.get("KEEP_DEMOS", "").lower() in ("1", "true", "yes", "oui"),
        node_bin=values.get("NODE_BIN") or "node",
    )
