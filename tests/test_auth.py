import importlib, os, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))


def load(monkeypatch, tmp_path, **env):
    for k in ("APP_PASSWORD", "HTTPS_ONLY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.db"))
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    import app.db, app.main
    importlib.reload(app.db)
    return importlib.reload(app.main)


def test_public_requires_password(monkeypatch, tmp_path):
    import pytest
    with pytest.raises(RuntimeError):
        load(monkeypatch, tmp_path, HTTPS_ONLY="1")


def test_login_lockout_and_headers(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    m = load(monkeypatch, tmp_path, APP_PASSWORD="s3cret-한글")
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    c = TestClient(m.app)
    r = c.get("/", follow_redirects=False)
    assert r.status_code == 303 and r.headers["x-robots-tag"].startswith("noindex")
    assert c.post("/login", data={"password": "s3cret-한글"}, follow_redirects=False).status_code == 303   # 한글 비번도 OK
    assert c.get("/").status_code == 200
    c2 = TestClient(m.app)
    for _ in range(8):
        assert c2.post("/login", data={"password": "bad"}).status_code == 200
    assert c2.post("/login", data={"password": "s3cret-한글"}).status_code == 429    # 잠금 중엔 맞는 비번도 거부
