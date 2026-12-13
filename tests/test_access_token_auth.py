import json
import sys
from pathlib import Path

import httpx

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import checkin
from utils.config import AccountConfig, AppConfig, ProviderConfig, load_accounts_config


def test_builtin_anyrouter_uses_new_checkin_endpoint(monkeypatch):
	monkeypatch.delenv('PROVIDERS', raising=False)

	config = AppConfig.load_from_env()

	assert config.providers['anyrouter'].sign_in_path == '/api/user/checkin'
	assert config.providers['agentrouter'].sign_in_path is None
	assert ProviderConfig(name='custom', domain='https://custom.example.com').sign_in_path == '/api/user/sign_in'


def test_token_only_account_does_not_require_api_user(monkeypatch):
	monkeypatch.setenv('ANYROUTER_ACCOUNTS', json.dumps([{'token': 'pat_test'}]))

	accounts = load_accounts_config()

	assert accounts is not None
	assert accounts[0].has_access_token()
	assert accounts[0].api_user is None


def test_access_token_is_sent_as_bearer_auth(monkeypatch):
	monkeypatch.delenv('CHECKIN_PROXY_URL', raising=False)
	seen: list[tuple[str, dict]] = []

	class FakeClient:
		def __init__(self, **kwargs):
			self.cookies = type('Cookies', (), {'update': lambda _self, cookies: None})()

		def __enter__(self):
			return self

		def __exit__(self, *exc_info):
			return False

		def get(self, url, headers=None, timeout=None):
			seen.append((url, dict(headers or {})))
			return httpx.Response(200, json={'success': True, 'data': {'quota': 0, 'used_quota': 0}})

		def post(self, url, headers=None, timeout=None):
			seen.append((url, dict(headers or {})))
			return httpx.Response(200, json={'success': True})

	monkeypatch.setattr(checkin.httpx, 'Client', FakeClient)
	provider = ProviderConfig(name='anyrouter', domain='https://anyrouter.top', sign_in_path='/api/user/checkin')
	account = AccountConfig(cookies=None, token='pat_test')

	success, _, _ = checkin.run_check_in_requests(
		{},
		account,
		'token-account',
		provider,
		token=account.token,
	)

	assert success
	assert all(headers['Authorization'] == 'Bearer pat_test' for _, headers in seen)
	assert any(url == 'https://anyrouter.top/api/user/checkin' for url, _ in seen)
