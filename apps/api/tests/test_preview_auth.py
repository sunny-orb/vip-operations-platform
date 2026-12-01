import runpy
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def preview(tmp_path, monkeypatch):
    monkeypatch.setenv('VIP_APP_ID', 'cli_preview_test')
    monkeypatch.setenv('VIP_APP_SECRET', 'preview-test-secret')
    monkeypatch.setenv('VIP_REDIRECT_URI', 'http://127.0.0.1:5174/api/v1/auth/feishu/callback')
    monkeypatch.setenv('VIP_AUTH_DB_PATH', str(tmp_path / 'auth.sqlite3'))
    (tmp_path / 'web/assets').mkdir(parents=True)
    (tmp_path / 'web/index.html').write_text('<html>latest dashboard bundle</html>')
    entry = tmp_path / 'preview.py'
    shutil.copyfile(Path(__file__).resolve().parents[3] / 'deploy/preview.py', entry)
    return TestClient(runpy.run_path(str(entry))['app'])


def test_preview_serves_login_page_without_replacing_the_latest_dashboard(preview):
    assert preview.get('/login').status_code == 200
    assert 'latest dashboard bundle' in preview.get('/login').text
    assert 'latest dashboard bundle' in preview.get('/cockpit').text
    assert preview.get('/not-a-dashboard-page').status_code == 404


def test_preview_keeps_auth_routes_and_new_source_status_api_protected(preview):
    assert preview.get('/api/v1/auth/session').json() == {'configured': True, 'user': None}
    assert preview.get('/api/v1/data-status').status_code == 401
    assert preview.get('/api/v1/health').status_code == 200
