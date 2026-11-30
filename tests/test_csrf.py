import asyncio

import pytest
from fastapi import HTTPException

from utils.csrf import verify_csrf


class RequestStub:
    def __init__(self, *, method="POST", session=None, headers=None, form=None):
        self.method = method
        self.session = session or {}
        self.headers = headers or {}
        self._form = form or {}

    async def form(self):
        return self._form


def test_allows_matching_header_token():
    request = RequestStub(session={"user_ulid": "admin", "csrf_token": "token"}, headers={"X-CSRF-Token": "token"})
    asyncio.run(verify_csrf(request))


def test_rejects_missing_token():
    request = RequestStub(session={"user_ulid": "admin", "csrf_token": "token"})
    with pytest.raises(HTTPException) as exc:
        asyncio.run(verify_csrf(request))
    assert exc.value.status_code == 403


def test_allows_login_without_session():
    request = RequestStub(session={})
    asyncio.run(verify_csrf(request))
