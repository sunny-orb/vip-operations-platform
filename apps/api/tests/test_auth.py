import base64
import hashlib
import os
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from fastapi.testclient import TestClient

from app.auth import AuthService, AuthSettings, LoginError
from app.auth_store import AuthStore
from app.main import create_app


USER = {"open_id": "ou_test", "tenant_key": "tenant_test", "name": "测试同事", "avatar_url": "https://example.com/avatar.png"}


def make_client(tmp_path, *, handler=None, secure=False, use_pkce=True):
    now = [1000]
    seen = []

    def provider(request):
        seen.append(request)
        if handler:
            return handler(request)
        if request.url.path == "/oauth/v3/token":
            return httpx.Response(200, json={"code": 0, "access_token": "provider-secret-token", "expires_in": 7200})
        assert request.headers["authorization"] == "Bearer provider-secret-token"
        return httpx.Response(200, json={"code": 0, "data": USER})

    origin = "https://dashboard.example.com" if secure else "http://127.0.0.1:5173"
    settings = AuthSettings("cli_test", "app-secret-test", origin + "/api/v1/auth/feishu/callback", tmp_path / "auth.sqlite3", use_pkce=use_pkce)
    store = AuthStore(settings.db_path, settings.app_id, lambda: now[0])
    service = AuthService(settings, store, httpx.Client(transport=httpx.MockTransport(provider)))
    client = TestClient(create_app(auth=service), base_url=origin)
    return client, service, now, seen


def begin(client, next_page="/products?q=coat"):
    response = client.get("/api/v1/auth/feishu/login", params={"next": next_page}, follow_redirects=False)
    assert response.status_code == 303
    return response, parse_qs(urlsplit(response.headers["location"]).query)


def finish(client, query, **extra):
    return client.get("/api/v1/auth/feishu/callback", params={"state": query["state"][0], "code": "test-code", **extra}, follow_redirects=False)


def test_authorization_uses_state_browser_binding_and_s256(tmp_path):
    client, auth, _, _ = make_client(tmp_path)
    response, query = begin(client)
    assert urlsplit(response.headers["location"]).netloc == "accounts.feishu.cn"
    assert query["client_id"] == ["cli_test"]
    assert query["response_type"] == ["code"]
    assert query["redirect_uri"] == [auth.settings.redirect_uri]
    assert query["code_challenge_method"] == ["S256"]
    assert "app-secret-test" not in response.headers["location"]
    assert "scope" not in query
    assert "HttpOnly" in response.headers["set-cookie"]
    verifier, _ = auth.store.consume_login(query["state"][0], client.cookies[auth.browser_cookie])
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    assert query["code_challenge"] == [challenge]


def test_successful_login_returns_to_page_and_protects_cookie(tmp_path):
    client, auth, _, seen = make_client(tmp_path)
    assert client.get("/api/v1/auth/session").json() == {"configured": True, "user": None}
    _, query = begin(client)
    response = finish(client, query)
    assert response.status_code == 303
    assert response.headers["location"] == "/products?q=coat"
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie
    assert "Secure" not in cookie
    assert "provider-secret-token" not in cookie
    assert client.get("/api/v1/auth/session").json() == {"configured": True, "user": {"name": USER["name"], "avatar_url": USER["avatar_url"]}}
    body = parse_qs(seen[0].content.decode())
    assert seen[0].url == "https://accounts.feishu.cn/oauth/v3/token"
    assert seen[0].headers["content-type"].startswith("application/x-www-form-urlencoded")
    assert body["client_secret"] == ["app-secret-test"]
    assert body["redirect_uri"] == [auth.settings.redirect_uri]
    verifier = body["code_verifier"][0]
    assert base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode() == query["code_challenge"][0]
    assert client.get("/api/v1/cockpit?start_date=2026-01-01&end_date=2026-01-02").status_code == 200


def test_confidential_client_login_uses_secret_and_state_without_pkce(tmp_path):
    client, _, _, seen = make_client(tmp_path, use_pkce=False)
    _, query = begin(client)
    assert query['state'] and 'code_challenge' not in query
    assert finish(client, query).headers['location'] == '/products?q=coat'
    body = parse_qs(seen[0].content.decode())
    assert body['client_secret'] == ['app-secret-test']
    assert 'code_verifier' not in body
    assert client.get('/api/v1/auth/session').json()['user']['name'] == USER['name']


