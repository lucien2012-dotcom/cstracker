import bz2
import io

import pytest
from factory import ME, two_round_match

from tracker import auth, db, demos, parser, steam_api, sync, web
from tracker.config import load_config

CODE = "CSGO-aaaaa-bbbbb-ccccc-ddddd-eeeee"
NEXT = "CSGO-fffff-ggggg-hhhhh-iiiii-jjjjj"
POST = {"X-Requested-With": "cstracker"}


class Response:
    def __init__(self, status=200, body=None, text="", content=b""):
        self.status_code, self.body, self.text, self.content = status, body, text, content

    def json(self):
        return self.body

    def iter_content(self, size):
        yield self.content

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


@pytest.fixture
def config(tmp_path):
    env = {"DATA_DIR": str(tmp_path), "STEAM_ID": ME, "STEAM_API_KEY": "CLE-SECRETE",
           "SYNC_INTERVAL_MINUTES": "30"}
    return load_config(env_file=tmp_path / "absent", environ=env)


@pytest.fixture
def app(config, monkeypatch):
    spawned = []
    monkeypatch.setattr(web, "spawn_sync", lambda if_due=False: spawned.append(1))
    application = web.create_app(config, scheduler=False)
    application.spawned = spawned
    return application


@pytest.fixture
def client(app):
    client = app.test_client()
    with client.session_transaction() as session:
        session["steam_id"] = ME
    return client


def test_api_is_private(app):
    anonymous = app.test_client()
    for url in ("/api/stats", "/api/status", "/api/matches/1"):
        assert anonymous.get(url).status_code == 401
    assert anonymous.post("/api/sync", headers=POST).status_code == 401
    with anonymous.session_transaction() as session:
        session["steam_id"] = "76561198999999999"
    assert anonymous.get("/api/stats").status_code == 401


def test_post_requires_header(client):
    assert client.post("/api/sync").status_code == 403
    assert client.post("/api/sync", headers=POST).status_code == 200


def test_static_files(client):
    for url in ("/", "/static/app.js", "/static/format.js", "/design/tokens.css"):
        assert client.get(url).status_code == 200
    assert client.get("/design/../.env").status_code == 404


def test_steam_login(app, monkeypatch):
    client = app.test_client()
    location = client.get("/auth/login").headers["Location"]
    assert location.startswith(auth.OPENID_URL)
    with client.session_transaction() as session:
        state = session["state"]
    monkeypatch.setattr(auth, "verify", lambda args, return_to: "76561198999999999")
    assert client.get(f"/auth/callback?state={state}").status_code == 403
    client.get("/auth/login")
    assert client.get("/auth/callback?state=faux").status_code == 400
    client.get("/auth/login")
    with client.session_transaction() as session:
        state = session["state"]
    monkeypatch.setattr(auth, "verify", lambda args, return_to: ME)
    assert client.get(f"/auth/callback?state={state}").status_code == 302
    assert client.get("/api/stats").status_code == 200


def test_openid_verify():
    claimed = f"https://steamcommunity.com/openid/id/{ME}"
    args = {"openid.mode": "id_res", "openid.op_endpoint": auth.OPENID_URL,
            "openid.return_to": "http://x/cb", "openid.claimed_id": claimed,
            "openid.identity": claimed,
            "openid.signed": "op_endpoint,claimed_id,identity,return_to,response_nonce"}
    valid = lambda *a, **k: Response(text="ns:x\nis_valid:true\n")
    invalid = lambda *a, **k: Response(text="is_valid:false")
    assert auth.verify(args, "http://x/cb", post=valid) == ME
    assert auth.verify(args, "http://x/cb", post=invalid) is None
    assert auth.verify(args, "http://autre/cb", post=valid) is None
    assert auth.verify({**args, "openid.signed": "claimed_id"}, "http://x/cb", post=valid) is None


def test_settings(client, config):
    assert client.post("/api/settings", json={"auth_code": "x"}, headers=POST).status_code == 400
    body = {"auth_code": "ab12-cde34-fg56", "share_code": f"steam://rungame/730/x/+csgo_download_match%20{CODE}"}
    assert client.post("/api/settings", json=body, headers=POST).status_code == 200
    status = client.get("/api/status").get_json()
    assert status["share_code"] == CODE and status["auth_code_set"]
    assert status["counts"] == {"pending": 1}
    assert "CLE-SECRETE" not in str(status) and "AB12" not in str(status)


