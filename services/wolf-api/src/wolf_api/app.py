"""The application, built from what it depends on."""

from fastapi import FastAPI

from wolf_api import errors


def create_app() -> FastAPI:
    app = FastAPI(title="Mr. Wolf")
    errors.install(app)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app
