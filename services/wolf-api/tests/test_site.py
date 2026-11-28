from pathlib import Path

from fastapi.testclient import TestClient

from wolf_api.site import Site


def test_one_port_serves_the_built_web_and_the_api_under_its_prefix(
    client: TestClient, tmp_path: Path
) -> None:
    (tmp_path / "index.html").write_text("<title>Mr. Wolf</title>")
    with TestClient(Site(client.app, tmp_path)) as site:
        assert "Mr. Wolf" in site.get("/").text
        assert site.get("/api/health").json() == {"status": "ok"}
        assert site.get("/api/projects").json() == [{"name": "car"}, {"name": "house"}]
        # Without the prefix there is no API: the web owns every other path.
        assert site.get("/health").status_code == 404
        assert site.get("/api/nowhere").json()["code"] == "http_error"
        with site.websocket_connect("/api/sessions/nope/stream") as stream:
            assert stream.receive()["code"] == 4404
