import pytest

from app.agents.browser_automation import BrowserAction, BrowserActionKind
from app.agents.browser_provider import MockBrowserProvider


@pytest.mark.asyncio
async def test_mock_provider_creates_isolated_user_sessions():
    provider = MockBrowserProvider()
    first = await provider.create_session("user-a", {"example.com"})
    second = await provider.create_session("user-b", {"example.com"})
    assert first.session_id != second.session_id
    with pytest.raises(PermissionError, match="not found"):
        await provider.execute("user-b", first.session_id, BrowserAction(BrowserActionKind.SNAPSHOT))


@pytest.mark.asyncio
async def test_mock_provider_navigates_and_returns_bounded_snapshot_receipt():
    provider = MockBrowserProvider()
    session = await provider.create_session("user-a", {"example.com"})
    nav = await provider.execute(
        "user-a", session.session_id,
        BrowserAction(BrowserActionKind.NAVIGATE, url="https://example.com/dashboard"),
    )
    assert nav.status == "completed"
    assert nav.verified is True
    assert nav.origin == "https://example.com"
    snap = await provider.execute(
        "user-a", session.session_id, BrowserAction(BrowserActionKind.SNAPSHOT)
    )
    assert snap.snapshot == "Mock snapshot for https://example.com"
    assert len(snap.snapshot) <= 12_000


@pytest.mark.asyncio
async def test_mock_provider_requires_approval_for_interactions():
    provider = MockBrowserProvider()
    session = await provider.create_session("user-a", {"example.com"})
    await provider.execute(
        "user-a", session.session_id,
        BrowserAction(BrowserActionKind.NAVIGATE, url="https://example.com"),
    )
    action = BrowserAction(BrowserActionKind.FILL, selector="#email", value="private@example.com")
    with pytest.raises(PermissionError, match="approval"):
        await provider.execute("user-a", session.session_id, action)
    receipt = await provider.execute("user-a", session.session_id, action, approved=True)
    assert receipt.status == "completed"
    assert "private@example.com" not in repr(receipt)


@pytest.mark.asyncio
async def test_mock_provider_rejects_unapproved_domain():
    provider = MockBrowserProvider()
    session = await provider.create_session("user-a", {"example.com"})
    with pytest.raises(ValueError, match="allowlist"):
        await provider.execute(
            "user-a", session.session_id,
            BrowserAction(BrowserActionKind.NAVIGATE, url="https://evil.example"),
        )


@pytest.mark.asyncio
async def test_mock_provider_closes_sessions_and_prevents_reuse():
    provider = MockBrowserProvider()
    session = await provider.create_session("user-a", {"example.com"})
    assert await provider.close_session("user-a", session.session_id) is True
    with pytest.raises(PermissionError, match="closed"):
        await provider.execute(
            "user-a", session.session_id,
            BrowserAction(BrowserActionKind.NAVIGATE, url="https://example.com"),
        )


@pytest.mark.asyncio
async def test_mock_provider_does_not_allow_interaction_before_navigation():
    provider = MockBrowserProvider()
    session = await provider.create_session("user-a", {"example.com"})
    with pytest.raises(RuntimeError, match="Navigate"):
        await provider.execute(
            "user-a", session.session_id,
            BrowserAction(BrowserActionKind.CLICK, selector="#continue"),
            approved=True,
        )

