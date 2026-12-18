"""Deployment invariants for the optional tour, offline cache and public entry."""
from pathlib import Path
import pytest
from app import BUILD_VERSION, create_app


def test_secure_release(monkeypatch, tmp_path):
    monkeypatch.setenv("ESTATEWISE_ENV", "production")
    monkeypatch.delenv("ESTATEWISE_SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError):
        create_app()
    monkeypatch.setenv("ESTATEWISE_SECRET_KEY", "fictional-test-only-" * 3)
    app = create_app({"DATABASE": tmp_path / "release.sqlite3"})
    assert app.config["SESSION_COOKIE_SECURE"] and app.config["SESSION_COOKIE_HTTPONLY"]
    assert not app.debug
    client = app.test_client()
    response = client.get("/", base_url="https://localhost")
    assert response.status_code == 200
    assert response.headers["X-EstateWise-Build"] == BUILD_VERSION
    assert "unsafe-inline" not in response.headers["Content-Security-Policy"]
    body = response.get_data(as_text=True)
    assert 'id="tutorial-replay"' in body and '/static/js/tutorial.js' in body
    assert 'src="/static/js/architecture-3d.js"' not in body
    assert 'data-module="/static/js/architecture-3d.js"' in body
    assert body.count('class="category-card"') == 6
    worker = client.get("/service-worker.js").get_data(as_text=True)
    assert BUILD_VERSION in worker
    assets = worker.split("const ASSETS = new Set([")[1].split("]);")[0]
    for path in ("/login", "/register", "/moderation", "/api/", "/listing/", "/my-properties"):
        assert path not in assets
    for filename in ("blue.css", "tutorial.css", "tutorial.js"):
        assert filename in assets and filename in body


def test_home_assets():
    folder = Path(__file__).resolve().parents[1] / "static" / "images"
    data = [(folder / "estate" / f"{stem}-640.webp").read_bytes() for stem in
            ("farm", "apartment", "commercial", "house", "plot", "villa")]
    assert len(set(data)) == 6
    assert all(raw[8:12] == b"WEBP" for raw in data)
