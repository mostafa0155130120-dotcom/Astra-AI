import pytest

from app.agents.browser_automation import BrowserAction, BrowserActionKind
from app.agents.browserbase_provider import BrowserbaseProvider


class FakeResponse:
    status_code = 201

    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


class FakeHttpClient:
    calls = []

    def __init__(self, **kwargs):
        self.kwargs = kwargs

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        if url.endswith("/contexts"):
            return FakeResponse({"id": "context-123"})
        if url.endswith("/sessions"):
            return FakeResponse({
                "id": "remote-session-123",
                "connectUrl": "wss://connect.browserbase.test/session",
            })
        return FakeResponse({"status": "REQUEST_RELEASE"})

    async def delete(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return FakeResponse({"deleted": True})


class FakeLocator:
    def __init__(self, page, selector):
        self.page = page
        self.selector = selector

    async def inner_text(self, timeout=None):
        return "Example page body"

    async def count(self):
        return 1 if self.selector in self.page.consent_buttons else 0

    async def is_visible(self):
        return self.selector in self.page.consent_buttons

    async def fill(self, value, timeout=None):
        self.page.filled = value

    async def input_value(self, timeout=None):
        return self.page.filled

    async def select_option(self, value, timeout=None):
        self.page.selected = value

    async def click(self, timeout=None):
        self.page.clicked = True
        if self.selector in self.page.consent_buttons:
            self.page.consent_clicked = self.selector

    async def press(self, value, timeout=None):
        self.page.pressed = value


class FakeMouse:
    async def wheel(self, x, y):
        return None


class FakePage:
    def __init__(self):
        self.url = "about:blank"
        self.filled = None
        self.selected = None
        self.clicked = False
        self.pressed = None
        self.mouse = FakeMouse()
        self.consent_buttons = set()
        self.consent_clicked = None

    async def goto(self, url, wait_until=None, timeout=None):
        self.url = getattr(self, "redirect_url", url)

    def locator(self, selector):
        return FakeLocator(self, selector)

    async def title(self):
        return "Example"

class FakeContext:
    def __init__(self):
        self.pages = [FakePage()]
        self.route_handler = None

    async def route(self, pattern, handler):
        self.route_handler = handler

    async def new_page(self):
        page = FakePage()
        self.pages.append(page)
        return page

class FakeBrowser:
    def __init__(self):
        self.contexts = [FakeContext()]
        self.closed = False

    async def close(self):
        self.closed = True

class FakeChromium:
    def __init__(self, browser):
        self.browser = browser

    async def connect_over_cdp(self, url, timeout=None):
        assert url.startswith("wss://")
        return self.browser

class FakePlaywright:
    def __init__(self, browser):
        self.chromium = FakeChromium(browser)

class FakePlaywrightManager:
    def __init__(self, browser):
        self.browser = browser

    async def start(self):
        return FakePlaywright(self.browser)

    async def stop(self):
        return None


@pytest.fixture
def provider_and_fakes():
    FakeHttpClient.calls = []
    browser = FakeBrowser()
    provider = BrowserbaseProvider(
        "server-side-test-key",
        "project-123",
        http_client_factory=FakeHttpClient,
        playwright_factory=lambda: FakePlaywrightManager(browser),
    )
    return provider, browser


@pytest.mark.asyncio
async def test_browserbase_runs_bounded_actions_in_isolated_remote_session(provider_and_fakes):
    provider, browser = provider_and_fakes
    result = await provider.run_actions(
        "user-1",
        {"example.com"},
        [
            BrowserAction(BrowserActionKind.NAVIGATE, url="https://example.com"),
            BrowserAction(BrowserActionKind.SNAPSHOT),
            BrowserAction(BrowserActionKind.FILL, selector="#email", value="private@example.com"),
        ],
        approved_action_indexes={2},
    )

    assert result.provider == "browserbase"
    assert result.provider_session_id == "remote-session-123"
    assert [item.status for item in result.actions] == ["completed"] * 3
    assert result.actions[0].verified is True
    assert result.actions[1].snapshot == "Example page body"
    assert result.actions[2].verified is True
    assert "private@example.com" not in repr(result)
    assert browser.closed is True

    create_url, create_kwargs = FakeHttpClient.calls[0]
    # Pin the complete API origin: a path-only assertion would miss host regressions.
    assert create_url == "https://www.browserbase.com/v1/sessions"
    assert create_kwargs["headers"]["X-BB-API-Key"] == "server-side-test-key"
    assert create_kwargs["json"]["browserSettings"]["allowedDomains"] == ["example.com"]
    assert create_kwargs["json"]["browserSettings"]["recordSession"] is False
    assert create_kwargs["json"]["browserSettings"]["logSession"] is False
    assert create_kwargs["json"]["timeout"] <= 300
    release_url, release_kwargs = FakeHttpClient.calls[1]
    assert release_url == "https://www.browserbase.com/v1/sessions/remote-session-123"
    assert release_kwargs["headers"]["X-BB-API-Key"] == "server-side-test-key"


@pytest.mark.asyncio
async def test_browserbase_rejects_unapproved_mutating_action_before_network(provider_and_fakes):
    provider, _ = provider_and_fakes
    with pytest.raises(PermissionError, match="explicit approval"):
        await provider.run_actions(
            "user-1",
            {"example.com"},
            [BrowserAction(BrowserActionKind.CLICK, selector="#submit")],
        )
    assert FakeHttpClient.calls == []


@pytest.mark.asyncio
async def test_browserbase_rejects_unapproved_domains_before_network(provider_and_fakes):
    provider, _ = provider_and_fakes
    with pytest.raises(ValueError, match="allowlist"):
        await provider.run_actions(
            "user-1",
            {"example.com"},
            [BrowserAction(BrowserActionKind.NAVIGATE, url="https://evil.example")],
        )
    assert FakeHttpClient.calls == []


@pytest.mark.asyncio
async def test_browserbase_requires_authenticated_user(provider_and_fakes):
    provider, _ = provider_and_fakes
    with pytest.raises(PermissionError, match="authenticated user"):
        await provider.run_actions(
            "",
            {"example.com"},
            [BrowserAction(BrowserActionKind.NAVIGATE, url="https://example.com")],
        )

@pytest.mark.asyncio
async def test_browserbase_blocks_unapproved_subresource_hosts(provider_and_fakes):
    provider, browser = provider_and_fakes
    await provider.run_actions(
        "user-1",
        {"example.com"},
        [BrowserAction(BrowserActionKind.NAVIGATE, url="https://example.com")],
    )
    context = browser.contexts[0]
    assert context.route_handler is not None

    class FakeRequest:
        url = "https://tracker.example.net/pixel"

    class FakeRoute:
        request = FakeRequest()
        aborted = False
        continued = False

        async def abort(self):
            self.aborted = True

        async def continue_(self):
            self.continued = True

    route = FakeRoute()
    await context.route_handler(route)
    assert route.aborted is True
    assert route.continued is False

@pytest.mark.asyncio
async def test_browserbase_requires_navigation_before_interaction(provider_and_fakes):
    from app.agents.browserbase_provider import BrowserProviderError

    provider, browser = provider_and_fakes
    with pytest.raises(BrowserProviderError, match="not yet verified|failed"):
        await provider.run_actions(
            "user-1",
            {"example.com"},
            [BrowserAction(BrowserActionKind.CLICK, selector="#submit")],
            approved_action_indexes={0},
        )
    assert browser.closed is True

@pytest.mark.asyncio
async def test_browserbase_rejects_navigation_redirect_to_another_host(provider_and_fakes):
    from app.agents.browserbase_provider import BrowserProviderError

    provider, browser = provider_and_fakes
    browser.contexts[0].pages[0].redirect_url = "https://other.example.net/"
    with pytest.raises(BrowserProviderError):
        await provider.run_actions(
            "user-1",
            {"example.com", "other.example.net"},
            [BrowserAction(BrowserActionKind.NAVIGATE, url="https://example.com/")],
        )
    assert browser.closed is True

@pytest.mark.asyncio
async def test_browserbase_defaults_to_rejecting_optional_cookies_for_guest_sessions(provider_and_fakes):
    provider, browser = provider_and_fakes
    page = browser.contexts[0].pages[0]
    page.consent_buttons.add("button#onetrust-reject-all-handler")

    result = await provider.run_actions(
        "user-1",
        {"example.com"},
        [BrowserAction(BrowserActionKind.NAVIGATE, url="https://example.com")],
    )

    assert page.consent_clicked == "button#onetrust-reject-all-handler"
    assert "rejected optional cookies" in result.actions[0].note


@pytest.mark.asyncio
async def test_browserbase_accepts_all_cookies_only_when_explicitly_selected(provider_and_fakes):
    provider, browser = provider_and_fakes
    page = browser.contexts[0].pages[0]
    page.consent_buttons.add("button#onetrust-accept-btn-handler")

    result = await provider.run_actions(
        "user-1",
        {"example.com"},
        [BrowserAction(BrowserActionKind.NAVIGATE, url="https://example.com")],
        cookie_policy="accept_all",
    )

    assert page.consent_clicked == "button#onetrust-accept-btn-handler"
    assert "user's explicit request" in result.actions[0].note


@pytest.mark.asyncio
async def test_browserbase_ask_cookie_policy_never_clicks_consent_banner(provider_and_fakes):
    provider, browser = provider_and_fakes
    page = browser.contexts[0].pages[0]
    page.consent_buttons.update({
        "button#onetrust-reject-all-handler",
        "button#onetrust-accept-btn-handler",
    })

    result = await provider.run_actions(
        "user-1",
        {"example.com"},
        [BrowserAction(BrowserActionKind.NAVIGATE, url="https://example.com")],
        cookie_policy="ask",
    )

    assert page.consent_clicked is None
    assert "user choice is required" in result.actions[0].note


@pytest.mark.asyncio
async def test_browserbase_does_not_accept_all_when_reject_optional_is_unavailable(provider_and_fakes):
    provider, browser = provider_and_fakes
    page = browser.contexts[0].pages[0]
    page.consent_buttons.add("button#onetrust-accept-btn-handler")

    result = await provider.run_actions(
        "user-1",
        {"example.com"},
        [BrowserAction(BrowserActionKind.NAVIGATE, url="https://example.com")],
    )

    assert page.consent_clicked is None
    assert "no optional cookies were accepted" in result.actions[0].note


@pytest.mark.asyncio
async def test_browserbase_context_lifecycle_and_explicit_session_binding(provider_and_fakes):
    provider, _ = provider_and_fakes

    context_id = await provider.create_context("  Example   account  ")
    assert context_id == "context-123"
    create_context_url, create_context_kwargs = FakeHttpClient.calls[0]
    assert create_context_url == "https://www.browserbase.com/v1/contexts"
    assert create_context_kwargs["json"] == {"name": "Example account"}

    result = await provider.run_actions(
        "user-1",
        {"example.com"},
        [BrowserAction(BrowserActionKind.NAVIGATE, url="https://example.com")],
        context_id=context_id,
        persist_context=True,
    )
    assert result.status == "completed"
    session_call = next(call for call in FakeHttpClient.calls if call[0].endswith("/sessions"))
    assert session_call[1]["json"]["browserSettings"]["context"] == {
        "id": "context-123",
        "persist": True,
    }

    await provider.delete_context(context_id)
    delete_url, delete_kwargs = FakeHttpClient.calls[-1]
    assert delete_url == "https://www.browserbase.com/v1/contexts/context-123"
    assert delete_kwargs["headers"]["X-BB-API-Key"] == "server-side-test-key"


@pytest.mark.asyncio
async def test_browserbase_rejects_context_persistence_without_context_id(provider_and_fakes):
    provider, _ = provider_and_fakes
    with pytest.raises(ValueError, match="requires a Context ID"):
        await provider.run_actions(
            "user-1",
            {"example.com"},
            [BrowserAction(BrowserActionKind.NAVIGATE, url="https://example.com")],
            persist_context=True,
        )
    assert FakeHttpClient.calls == []


@pytest.mark.asyncio
async def test_browserbase_rejects_unsafe_context_id_before_network(provider_and_fakes):
    provider, _ = provider_and_fakes
    with pytest.raises(ValueError, match="Invalid Browserbase Context ID"):
        await provider.delete_context("../other-context")
    assert FakeHttpClient.calls == []