def test_next_share_codes():
    answers = iter([Response(body={"result": {"nextcode": NEXT}}), Response(202)])
    found = list(steam_api.next_share_codes(
        "k", ME, "a", CODE, pause=0, get=lambda *a, **k: next(answers)))
    assert found == [NEXT]
    with pytest.raises(steam_api.SteamError, match="authentification"):
        list(steam_api.next_share_codes("k", ME, "a", CODE, get=lambda *a, **k: Response(403)))


def test_download_refuses_other_hosts(tmp_path):
    for url in ("http://exemple.com/x.dem.bz2", "file:///etc/passwd", "http://valve.net.evil.com/x"):
        with pytest.raises(demos.DownloadError):
            demos.download(url, tmp_path / "x")


def test_share_code_to_stats(config, client, monkeypatch):
    """Code de partage → lien → téléchargement → analyse → API."""
    with db.connect(config.db_path) as conn:
        db.add_share_code(conn, CODE)
    original = demos.download
    monkeypatch.setattr(demos, "download", lambda url, dest: original(
        url, dest, get=lambda *a, **k: Response(content=bz2.compress(b"demo"))))
    monkeypatch.setattr(parser, "read_demo", lambda path: two_round_match())

    resolve = lambda cfg, codes: {CODE: {"code": CODE, "matchtime": 1_790_000_000,
                                         "url": "http://replay1.valve.net/730/x.dem.bz2"}}
    assert sync.process_share_codes(config, resolve=resolve) == 1
    assert sync.process_share_codes(config, resolve=resolve) == 0

    data = client.get("/api/stats").get_json()
    assert data["total"]["matches"] == 1
    assert data["total"]["sides"]["CT"]["kills"] == 2
    assert data["total"]["sides"]["all"]["rounds"] == 2
    assert data["matches"][0]["played_at"].startswith("2026-")
    assert data["maps"][0]["map"] == "de_mirage"
    detail = client.get(f"/api/matches/{data['matches'][0]['id']}").get_json()
    assert len(detail["rounds"]) == 2 and detail["scoreboard"][0]["me"]
    assert client.get("/api/stats?map=de_nuke").get_json()["total"]["matches"] == 0


def test_expired_demo(config):
    db.init(config.db_path)
    with db.connect(config.db_path) as conn:
        db.add_share_code(conn, CODE)
    resolve = lambda cfg, codes: {CODE: {"code": CODE, "error": "no_demo"}}
    sync.process_share_codes(config, resolve=resolve)
    with db.connect(config.db_path) as conn:
        assert conn.execute("SELECT status FROM matches").fetchone()[0] == "expired"


def test_upload_and_duplicate(app, client, config, monkeypatch):
    monkeypatch.setattr(parser, "read_demo", lambda path: two_round_match())
    assert client.post("/api/upload", data={"demo": (io.BytesIO(b"x"), "a.exe")},
                       headers=POST).status_code == 400
    for _ in range(2):
        response = client.post(
            "/api/upload", headers=POST,
            data={"demo": (io.BytesIO(b"demo"), "../../a.dem"), "modified": "1790000000000"})
        assert response.status_code == 200
        sync.process_uploads(config)
    assert app.spawned
    assert list(config.inbox_dir.iterdir()) == []
    assert client.get("/api/stats").get_json()["total"]["matches"] == 1


def test_run_without_anything_configured(config):
    assert sync.run(config) == "0 partie(s) ajoutée(s)."
    assert not sync.is_due(config)


def test_single_instance(config):
    with sync.single_instance(config.data_dir / "sync.lock") as first:
        assert first and sync.is_running(config)
    assert not sync.is_running(config)


def test_missing_bot_is_reported(config):
    db.init(config.db_path)
    with db.connect(config.db_path) as conn:
        db.add_share_code(conn, CODE)
    assert "npm run login" in sync.run(config)
