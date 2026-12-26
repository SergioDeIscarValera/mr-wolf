from pathlib import Path

from fastapi.testclient import TestClient

from wolf_api.site import Site


def test_one_port_serves_the_built_web_and_the_api_under_its_prefix(
    client: TestClient, tmp_path: Path
) -> None:
    # Hidden, so it is not one more project under the root the client fixture uses.
    dist = tmp_path / ".dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<title>Mr. Wolf</title>")
    (dist / "assets" / "app-1a2b.js").write_text("console.log('wolf');" * 200)
    with TestClient(Site(client.app, dist)) as site:
        page = site.get("/")
        assert "Mr. Wolf" in page.text and "immutable" not in page.headers.get("cache-control", "")
        asset = site.get("/assets/app-1a2b.js", headers={"accept-encoding": "gzip"})
        assert asset.headers["content-encoding"] == "gzip"
        assert asset.headers["cache-control"] == "public, max-age=31536000, immutable"
        assert "cache-control" not in site.get("/assets/missing.js").headers
        assert site.get("/api/health").json() == {"status": "ok"}
        assert site.get("/api/projects").json() == [
            {"name": "car", "archived": False, "owner": "admin", "members": []},
            {"name": "house", "archived": False, "owner": "admin", "members": []},
        ]
        # Without the prefix there is no API: the web owns every other path.
        assert site.get("/health").status_code == 404
        assert site.get("/api/nowhere").json()["code"] == "http_error"
        with site.websocket_connect("/api/sessions/nope/stream") as stream:
            assert stream.receive()["code"] == 4404


def test_an_address_of_the_web_with_no_file_is_its_page_and_a_missing_file_is_not(
    client: TestClient, tmp_path: Path
) -> None:
    dist = tmp_path / ".dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<title>Mr. Wolf</title>")
    page = {"accept": "text/html,application/xhtml+xml"}
    with TestClient(Site(client.app, dist)) as site:
        # The web reads the project and the session from the address once it is loaded.
        for address in ("/car", "/car/a1", "/my%20car/a1", "/assets"):
            answer = site.get(address, headers=page)
            assert answer.status_code == 200 and "Mr. Wolf" in answer.text, address
            assert "immutable" not in answer.headers.get("cache-control", ""), address
        # A file the page asks for and the build has not is missing, not the page.
        assert site.get("/assets/gone-9f8e.js").status_code == 404
        assert site.get("/car/a1", headers={"accept": "*/*"}).status_code == 404
        assert site.post("/car", headers=page).status_code in (404, 405)
