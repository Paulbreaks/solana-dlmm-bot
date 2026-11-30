"""Minimal diagnostics, mounted only when ENABLE_TEST_ROUTES is explicitly enabled."""

from fastapi import APIRouter, Depends

from utils.auth import require_power

router = APIRouter()


@router.get("/status")
def diagnostic_status(_: object = Depends(require_power("boss"))) -> dict[str, bool]:
    """Confirm that opt-in diagnostics are available without exposing secrets."""
    return {"diagnostics_enabled": True}
