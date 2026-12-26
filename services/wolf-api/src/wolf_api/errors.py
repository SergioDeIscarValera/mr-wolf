"""Every error leaves as one shape: a `Problem`."""

from fastapi import FastAPI, Request, WebSocket
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from starlette.websockets import WebSocketDisconnect, WebSocketDisconnected

from wolf_agent.engine import EngineError
from wolf_contracts.api import Problem


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.problem = status, Problem(code=code, message=message)


def _reply(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(Problem(code=code, message=message).model_dump(), status_code=status)


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def known(_request: Request, error: ApiError) -> JSONResponse:
        return JSONResponse(error.problem.model_dump(), status_code=error.status)

    @app.exception_handler(EngineError)
    async def engine(_request: Request, error: EngineError) -> JSONResponse:
        return _reply(502, "engine_failed", str(error))

    @app.exception_handler(Exception)
    async def unknown(_request: Request, _error: Exception) -> JSONResponse:
        # The server logs the traceback; a reader only needs to know where to look.
        return _reply(500, "internal_error", "The API failed. Its log says why.")

    @app.exception_handler(RequestValidationError)
    async def invalid(_request: Request, error: RequestValidationError) -> JSONResponse:
        first = error.errors()[0]
        where = ".".join(str(part) for part in first["loc"])
        return _reply(422, "invalid_request", f"{where}: {first['msg']}")

    @app.exception_handler(HTTPException)
    async def framework(_request: Request, error: HTTPException) -> JSONResponse:
        return _reply(error.status_code, "http_error", str(error.detail))

    @app.exception_handler(WebSocketDisconnect)
    @app.exception_handler(WebSocketDisconnected)
    async def gone(_socket: WebSocket, _error: Exception) -> None:
        """Whoever left, or was logged out, is told nothing more: that is no failure."""
