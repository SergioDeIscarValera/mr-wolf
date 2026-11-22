"""The HTTP routes. Each one answers in the models of `wolf_contracts.api`."""

from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
