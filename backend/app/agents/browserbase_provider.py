"""Browserbase execution and explicit Context lifecycle primitives.

Runs remain ephemeral by default. Context support is opt-in and deliberately
separate from user-facing persistence until ownership, encryption, and locking
are implemented by the authenticated API layer.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable
from urllib.parse import urlsplit
from uuid import uuid4

import httpx

from app.agents.browser_automation import (
    BrowserAction,
    BrowserActionKind,
    BrowserPolicyError,
    BrowserRunBudget,
    action_requires_approval,
    validate_action,
    validate_target_url,
)

BROWSERBASE_API_URL = "https://www.browserbase.com/v1"
MAX_ACTIONS_PER_RUN = 20
MAX_SNAPSHOT_CHARS = 12_000
MAX_SESSION_SECONDS = 300

COOKIE_CONSENT_SELECTORS = {
    "reject_optional": (
        "button#onetrust-reject-all-handler",
        "#CybotCookiebotDialogBodyButtonDecline",
        "button#didomi-notice-disagree-button",
        "[data-testid='uc-deny-all-button']",
        "button[aria-label='Reject all']",
        "button[aria-label='Reject optional cookies']",
        "button:has-text('Reject all')",
        "button:has-text('Reject optional')",
        "button:has-text('Only necessary')",
        "button:has-text('رفض الكل')",
        "button:has-text('قبول الضروري فقط')",
    ),
    "accept_all": (
        "button#onetrust-accept-btn-handler",
        "#CybotCookiebotDialogBodyLevelButtonLevelOptinAllowAll",
        "button#didomi-notice-agree-button",
        "[data-testid='uc-accept-all-button']",
        "button[aria-label='Accept all']",
        "button:has-text('Accept all')",
        "button:has-text('Accept all cookies')",
        "button:has-text('قبول الكل')",
    ),
}


class BrowserProviderError(RuntimeError):
    """A remote browser operation failed without a verified completion."""


@dataclass(frozen=True)
class BrowserbaseActionReceipt:
    action_id: str
    kind: str
    status: str
    verified: bool
    origin: str | None
    title: str | None
    snapshot: str | None
    completed_at: str
    note: str


@dataclass(frozen=True)
class BrowserbaseRunReceipt:
    provider: str
    provider_session_id: str
    status: str
    actions: tuple[BrowserbaseActionReceipt, ...]
    note: str


def _default_playwright_factory():
    from playwright.async_api import async_playwright

    return async_playwright()





async def _apply_cookie_consent(page: Any, policy: str) -> str | None:
    """Handle only clearly labelled consent controls; never guess or accept implicitly."""
    if policy == "ask":
        return "Cookie banner left untouched; user choice is required."
    selectors = COOKIE_CONSENT_SELECTORS.get(policy)
    if selectors is None:
        raise BrowserPolicyError("Unsupported cookie consent policy.")
    for selector in selectors:
        try:
            control = page.locator(selector)
            if await control.count() and await control.is_visible():
                await control.click(timeout=2_500)
                if policy == "reject_optional":
                    return "Cookie consent handled: rejected optional cookies; necessary cookies remain available."
                return "Cookie consent handled: accepted all cookies at the user's explicit request."
        except Exception:
            continue
    return (
        "No unambiguous reject-optional control was found; no optional cookies were accepted."
        if policy == "reject_optional"
        else "No unambiguous accept-all control was found; cookie preferences were left unchanged."
    )


class BrowserbaseProvider:
    """Run approved structured actions in short-lived Browserbase sessions.

    The API key and project ID are server-side only. A fresh Browserbase session
    is created per run, with allowed-domain navigation restrictions and session
    recording/logging disabled. No local browser profile is ever consulted.
    """

    def __init__(
        self,
        api_key: str,
        project_id: str,
        *,
        api_url: str = BROWSERBASE_API_URL,
        http_client_factory: Callable[..., Any] = httpx.AsyncClient,
        playwright_factory: Callable[[], Any] = _default_playwright_factory,
    ) -> None:
        if not api_key or not project_id:
            raise ValueError("Browserbase API key and project ID are required.")
        if not api_url.startswith("https://"):
            raise ValueError("Browserbase API endpoint must use HTTPS.")
        self._api_key = api_key
        self._project_id = project_id
        self._api_url = api_url.rstrip("/")
        self._http_client_factory = http_client_factory
        self._playwright_factory = playwright_factory

    async def create_context(self, name: str) -> str:
        """Create an isolated Browserbase Context; callers must encrypt and owner-scope its ID."""
        safe_name = " ".join(str(name or "").split())[:120]
        if not safe_name:
            raise ValueError("A non-empty Browserbase Context name is required.")
        async with self._http_client_factory(timeout=20.0) as client:
            response = await client.post(
                f"{self._api_url}/contexts",
                headers={
                    "X-BB-API-Key": self._api_key,
                    "Content-Type": "application/json",
                },
                json={"name": safe_name},
            )
            response.raise_for_status()
            payload = response.json()
        context_id = payload.get("id") if isinstance(payload, dict) else None
        if not isinstance(context_id, str) or not context_id or len(context_id) > 200:
            raise BrowserProviderError("Browserbase returned an invalid Context response.")
        return context_id

    async def delete_context(self, context_id: str) -> None:
        """Delete a remote Context after the caller verifies ownership."""
        if not isinstance(context_id, str) or not context_id or len(context_id) > 200:
            raise ValueError("A valid Browserbase Context ID is required.")
        if any(char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for char in context_id):
            raise ValueError("Invalid Browserbase Context ID.")
        async with self._http_client_factory(timeout=20.0) as client:
            response = await client.delete(
                f"{self._api_url}/contexts/{context_id}",
                headers={"X-BB-API-Key": self._api_key},
            )
            if response.status_code not in (200, 202, 204, 404):
                response.raise_for_status()

    async def _create_remote_session(
        self,
        allowed_domains: set[str],
        *,
        context_id: str | None = None,
        persist_context: bool = False,
    ) -> dict[str, Any]:
        if persist_context and not context_id:
            raise ValueError("Context persistence requires a Context ID.")
        browser_settings = {
            "allowedDomains": sorted(allowed_domains),
            "recordSession": False,
            "logSession": False,
        }
        if context_id:
            if len(context_id) > 200 or any(
                char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_"
                for char in context_id
            ):
                raise ValueError("Invalid Browserbase Context ID.")
            browser_settings["context"] = {
                "id": context_id,
                "persist": bool(persist_context),
            }
        payload = {
            "projectId": self._project_id,
            "timeout": MAX_SESSION_SECONDS,
            "browserSettings": browser_settings,
        }
        async with self._http_client_factory(timeout=20.0) as client:
            response = await client.post(
                f"{self._api_url}/sessions",
                headers={
                    "X-BB-API-Key": self._api_key,
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            response.raise_for_status()
            session = response.json()
        if not isinstance(session, dict) or not session.get("id") or not session.get("connectUrl"):
            raise BrowserProviderError("Browserbase returned an incomplete session response.")
        return session

    async def _release_remote_session(self, session_id: str) -> None:
        # Browser.close normally ends the CDP session. This API fallback handles
        # failures that happen before the websocket connection is established.
        try:
            async with self._http_client_factory(timeout=10.0) as client:
                response = await client.post(
                    f"{self._api_url}/sessions/{session_id}",
                    headers={"X-BB-API-Key": self._api_key, "Content-Type": "application/json"},
                    json={"status": "REQUEST_RELEASE"},
                )
                if response.status_code not in (200, 202, 204, 404, 409):
                    response.raise_for_status()
        except Exception:
            # Never mask the original browser error with a cleanup error.
            return

    async def run_actions(
        self,
        user_id: str,
        allowed_domains: set[str] | frozenset[str],
        actions: list[BrowserAction],
        *,
        approved_action_indexes: set[int] | frozenset[int] = frozenset(),
        cookie_policy: str = "reject_optional",
        context_id: str | None = None,
        persist_context: bool = False,
    ) -> BrowserbaseRunReceipt:
        """Execute a single bounded run; each mutating action needs its own approval.

        Approval grants must be consumed and bound to each exact action by the
        authenticated API before this method is called. Indexes only carry that
        already-verified decision into this provider boundary.
        """
        if not user_id or not str(user_id).strip():
            raise PermissionError("An authenticated user is required.")
        if cookie_policy not in {"reject_optional", "accept_all", "ask"}:
            raise BrowserPolicyError("Unsupported cookie consent policy.")
        if not actions or len(actions) > MAX_ACTIONS_PER_RUN:
            raise BrowserPolicyError("A browser run must contain between 1 and 20 actions.")
        normalized_domains = frozenset(
            str(domain).strip().lower().rstrip(".") for domain in allowed_domains
        )
        if not normalized_domains:
            raise BrowserPolicyError("At least one approved website domain is required.")
        if any(index < 0 or index >= len(actions) for index in approved_action_indexes):
            raise BrowserPolicyError("The approval set contains an invalid action index.")

        validated_actions: list[BrowserAction] = []
        for index, action in enumerate(actions):
            approved = index in approved_action_indexes
            if action_requires_approval(action.kind) and not approved:
                raise PermissionError("Every state-changing browser action requires explicit approval.")
            validated_actions.append(
                validate_action(action, normalized_domains, approved=approved)
            )
        BrowserRunBudget().validate_count(len(validated_actions))

        remote_session = await self._create_remote_session(
            set(normalized_domains),
            context_id=context_id,
            persist_context=persist_context,
        )
        session_id = str(remote_session["id"])
        receipts: list[BrowserbaseActionReceipt] = []
        browser = None
        manager = self._playwright_factory()
        try:
            playwright = await manager.start()
            browser = await playwright.chromium.connect_over_cdp(
                str(remote_session["connectUrl"]), timeout=15_000
            )
            contexts = browser.contexts
            if not contexts:
                raise BrowserProviderError("The remote browser did not provide a browser context.")
            context = contexts[0]

            async def enforce_request_allowlist(route):
                try:
                    validate_target_url(route.request.url, normalized_domains)
                except (BrowserPolicyError, ValueError):
                    await route.abort()
                    return
                await route.continue_()

            # Apply the exact-host HTTPS policy to subresources as well as
            # top-level navigations. Unlisted CDNs must be added explicitly.
            await context.route("**/*", enforce_request_allowlist)
            pages = context.pages
            page = pages[0] if pages else await context.new_page()

            for action in validated_actions:
                snapshot = None
                verified = False
                note = "The browser provider completed the requested interaction."
                try:
                    consent_note = None
                    if action.kind is not BrowserActionKind.NAVIGATE:
                        if not page.url.startswith("https://"):
                            raise BrowserPolicyError("Navigate to an approved website before interacting with its page.")
                        validate_target_url(page.url, normalized_domains)

                    if action.kind is BrowserActionKind.NAVIGATE:
                        await page.goto(action.url, wait_until="domcontentloaded", timeout=15_000)
                        consent_note = await _apply_cookie_consent(page, cookie_policy)
                    else:
                        consent_note = await _apply_cookie_consent(page, cookie_policy)
                        if action.kind is BrowserActionKind.SNAPSHOT:
                            snapshot = (await page.locator("body").inner_text(timeout=8_000))[:MAX_SNAPSHOT_CHARS]
                            verified = True
                        elif action.kind is BrowserActionKind.CLICK:
                            await page.locator(action.selector).click(timeout=8_000)
                        elif action.kind is BrowserActionKind.FILL:
                            locator = page.locator(action.selector)
                            await locator.fill(action.value, timeout=8_000)
                            verified = await locator.input_value(timeout=3_000) == action.value
                        elif action.kind is BrowserActionKind.SELECT_OPTION:
                            locator = page.locator(action.selector)
                            await locator.select_option(action.value, timeout=8_000)
                            verified = await locator.input_value(timeout=3_000) == action.value
                        elif action.kind is BrowserActionKind.PRESS:
                            await page.locator(action.selector).press(action.value, timeout=8_000)
                        elif action.kind is BrowserActionKind.SCROLL:
                            await page.mouse.wheel(0, 700)
                            verified = True

                    current_url = page.url
                    if current_url.startswith("https://"):
                        validate_target_url(current_url, normalized_domains)
                    parsed = urlsplit(current_url) if current_url.startswith("https://") else None
                    origin = f"{parsed.scheme}://{parsed.netloc}" if parsed else None
                    title = (await page.title())[:300] if current_url else None
                    if action.kind is BrowserActionKind.NAVIGATE:
                        expected_host = (urlsplit(action.url).hostname or "").lower()
                        actual_host = (urlsplit(current_url).hostname or "").lower()
                        verified = bool(
                            origin
                            and expected_host == actual_host
                            and validate_target_url(current_url, normalized_domains)
                        )
                        if not verified:
                            raise BrowserProviderError("Navigation did not reach the approved target host.")
                    if action.kind in {BrowserActionKind.CLICK, BrowserActionKind.PRESS}:
                        note = "Action dispatched; its business-level outcome is not yet independently verified."
                    if consent_note:
                        note = f"{note} {consent_note}"
                    receipts.append(
                        BrowserbaseActionReceipt(
                            action_id=uuid4().hex,
                            kind=action.kind.value,
                            status="completed",
                            verified=verified,
                            origin=origin,
                            title=title,
                            snapshot=snapshot,
                            completed_at=datetime.now(timezone.utc).isoformat(),
                            note=note,
                        )
                    )
                except Exception as exc:
                    raise BrowserProviderError(
                        f"Browser action {action.kind.value} failed; completion was not verified."
                    ) from exc

            return BrowserbaseRunReceipt(
                provider="browserbase",
                provider_session_id=session_id,
                status="completed",
                actions=tuple(receipts),
                note="Ephemeral cloud browser run completed. The remote session is released after this request.",
            )
        finally:
            if browser is not None:
                try:
                    await browser.close()
                except Exception:
                    # Always attempt the provider-side release even when the
                    # local CDP connection cannot be closed cleanly.
                    pass
            # Closing the local CDP connection does not guarantee that the
            # Browserbase session is released; explicitly release it every time.
            await self._release_remote_session(session_id)
            try:
                await manager.stop()
            except Exception:
                pass
