from secrets import compare_digest

from starlette.requests import Request
from starlette.responses import Response

from hoshimi.config import Settings

COOKIE = "hoshimi_session"


def same_token(candidate: str | None, expected: str) -> bool:
    if not candidate:
        return False
    try:
        return compare_digest(candidate, expected)
    except (TypeError, ValueError):
        return False


def query_authorized(request: Request, settings: Settings) -> bool:
    header = request.headers.get("authorization", "")
    bearer = header[7:] if header[:7].lower() == "bearer " else ""
    return same_token(request.cookies.get(COOKIE), settings.query_token) or same_token(bearer, settings.query_token)


def set_session(response: Response, token: str) -> None:
    response.set_cookie(COOKIE, token, httponly=True, samesite="lax", max_age=30 * 24 * 3600, path="/")
