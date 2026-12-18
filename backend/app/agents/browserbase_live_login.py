"""Narrow Browserbase API adapter for user-controlled Context sign-in sessions."""
from __future__ import annotations

from urllib.parse import urlsplit

import httpx

from app.agents.browserbase_provider import BROWSERBASE_API_URL, BrowserProviderError


class BrowserbaseLiveLoginProvider:
    """Create, expose, and release short-lived manual sign-in sessions only."""

    def __init__(self, api_key: str, project_id: str, *, http_client_factory=httpx.AsyncClient):
        if not api_key or not project_id:
            raise ValueError("Browserbase API key and project ID are required.")
        self.api_key = api_key
        self.project_id = project_id
        self.api_url = BROWSERBASE_API_URL.rstrip("/")
        self.http_client_factory = http_client_factory

    def _headers(self):
        return {
            "X-BB-API-Key": self.api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    async def create_manual_login_session(self, context_id: str, hostname: str) -> str:
        if not context_id or not hostname:
            raise ValueError("A Context ID and approved hostname are required.")
        payload = {
            "projectId": self.project_id,
            "timeout": 300,
            "browserSettings": {
                "allowedDomains": [hostname],
                "recordSession": False,
                "logSession": False,
                "context": {"id": context_id, "persist": True},
            },
        }
        async with self.http_client_factory(timeout=20.0) as client:
            response = await client.post(
                f"{self.api_url}/sessions",
                headers=self._headers(),
                json=payload,
            )
            response.raise_for_status()
            session = response.json()
        session_id = session.get("id") if isinstance(session, dict) else None
        if (
            not isinstance(session_id, str)
            or not session_id
            or len(session_id) > 200
            or any(char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for char in session_id)
        ):
            raise BrowserProviderError("Browserbase returned an invalid login session ID.")
        return session_id

    async def get_live_view_url(self, session_id: str) -> str:
        if not isinstance(session_id, str) or not session_id or len(session_id) > 200:
            raise ValueError("A valid Browserbase session ID is required.")
        if any(char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for char in session_id):
            raise ValueError("Invalid Browserbase session ID.")
        async with self.http_client_factory(timeout=15.0) as client:
            response = await client.get(
                f"{self.api_url}/sessions/{session_id}/debug",
                headers=self._headers(),
                params={"expiresIn": 240},
            )
            response.raise_for_status()
            debug = response.json()
        live_url = debug.get("debuggerFullscreenUrl") if isinstance(debug, dict) else None
        parsed = urlsplit(live_url or "")
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or not (parsed.hostname == "browserbase.com" or parsed.hostname.endswith(".browserbase.com"))
            or parsed.username
            or parsed.password
        ):
            raise BrowserProviderError("Browserbase returned an unsafe Live View URL.")
        return live_url

    async def release_session(self, session_id: str) -> None:
        if not isinstance(session_id, str) or not session_id or len(session_id) > 200:
            raise ValueError("A valid Browserbase session ID is required.")
        if any(char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for char in session_id):
            raise ValueError("Invalid Browserbase session ID.")
        async with self.http_client_factory(timeout=15.0) as client:
            response = await client.post(
                f"{self.api_url}/sessions/{session_id}",
                headers=self._headers(),
                json={"status": "REQUEST_RELEASE"},
            )
            if response.status_code not in (200, 202, 204, 404, 409):
                response.raise_for_status()