def test_callback_requires_same_browser_and_cannot_be_replayed(tmp_path):
    client, auth, _, seen = make_client(tmp_path)
    _, query = begin(client)
    stranger = TestClient(client.app, base_url=str(client.base_url))
    assert "invalid_callback" in finish(stranger, query).headers["location"]
    assert not seen
    assert finish(client, query).headers["location"] == "/products?q=coat"
    assert "invalid_callback" in finish(client, query).headers["location"]
    assert len(seen) == 2


def test_expired_callback_does_not_contact_provider(tmp_path):
    client, _, now, seen = make_client(tmp_path)
    _, query = begin(client)
    now[0] += 300
    assert "invalid_callback" in finish(client, query).headers["location"]
    assert not seen


def test_refused_consent_consumes_state_without_logging_in(tmp_path):
    client, _, _, seen = make_client(tmp_path)
    _, query = begin(client)
    response = finish(client, query, error="access_denied")
    assert "access_denied" in response.headers["location"]
    assert "invalid_callback" in finish(client, query).headers["location"]
    assert not seen


@pytest.mark.parametrize("failure", ["not_allowed", "malformed", "timeout", "missing_identity", "invalid_code_type"])
def test_upstream_failures_never_create_session_or_expose_tokens(tmp_path, failure, caplog):
    def handler(request):
        if failure == "not_allowed":
            return httpx.Response(400, json={"code": 20010, "error_description": "provider-secret-token"})
        if failure == "malformed":
            return httpx.Response(200, text="provider-secret-token")
        if failure == "invalid_code_type":
            return httpx.Response(200, json={"code": [], "access_token": "provider-secret-token"})
        if failure == "timeout":
            raise httpx.ReadTimeout("provider-secret-token", request=request)
        if request.url.path == "/oauth/v3/token":
            return httpx.Response(200, json={"code": 0, "access_token": "provider-secret-token", "expires_in": 7200})
        return httpx.Response(200, json={"code": 0, "data": {"name": "someone"}})

    client, _, _, _ = make_client(tmp_path, handler=handler)
    _, query = begin(client)
    response = finish(client, query)
    expected = "not_allowed" if failure == "not_allowed" else "upstream_unavailable"
    assert expected in response.headers["location"]
    assert "provider-secret-token" not in str(response.headers)
    assert client.get("/api/v1/auth/session").json()["user"] is None
    assert client.get("/api/v1/products").status_code == 401
    assert "Feishu OAuth" in caplog.text
    assert "provider-secret-token" not in caplog.text


@pytest.mark.parametrize("target", ["https://evil.example", "//evil.example", "/\\evil.example", "/%2f%2fevil.example", "/login", "/api/v1/auth/logout", "https://[broken", "///products", " ///products"])
def test_return_page_cannot_redirect_outside_dashboard(tmp_path, target):
    client, _, _, _ = make_client(tmp_path)
    _, query = begin(client, target)
    assert finish(client, query).headers["location"] == "/cockpit"


def test_all_business_routes_require_auth_and_health_is_public(tmp_path):
    client, _, _, seen = make_client(tmp_path)
    for route in ("cockpit", "categories", "products", "products/K1", "returns", "inventory", "data-status"):
        response = client.get("/api/v1/" + route)
        assert response.status_code == 401
        assert response.headers["cache-control"] == "no-store"
    assert client.get("/api/v1/health").json() == {"status": "ok"}
    assert not seen


def test_logout_requires_origin_and_revokes_the_old_session(tmp_path):
    client, auth, _, _ = make_client(tmp_path)
    _, query = begin(client)
    finish(client, query)
    token = client.cookies[auth.session_cookie]
    for origin in (None, "https://evil.example"):
        headers = {"origin": origin} if origin else {}
        assert client.post("/api/v1/auth/logout", headers=headers).status_code == 403
        assert auth.store.user(token)
    assert client.post("/api/v1/auth/logout", headers={"origin": auth.settings.origin}).status_code == 204
    assert auth.store.user(token) is None
    client.cookies.set(auth.session_cookie, token)
    assert client.get("/api/v1/products").status_code == 401


