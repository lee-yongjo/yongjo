"""Optional password gate, so the app can be exposed outside the LAN safely."""
import hashlib
import hmac
import os
import secrets
import time

from fastapi import Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from starlette.middleware.base import BaseHTTPMiddleware

PASSWORD = os.environ.get("LOCALAI_PASSWORD", "").strip()
SECRET = os.environ.get("LOCALAI_SECRET", "") or secrets.token_hex(32)
COOKIE = "localai_session"
TTL = int(os.environ.get("LOCALAI_SESSION_HOURS", "720")) * 3600
PUBLIC_PATHS = {"/login", "/api/login", "/api/health"}

enabled = bool(PASSWORD)


def _sign(expiry: int) -> str:
    mac = hmac.new(SECRET.encode(), str(expiry).encode(), hashlib.sha256).hexdigest()
    return f"{expiry}.{mac}"


def issue_token() -> str:
    return _sign(int(time.time()) + TTL)


def valid(token: str | None) -> bool:
    if not token or "." not in token:
        return False
    expiry_raw, _, _ = token.partition(".")
    try:
        expiry = int(expiry_raw)
    except ValueError:
        return False
    if expiry < time.time():
        return False
    return hmac.compare_digest(token, _sign(expiry))


def check_password(candidate: str) -> bool:
    return bool(PASSWORD) and hmac.compare_digest(candidate.encode(), PASSWORD.encode())


def set_cookie(response: Response) -> Response:
    response.set_cookie(
        COOKIE,
        issue_token(),
        max_age=TTL,
        httponly=True,
        samesite="lax",
    )
    return response


class AuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if not enabled or request.url.path in PUBLIC_PATHS:
            return await call_next(request)
        if valid(request.cookies.get(COOKIE)):
            return await call_next(request)
        if request.url.path.startswith("/api/"):
            return JSONResponse({"detail": "authentication required"}, status_code=401)
        return RedirectResponse("/login")
