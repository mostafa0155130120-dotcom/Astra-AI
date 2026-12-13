from cryptography.fernet import Fernet

from app.core.config import settings
from app.integrations.gmail import _fernet, build_authorization_url


def test_gmail_authorization_url_uses_offline_send_only_consent(monkeypatch):
    monkeypatch.setattr(settings, "google_oauth_client_id", "test-client-id")
    monkeypatch.setattr(settings, "google_oauth_client_secret", "test-client-secret")
    monkeypatch.setattr(settings, "google_oauth_redirect_uri", "https://example.test/integrations/gmail/callback")
    url = build_authorization_url(42)

    assert url.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert "access_type=offline" in url
    assert "prompt=consent" in url
    assert "gmail.send" in url
    assert "gmail.modify" not in url


def test_gmail_refresh_token_encryption_round_trip(monkeypatch):
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "integration_encryption_key", key)

    encrypted = _fernet().encrypt(b"refresh-token")
    assert _fernet().decrypt(encrypted) == b"refresh-token"
    assert b"refresh-token" not in encrypted