def test_session_expiration_and_restart_work_through_http(tmp_path):
    client, auth, now, _ = make_client(tmp_path)
    _, query = begin(client)
    finish(client, query)
    token = client.cookies[auth.session_cookie]
    restarted = AuthService(auth.settings)
    other = TestClient(create_app(auth=restarted), base_url=str(client.base_url))
    # Use the same controlled clock after reconstructing the persistent store.
    restarted.store.clock = lambda: now[0]
    other.cookies.set(auth.session_cookie, token)
    assert other.get("/api/v1/auth/session").json()["user"]["name"] == USER["name"]
    now[0] += auth.settings.session_ttl
    assert other.get("/api/v1/products").status_code == 401


def test_login_session_lasts_three_days_and_expires_at_the_deadline(tmp_path):
    client, _, now, _ = make_client(tmp_path, use_pkce=False)
    _, query = begin(client)
    response = finish(client, query)
    assert 'Max-Age=259200' in response.headers['set-cookie']
    now[0] += 172800
    assert client.get('/api/v1/auth/session').json()['user']['name'] == USER['name']
    now[0] += 86400
    assert client.get('/api/v1/products').status_code == 401


def test_https_uses_secure_host_only_cookies(tmp_path):
    client, auth, _, _ = make_client(tmp_path, secure=True)
    response, query = begin(client)
    assert auth.browser_cookie.startswith("__Host-")
    assert "Secure" in response.headers["set-cookie"]
    response = finish(client, query)
    assert auth.session_cookie.startswith("__Host-")
    cookie = response.headers["set-cookie"]
    assert "Secure" in cookie and "Path=/" in cookie and "Domain=" not in cookie


@pytest.mark.parametrize("uri", ["http://public.example/api/v1/auth/feishu/callback", "https://example.com/other", "https://u:p@example.com/api/v1/auth/feishu/callback", "https://example.com/api/v1/auth/feishu/callback?x=1"])
def test_invalid_or_insecure_public_callback_is_rejected(tmp_path, uri):
    with pytest.raises(ValueError):
        AuthSettings("cli_test", "secret", uri, tmp_path / "auth.sqlite3")


def test_missing_credentials_fail_closed(monkeypatch):
    for name in ("VIP_APP_ID", "VIP_APP_SECRET", "VIP_REDIRECT_URI"):
        monkeypatch.delenv(name, raising=False)
    client = TestClient(create_app())
    assert client.get("/api/v1/auth/session").json() == {"configured": False, "user": None}
    assert client.get("/api/v1/products").status_code == 503
    assert client.get("/api/v1/health").status_code == 200


def test_cancelling_one_tab_does_not_invalidate_other_pending_login(tmp_path):
    client, _, _, _ = make_client(tmp_path)
    _, first = begin(client)
    _, second = begin(client, "/inventory")
    assert "access_denied" in finish(client, first, error="access_denied").headers["location"]
    assert finish(client, second).headers["location"] == "/inventory"


def test_login_connects_directly_and_ignores_proxy_environment(tmp_path, monkeypatch):
    for key in os.environ:
        if key.lower().endswith('_proxy'):
            monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv('ALL_PROXY', 'socks5://127.0.0.1:1')
    monkeypatch.setenv('HTTPS_PROXY', 'invalid-proxy-scheme://127.0.0.1:1')
    seen = []

    def direct_network(_transport, request):
        seen.append(request.url.host)
        if request.url.path == '/oauth/v3/token':
            return httpx.Response(200, json={'code': 0, 'access_token': 'test-token', 'expires_in': 7200})
        return httpx.Response(200, json={'code': 0, 'data': USER})

    monkeypatch.setattr(httpx.HTTPTransport, 'handle_request', direct_network)
    settings = AuthSettings('cli_test', 'secret', 'http://127.0.0.1:5173/api/v1/auth/feishu/callback', tmp_path / 'auth.sqlite3')
    assert AuthService(settings).exchange('test-code', 'test-verifier') == USER
    assert seen == ['accounts.feishu.cn', 'open.feishu.cn']
