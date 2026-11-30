"""CSRF validation for state-changing browser requests."""

from __future__ import annotations

import hmac

from fastapi import HTTPException, Request, status

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


async def verify_csrf(request: Request) -> None:
    """Require the per-session token after authentication for unsafe requests."""
    if request.method in SAFE_METHODS or not request.session.get("user_ulid"):
        return

    expected = request.session.get("csrf_token")
    supplied = request.headers.get("X-CSRF-Token")
    if not supplied:
        form = await request.form()
        supplied = form.get("csrf_token")

    if not expected or not isinstance(supplied, str) or not hmac.compare_digest(expected, supplied):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="csrf_invalid")
