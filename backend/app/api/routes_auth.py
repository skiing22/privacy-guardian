"""Endpoints 2-4: login, logout, me (API 4.2 to 4.4); 20-21: the demo (API 4.20, 4.21)."""

from fastapi import APIRouter, Request, Response

from app.api.deps import COOKIE, Box, User, client_ip
from app.api.schemas import ERR, Demo, LoginIn, Me
from app.services.auth import visitor_ends
from app.services.errors import AppError

router = APIRouter(prefix="/auth", tags=["auth"], responses={401: ERR})


def _set_cookie(response: Response, c: Box, token: str, max_age: int) -> None:
    response.set_cookie(
        COOKIE, token, max_age=max_age, path="/",
        httponly=True, secure=c.settings.env == "prod", samesite="strict",
    )  # fmt: skip


@router.post("/login", status_code=204, responses={429: ERR})
def login(body: LoginIn, request: Request, response: Response, c: Box) -> None:
    s = c.auth.login(body.email, body.password, client_ip(request), request.cookies.get(COOKIE))
    request.state.user_id = s.user.id
    _set_cookie(response, c, s.token, c.settings.session_max_days * 86400)


@router.get("/demo")
def demo(c: Box) -> Demo:
    return Demo(available=c.settings.demo_enabled)


@router.post("/demo", status_code=204, responses={404: ERR, 429: ERR, 503: ERR})
def start_demo(request: Request, response: Response, c: Box) -> None:
    if not c.settings.demo_enabled:
        raise AppError("not_found")
    s = c.auth.start_demo(client_ip(request), request.cookies.get(COOKIE))
    request.state.user_id = s.user.id
    _set_cookie(response, c, s.token, s.max_age_s)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, c: Box) -> None:
    c.auth.logout(request.cookies.get(COOKIE))
    response.delete_cookie(COOKIE, path="/", httponly=True, samesite="strict",
                           secure=c.settings.env == "prod")  # fmt: skip


@router.get("/me")
def me(user: User) -> Me:
    ends = visitor_ends(user) if user.is_visitor else None
    return Me(id=user.id, email=user.email, role=user.role, demo_ends_at=ends)
