from fastapi.testclient import TestClient


def test_health_answers_and_an_unknown_path_is_a_problem(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}
    missing = client.get("/nowhere")
    assert (missing.status_code, missing.json()) == (
        404,
        {"code": "http_error", "message": "Not Found"},
    )
