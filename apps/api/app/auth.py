"""Feishu OAuth and dashboard sessions. Application availability is enforced by Feishu."""

import base64
import hashlib
import logging
import re
import secrets
from contextlib import nullcontext
from dataclasses import dataclass, field
from os import getenv
from pathlib import Path
from urllib.parse import urlencode, urlsplit

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from starlette.concurrency import run_in_threadpool

from app.auth_store import AuthStore

CALLBACK_PATH = "/api/v1/auth/feishu/callback"
LOGIN_PATH = "/api/v1/auth/feishu/login"
SESSION_PATH = "/api/v1/auth/session"
LOGOUT_PATH = "/api/v1/auth/logout"
PUBLIC_PATHS = {CALLBACK_PATH, LOGIN_PATH, SESSION_PATH, LOGOUT_PATH, "/api/v1/health"}
DASHBOARD_PATHS = {"/cockpit", "/categories", "/products", "/returns", "/inventory"}
logger = logging.getLogger(__name__)


def safe_next(value: str) -> str:
    if not value.startswith("/") or value.startswith("//") or len(value) > 2048 or any(ord(char) < 32 or char == "\\" for char in value):
        return "/cockpit"
    try:
        parsed = urlsplit(value)
    except ValueError:
        return "/cockpit"
    return value if not parsed.scheme and not parsed.netloc and parsed.path in DASHBOARD_PATHS else "/cockpit"


@dataclass(frozen=True)
class AuthSettings:
    app_id: str
    app_secret: str = field(repr=False)
    redirect_uri: str
    db_path: Path
    session_ttl: int = 259200
    use_pkce: bool = False

    def __post_init__(self):
        url = urlsplit(self.redirect_uri)
        if (
            url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password
            or url.path != CALLBACK_PATH or url.query or url.fragment
            or any(char.isspace() for char in self.redirect_uri)
            or (url.scheme == "http" and url.hostname not in {"localhost", "127.0.0.1", "::1"})
        ):
            raise ValueError("VIP_REDIRECT_URI must use the fixed callback path and HTTPS outside loopback")
        if url.port is not None and not 1 <= url.port <= 65535:
            raise ValueError("VIP_REDIRECT_URI has an invalid port")
        if not 1 <= self.session_ttl <= 259200:
            raise ValueError("VIP_SESSION_TTL_SECONDS must be between 1 and 259200")

    @property
    def secure(self) -> bool:
        return urlsplit(self.redirect_uri).scheme == "https"

    @property
    def origin(self) -> str:
        url = urlsplit(self.redirect_uri)
        host = f"[{url.hostname}]" if ":" in url.hostname else url.hostname
        port = url.port
        suffix = f":{port}" if port and port != (443 if self.secure else 80) else ""
        return f"{url.scheme}://{host}{suffix}"

    @classmethod
    def from_env(cls) -> "AuthSettings | None":
        app_id, secret = getenv("VIP_APP_ID", "").strip(), getenv("VIP_APP_SECRET", "").strip()
        if not app_id or not secret:
            return None
        default_db = Path(__file__).resolve().parent.parent.parent.parent / "local-data" / "auth.sqlite3"
        return cls(
            app_id, secret, getenv("VIP_REDIRECT_URI", "").strip(),
            Path(getenv("VIP_AUTH_DB_PATH") or default_db).expanduser().resolve(),
            int(getenv("VIP_SESSION_TTL_SECONDS") or "259200"),
            getenv("VIP_OAUTH_PKCE_ENABLED", "false").lower() == "true",
        )


class LoginError(Exception):
    pass


class AuthService:
    def __init__(self, settings: AuthSettings, store: AuthStore | None = None, client: httpx.Client | None = None):
        self.settings = settings
        self.store = store or AuthStore(settings.db_path, settings.app_id)
        self.client = client
        prefix = "__Host-" if settings.secure else ""
        self.session_cookie = prefix + "vip_session"
        self.browser_cookie = prefix + "vip_oauth"

    def exchange(self, code: str, verifier: str) -> dict[str, str]:
        stage = "token"

        def payload(response: httpx.Response) -> dict:
            value = response.json()
            if not isinstance(value, dict):
                logger.warning("Feishu OAuth response invalid stage=%s status=%s", stage, response.status_code)
                raise LoginError("upstream_unavailable")
            code = value.get("code")
            if type(code) is not int:
                logger.warning("Feishu OAuth response invalid stage=%s status=%s provider_code=missing_or_invalid", stage, response.status_code)
                raise LoginError("upstream_unavailable")
            if code in {20010, 20008, 20021, 20022, 20023}:
                logger.warning("Feishu OAuth rejected stage=%s status=%s provider_code=%s", stage, response.status_code, code)
                raise LoginError("not_allowed")
            if not response.is_success or code != 0:
                logger.warning("Feishu OAuth rejected stage=%s status=%s provider_code=%s", stage, response.status_code, code)
                raise LoginError("upstream_unavailable")
            return value

        try:
            context = nullcontext(self.client) if self.client else httpx.Client(timeout=10, follow_redirects=False, trust_env=False)
            with context as client:
                pkce = {"code_verifier": verifier} if self.settings.use_pkce else {}
                token = payload(client.post("https://accounts.feishu.cn/oauth/v3/token", data={
                    "grant_type": "authorization_code", "client_id": self.settings.app_id,
                    "client_secret": self.settings.app_secret, "redirect_uri": self.settings.redirect_uri,
                    "code": code, **pkce,
                }))
                access_token = token.get("access_token")
                if not isinstance(access_token, str) or not access_token:
                    logger.warning("Feishu OAuth response invalid stage=token reason=missing_token")
                    raise LoginError("upstream_unavailable")
                stage = "user_info"
                data = payload(client.get("https://open.feishu.cn/open-apis/authen/v1/user_info", headers={
                    "Authorization": f"Bearer {access_token}",
                })).get("data")
        except (httpx.HTTPError, ValueError) as error:
            logger.warning("Feishu OAuth request failed stage=%s type=%s", stage, type(error).__name__)
            raise LoginError("upstream_unavailable") from None
        if not isinstance(data, dict) or not all(isinstance(data.get(key), str) and data[key] for key in ("open_id", "tenant_key")):
            logger.warning("Feishu OAuth response invalid stage=user_info reason=missing_identity")
            raise LoginError("upstream_unavailable")
        avatar = data.get("avatar_url", "")
        return {
            "open_id": data["open_id"], "tenant_key": data["tenant_key"],
            "name": data.get("name") if isinstance(data.get("name"), str) and data["name"] else "飞书用户",
            "avatar_url": avatar if isinstance(avatar, str) and avatar.startswith("https://") else "",
        }

    def set_cookie(self, response: Response, name: str, value: str, max_age: int) -> None:
        response.set_cookie(name, value, max_age=max_age, httponly=True, secure=self.settings.secure, samesite="lax", path="/")

    def clear_cookie(self, response: Response, name: str) -> None:
        response.delete_cookie(name, httponly=True, secure=self.settings.secure, samesite="lax", path="/")


