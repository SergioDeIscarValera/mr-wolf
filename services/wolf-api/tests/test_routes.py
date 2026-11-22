from fastapi.testclient import TestClient


def test_projects_are_the_visible_directories_under_the_root(client: TestClient) -> None:
    assert client.get("/projects").json() == [{"name": "car"}, {"name": "house"}]
