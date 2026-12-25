import pytest
from urllib.parse import parse_qs, urlparse
from datetime import datetime, timedelta, timezone
import json

from app.agents.commands import MEMORY_SAVE, TASK_CREATE
from app.agents.tools import should_persist_task_plan
from app.core.config import settings
from app.integrations.gmail import build_google_login_url, oauth_state_purpose, _verify_google_identity_token
import jwt


def test_google_login_url_uses_oidc_scopes_and_signed_nonce(monkeypatch):
    monkeypatch.setattr(settings, "google_oauth_client_id", "astra-test-client.apps.googleusercontent.com")
    monkeypatch.setattr(settings, "google_oauth_client_secret", "test-secret")
    monkeypatch.setattr(settings, "google_oauth_redirect_uri", "https://api.example.test/integrations/gmail/callback")
    url = build_google_login_url()
    query = parse_qs(urlparse(url).query)
    assert url.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert query["scope"] == ["openid email profile"]
    assert query["redirect_uri"] == ["https://api.example.test/integrations/gmail/callback"]
    claims = jwt.decode(query["state"][0], settings.secret_key, algorithms=["HS256"])
    assert claims["purpose"] == "astra-login"
    assert claims["nonce"] == query["nonce"][0]
    assert oauth_state_purpose(query["state"][0]) == "astra-login"


def test_invalid_google_oauth_state_has_no_purpose():
    assert oauth_state_purpose("not-a-signed-state") is None


def test_natural_language_reminder_is_a_task_command():
    message = "Remind me to submit the database assignment tomorrow"
    match = TASK_CREATE.search(message)
    assert match is not None
    assert message[match.end():].strip() == "submit the database assignment tomorrow"


def test_arabic_reminder_is_a_task_command():
    message = "فكرني أراجع المحاضرة بكرة"
    match = TASK_CREATE.search(message)
    assert match is not None
    assert message[match.end():].strip() == "أراجع المحاضرة بكرة"


def test_explicit_memory_requests_are_detected_without_a_manual_form():
    assert MEMORY_SAVE.search("Remember that I prefer concise answers")
    assert MEMORY_SAVE.search("افتكر إن عندي امتحان يوم الخميس")


def test_requested_task_plans_are_persisted_automatically():
    assert should_persist_task_plan("Make me a study plan for the next two weeks")
    assert should_persist_task_plan("فكرني أخلص مشروع الداتا بكرة")
    assert not should_persist_task_plan("Should I create tasks for this?")
    assert not should_persist_task_plan("Don't create tasks for this plan")


def test_agent_router_selects_task_and_memory_from_conversational_requests():
    from app.agents.graph import route

    assert route("Remind me to submit the database assignment tomorrow") == "task"
    assert route("Remember that I prefer concise answers") == "memory"
    assert route("خلي بالك إن عندي امتحان الخميس") == "memory"


def test_user_requested_week_plan_is_persisted_but_ambiguous_action_plan_is_not():
    assert should_persist_task_plan("Plan my study week")
    assert should_persist_task_plan("Make me a study plan for two weeks")
    assert not should_persist_task_plan("Research this topic and create an action plan")


@pytest.mark.asyncio
async def test_natural_reminder_creates_a_verified_task_without_sidebar_form():
    from app.agents.tools import execute_native_agent

    class FakeSession:
        def __init__(self):
            self.added = []
            self.flush_calls = 0

        def add(self, item):
            self.added.append(item)

        async def flush(self):
            self.flush_calls += 1
            for item in self.added:
                item.id = 902

        async def refresh(self, item):
            return None

    db = FakeSession()
    answer = await execute_native_agent(
        "task", "Remind me to submit the database assignment tomorrow", 41, db
    )
    assert "Task created. ID #902" in answer
    assert db.added[0].description == "submit the database assignment tomorrow"
    assert db.flush_calls == 1


def test_google_id_token_is_verified_against_matching_rs256_jwks():
    from cryptography.hazmat.primitives.asymmetric import rsa

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(public_key))
    jwk.update({"kid": "google-test-key", "alg": "RS256", "use": "sig"})
    now = datetime.now(timezone.utc)
    claims = {
        "iss": "https://accounts.google.com",
        "aud": "astra-test-client",
        "sub": "google-user-123",
        "email": "person@example.com",
        "email_verified": True,
        "nonce": "nonce-123",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=5)).timestamp()),
    }
    token = jwt.encode(claims, private_key, algorithm="RS256", headers={"kid": "google-test-key"})
    verified = _verify_google_identity_token(
        token, {"keys": [jwk]}, "astra-test-client", "nonce-123"
    )
    assert verified["sub"] == "google-user-123"
    assert verified["email"] == "person@example.com"


def test_google_id_token_rejects_wrong_nonce():
    from cryptography.hazmat.primitives.asymmetric import rsa

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(public_key))
    jwk.update({"kid": "google-test-key", "alg": "RS256", "use": "sig"})
    now = datetime.now(timezone.utc)
    token = jwt.encode({
        "iss": "accounts.google.com", "aud": "astra-test-client", "sub": "user",
        "email": "person@example.com", "email_verified": True, "nonce": "actual",
        "iat": int(now.timestamp()), "exp": int((now + timedelta(minutes=5)).timestamp()),
    }, private_key, algorithm="RS256", headers={"kid": "google-test-key"})
    from fastapi import HTTPException
    with pytest.raises(HTTPException):
        _verify_google_identity_token(token, {"keys": [jwk]}, "astra-test-client", "expected")
