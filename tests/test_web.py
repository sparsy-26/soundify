import re

import pytest
from fastapi.testclient import TestClient

from soundify import web


@pytest.fixture
def client():
    web.limiter.reset()
    return TestClient(web.app)


def test_sound_page_shows_player_license_author_and_copy(client, add):
    s = add(title="Corne de brume test", author="Alice", license="CC-BY-4.0")
    r = client.get(f"/s/{s['slug']}")
    assert r.status_code == 200
    h = r.text
    assert "Corne de brume test" in h
    assert "CC BY 4.0" in h and "Alice" in h                       # licence et auteur visibles
    assert f'src="/s/{s["slug"]}.mp3"' in h                        # lecteur HTML5
    assert "Copier le lien" in h and f"http://testserver/s/{s['slug']}" in h
    assert 'role="slider"' in h and 'tabindex="0"' in h            # navigation clavier
    assert '<svg class="wave"' in h                                # waveform pré-calculée
    assert re.search(r'<html lang="fr">', h)


def test_mp3_is_served(client, add):
    s = add()
    r = client.get(f"/s/{s['slug']}.mp3")
    assert r.status_code == 200
    assert r.headers["content-type"] == "audio/mpeg"
    assert r.content[:3] == b"ID3" or r.content[0] == 0xFF


def test_quarantined_sound_is_invisible(client, add):
    s = add(title="Windows startup remake")        # mot à risque → quarantaine
    assert s["status"] == "quarantine"
    assert client.get(f"/s/{s['slug']}").status_code == 404
    assert client.get(f"/s/{s['slug']}.mp3").status_code == 404
    assert client.get("/api/search", params={"q": "windows"}).json()["results"] == []


def test_full_text_search_title_prefix_and_tags(client, add, conn):
    add(title="Trombone triste", tags=["fail", "wah"])
    add(title="Corne de brume", tags=["airhorn"], file="tone.ogg")
    res = client.get("/api/search", params={"q": "tromb"}).json()["results"]
    assert [x["title"] for x in res] == ["Trombone triste"]
    res = client.get("/api/search", params={"q": "airhorn"}).json()["results"]
    assert [x["title"] for x in res] == ["Corne de brume"]
    assert res[0]["license"] and res[0]["author"]
    client.get("/", params={"q": "ricard surprise"})
    assert conn.execute("SELECT hits FROM search_misses WHERE query='ricard surprise'").fetchone()["hits"] == 1


def test_security_headers(client):
    r = client.get("/")
    csp = r.headers["content-security-policy"]
    assert "default-src 'self'" in csp and "frame-ancestors 'none'" in csp and "script-src 'self'" in csp
    assert r.headers["x-content-type-options"] == "nosniff"


def test_cors_restricted(client):
    r = client.get("/api/search", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers


def test_search_rate_limit(client):
    object.__setattr__(web.settings, "search_rate_per_min", 3)
    try:
        codes = [client.get("/api/search", params={"q": "x"}).status_code for _ in range(5)]
    finally:
        object.__setattr__(web.settings, "search_rate_per_min", 60)
    assert codes[:3] == [200, 200, 200] and codes[3] == 429


def _form(client):
    r = client.get("/admin/import")
    assert r.status_code == 200
    return re.search(r'name="csrf" value="([^"]+)"', r.text).group(1)


def test_admin_import_requires_csrf_and_token(client, fixtures_dir, conn):
    token = _form(client)
    files = {"file": ("x.wav", (fixtures_dir / "tone.wav").read_bytes(), "audio/wav")}
    data = {"title": "Import test", "author": "Bob", "license": "CC0-1.0", "admin_token": "test-admin-token"}
    assert client.post("/admin/import", files=files, data={**data, "csrf": "mauvais"}).status_code == 403
    assert client.post("/admin/import", files=files, data={**data, "csrf": token, "admin_token": "faux"}).status_code == 403
    r = client.post("/admin/import", files=files, data={**data, "csrf": token}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/s/import-test")


def test_admin_import_rejects_fake_audio(client, fixtures_dir):
    token = _form(client)
    r = client.post("/admin/import", files={"file": ("x.mp3", (fixtures_dir / "fake.mp3").read_bytes(), "audio/mpeg")},
                    data={"title": "Faux", "author": "Bob", "license": "CC0-1.0", "admin_token": "test-admin-token", "csrf": token})
    assert r.status_code == 422 and "non reconnu" in r.text


def test_home_lists_public_sounds(client, add):
    add(title="Son public")
    r = client.get("/")
    assert r.status_code == 200 and "Son public" in r.text


def test_unsafe_author_url_not_linked(client, add, conn):
    s = add(title="Lien piégé", author_url="javascript:alert(1)")
    assert "javascript:" not in client.get(f"/s/{s['slug']}").text


def test_footer_links_to_source_code_agpl(client):
    h = client.get("/").text
    assert "AGPL-3.0" in h and "Code source" in h and "github.com/sparsy-26/soundify" in h


def test_static_export_excludes_quarantine(add, tmp_path):
    from soundify import static_site
    pub = add(title="Son public export")
    q = add(title="Windows startup clone", file="tone.ogg")
    r = static_site.export(tmp_path / "site", "/soundify", "https://example.org/soundify")
    assert r["published"] == 1
    assert (tmp_path / "site" / "s" / pub["slug"] / "index.html").exists()
    assert not (tmp_path / "site" / "s" / f"{q['slug']}.mp3").exists()
    html = (tmp_path / "site" / "index.html").read_text()
    assert 'href="/soundify/static/app.css"' in html and "data-search=" in html
