import hashlib
from concurrent.futures import ThreadPoolExecutor

from app.auth_store import AuthStore


USER = {"open_id": "ou_example", "tenant_key": "tenant_example", "name": "测试同事", "avatar_url": ""}


def test_login_is_bound_to_browser_and_consumed_once(tmp_path):
    store = AuthStore(tmp_path / "auth.sqlite3", "cli_test", lambda: 1000)
    state, verifier = store.start_login("browser-one", "/products?q=coat")
    assert store.consume_login(state, "browser-two") is None
    assert store.consume_login(state, "browser-one") == (verifier, "/products?q=coat")
    assert store.consume_login(state, "browser-one") is None


def test_login_expires_at_five_minutes(tmp_path):
    now = [1000]
    store = AuthStore(tmp_path / "auth.sqlite3", "cli_test", lambda: now[0])
    state, _ = store.start_login("browser", "/cockpit")
    now[0] = 1300
    assert store.consume_login(state, "browser") is None


def test_sessions_survive_restart_store_only_digest_and_can_be_revoked(tmp_path):
    path = tmp_path / "private" / "auth.sqlite3"
    store = AuthStore(path, "cli_test", lambda: 1000)
    token = store.create_session(USER, 3600)
    restarted = AuthStore(path, "cli_test", lambda: 1001)
    assert restarted.user(token) == USER
    assert token.encode() not in path.read_bytes()
    assert hashlib.sha256(token.encode()).hexdigest().encode() in path.read_bytes()
    assert path.stat().st_mode & 0o777 == 0o600
    assert path.parent.stat().st_mode & 0o777 == 0o700
    restarted.revoke(token)
    assert store.user(token) is None


def test_session_expiry_and_app_change_reject_old_cookies(tmp_path):
    now = [1000]
    path = tmp_path / "auth.sqlite3"
    store = AuthStore(path, "cli_test", lambda: now[0])
    token = store.create_session(USER, 10)
    assert AuthStore(path, "cli_other", lambda: now[0]).user(token) is None
    now[0] = 1010
    assert store.user(token) is None


def test_concurrent_callbacks_can_only_consume_attempt_once(tmp_path):
    store = AuthStore(tmp_path / "auth.sqlite3", "cli_test", lambda: 1000)
    state, verifier = store.start_login("browser", "/cockpit")
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: store.consume_login(state, "browser"), range(2)))
    assert results.count((verifier, "/cockpit")) == 1
    assert results.count(None) == 1


def test_existing_parent_directory_permissions_are_preserved(tmp_path):
    directory = tmp_path / "shared"
    directory.mkdir(mode=0o750)
    AuthStore(directory / "auth.sqlite3", "cli_test")
    assert directory.stat().st_mode & 0o777 == 0o750
