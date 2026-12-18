import pytest
from app import create_app


@pytest.fixture
def client(tmp_path):
    return create_app({"TESTING": True, "DATABASE": tmp_path / "saved.sqlite3"}).test_client()


@pytest.mark.parametrize("path", ["/", "/find", "/estimate", "/compare", "/history", "/forecast", "/saved", "/about", "/data", "/property/SYN-PROP-04668"])
def test_separate_pages(client, path):
    page = client.get(path)
    assert page.status_code == 200
    assert b'<main id="app"' in page.data
    assert page.headers["Cache-Control"] == "no-store"


def test_language_is_persisted_without_translating_values(client):
    page = client.get("/find?category=Apartments&lang=te", follow_redirects=True)
    assert page.request.path == "/find"
    assert b'lang="te"' in page.data
    assert "ఆస్తిని వెతకండి".encode() in page.data
    assert b'value="Apartments"' in page.data
    assert b'lang="te"' in client.get("/estimate").data
    assert b'lang="en"' in client.get("/?lang=en", follow_redirects=True).data


def test_detail_and_pwa(client):
    result = client.get("/api/properties/SYN-PROP-04668").json
    assert result["asking_price_inr"] == 1467600
    assert result["estimate"]["data_type"] == "synthetic_demo"
    assert client.get("/api/properties/no-such-property").status_code == 404
    assert client.get("/property/no-such-property").status_code == 404
    worker = client.get("/service-worker.js")
    assert worker.status_code == 200 and worker.headers["Cache-Control"] == "no-cache"
    assert client.get("/manifest.webmanifest").json["display"] == "standalone"


def test_image_first_links_and_gallery_markup(client):
    home = client.get("/").data
    assert home.count(b'class="category-card" href="/buy?category=') == 6
    assert b'<details class="nav-more">' in home
    assert b'href="/sell"' in home and b'href="/compare"' in home
    demo = client.get("/property/SYN-PROP-04668").data
    assert b'<dialog id="property-gallery"' in demo
    assert b'data-gallery-previous' in demo and b'data-gallery-next' in demo
    assert b'<dialog id="property-gallery"' not in home


def test_build_and_compact_search_contract(client):
    from app import BUILD_VERSION

    status = client.get("/api/status")
    assert status.json["build"] == status.headers["X-EstateWise-Build"] == BUILD_VERSION
    page = client.get("/find?category=Agricultural+Land")
    assert page.headers["X-EstateWise-Build"] == BUILD_VERSION
    assert b'id="search-review"' in page.data and b'data-wizard' not in page.data
    assert b'value="Agricultural Land" selected' in page.data
    assert b'architecture-3d.js' not in page.data
    assert b'architecture-3d.js' in client.get("/").data


def test_flexible_state_scope_keeps_budget(client):
    result = client.post("/api/recommendations/flexible", json={
        "state_id": "state:36", "property_category": "Apartments", "max_budget_inr": 9_000_000
    }).json
    assert result["matches"]
    assert all(row["location"][0]["location_id"] == "state:36" and row["asking_price_inr"] <= 9_000_000
               for row in result["matches"])
    assert client.post("/api/recommendations/flexible", json={
        "state_id": "district:507", "property_category": "Apartments", "max_budget_inr": 9_000_000
    }).status_code == 400