def install_auth(app: FastAPI, auth: AuthService | None) -> None:
    if auth is None and (settings := AuthSettings.from_env()) is not None:
        auth = AuthService(settings)
    app.state.auth = auth

    def user(request: Request) -> dict[str, str] | None:
        return auth.store.user(request.cookies.get(auth.session_cookie, "")) if auth else None

    def failure(error: str, next_page: str = "/cockpit") -> RedirectResponse:
        response = RedirectResponse("/login?" + urlencode({"error": error, "next": next_page}), status_code=303)
        return response

    @app.middleware("http")
    async def authentication(request: Request, call_next):
        if request.url.path.startswith("/api/") and request.url.path not in PUBLIC_PATHS:
            if auth is None:
                return JSONResponse({"detail": "飞书登录尚未配置"}, status_code=503, headers={"Cache-Control": "no-store"})
            identity = await run_in_threadpool(user, request)
            if identity is None:
                return JSONResponse({"detail": "请先使用飞书登录"}, status_code=401, headers={"Cache-Control": "no-store"})
            request.state.user = identity
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
            response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.get(SESSION_PATH)
    def session(request: Request):
        identity = user(request)
        public_user = {key: identity[key] for key in ("name", "avatar_url")} if identity else None
        return {"configured": auth is not None, "user": public_user}

    @app.get(LOGIN_PATH)
    def login(request: Request):
        if auth is None:
            return failure("not_configured")
        browser = request.cookies.get(auth.browser_cookie, "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{43,128}", browser):
            browser = secrets.token_urlsafe(32)
        state, verifier = auth.store.start_login(browser, safe_next(request.query_params.get("next", "")))
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        pkce = {"code_challenge": challenge, "code_challenge_method": "S256"} if auth.settings.use_pkce else {}
        target = "https://accounts.feishu.cn/open-apis/authen/v1/authorize?" + urlencode({
            "client_id": auth.settings.app_id, "response_type": "code", "redirect_uri": auth.settings.redirect_uri,
            "state": state, **pkce,
        })
        response = RedirectResponse(target, status_code=303)
        auth.set_cookie(response, auth.browser_cookie, browser, 300)
        return response

    @app.get(CALLBACK_PATH)
    def callback(request: Request):
        if auth is None:
            return failure("not_configured")
        state, browser = request.query_params.get("state", ""), request.cookies.get(auth.browser_cookie, "")
        if not state or len(state) > 128 or not browser or len(browser) > 128:
            return failure("invalid_callback")
        attempt = auth.store.consume_login(state, browser)
        if attempt is None:
            return failure("invalid_callback")
        verifier, next_page = attempt
        if request.query_params.get("error"):
            return failure("access_denied", next_page)
        code = request.query_params.get("code", "")
        if not code or len(code) > 2048:
            return failure("invalid_callback", next_page)
        try:
            identity = auth.exchange(code, verifier)
        except LoginError as error:
            return failure(str(error), next_page)
        token = auth.store.create_session(identity, auth.settings.session_ttl)
        # Reauthentication rotates and invalidates the browser's previous session.
        previous = request.cookies.get(auth.session_cookie, "")
        if previous:
            auth.store.revoke(previous)
        response = RedirectResponse(next_page, status_code=303)
        auth.set_cookie(response, auth.session_cookie, token, auth.settings.session_ttl)
        return response

    @app.post(LOGOUT_PATH)
    def logout(request: Request):
        if auth is None or request.headers.get("origin") != auth.settings.origin:
            return JSONResponse({"detail": "无法验证退出请求的来源"}, status_code=403)
        token = request.cookies.get(auth.session_cookie, "")
        if token and len(token) <= 128:
            auth.store.revoke(token)
        response = Response(status_code=204)
        auth.clear_cookie(response, auth.session_cookie)
        auth.clear_cookie(response, auth.browser_cookie)
        return response
