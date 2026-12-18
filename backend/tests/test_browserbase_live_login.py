import pytest

from app.agents.browserbase_live_login import BrowserbaseLiveLoginProvider


class FakeResponse:
    def __init__(self, payload=None, status_code=200):
        self.payload = payload or {}
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError("HTTP error")

    def json(self):
        return self.payload


class FakeClient:
    calls = []

    def __init__(self, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def post(self, url, **kwargs):
        self.calls.append(("POST", url, kwargs))
        return FakeResponse({"id": "remote-session-123", "connectUrl": "wss://connect.browserbase.com/session"})

    async def get(self, url, **kwargs):
        self.calls.append(("GET", url, kwargs))
        return FakeResponse({"debuggerFullscreenUrl": "https://debug.browserbase.com/session/temporary"})


@pytest.mark.asyncio
async def test_manual_login_session_uses_persistent_context_and_short_lived_live_view():
    FakeClient.calls = []
    provider = BrowserbaseLiveLoginProvider(
        "server-key", "project-id", http_client_factory=FakeClient
    )
    session_id = await provider.create_manual_login_session("ctx_123", "example.com")
    live_url = await provider.get_live_view_url(session_id)

    assert session_id == "remote-session-123"
    assert live_url == "https://debug.browserbase.com/session/temporary"
    create_call = FakeClient.calls[0]
    assert create_call[0] == "POST"
    assert create_call[1] == "https://www.browserbase.com/v1/sessions"
    assert create_call[2]["json"]["browserSettings"]["allowedDomains"] == ["example.com"]
    assert create_call[2]["json"]["browserSettings"]["context"] == {"id": "ctx_123", "persist": True}
    assert create_call[2]["json"]["browserSettings"]["recordSession"] is False
    assert create_call[2]["json"]["browserSettings"]["logSession"] is False
    debug_call = FakeClient.calls[1]
    assert debug_call[0] == "GET"
    assert debug_call[2]["params"] == {"expiresIn": 240}


@pytest.mark.asyncio
async def test_manual_login_rejects_live_view_urls_outside_browserbase_domain():
    class UnsafeClient(FakeClient):
        async def get(self, url, **kwargs):
            return FakeResponse({"debuggerFullscreenUrl": "https://evil.example/steal"})

    provider = BrowserbaseLiveLoginProvider(
        "server-key", "project-id", http_client_factory=UnsafeClient
    )
    session_id = await provider.create_manual_login_session("ctx_123", "example.com")
    with pytest.raises(Exception, match="unsafe Live View URL"):
        await provider.get_live_view_url(session_id)

