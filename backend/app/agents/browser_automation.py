"""Safety contract for interactive browser automation.

The current Browser agent remains read-only until a separately isolated remote
browser provider is configured. This module validates the narrow action contract
that such a provider must enforce; it does not launch a browser in the API process.
"""
from dataclasses import dataclass
from enum import Enum
from ipaddress import ip_address
from urllib.parse import urlsplit


MAX_ACTIONS_PER_RUN = 20
MAX_URL_LENGTH = 2048
MAX_SELECTOR_LENGTH = 500
MAX_INPUT_LENGTH = 4000
ALLOWED_ACTIONS = frozenset({
    "navigate",
    "snapshot",
    "click",
    "fill",
    "select_option",
    "press",
    "scroll",
})


class BrowserPolicyError(ValueError):
    """Raised when a browser action violates Astra's safety policy."""


class BrowserActionKind(str, Enum):
    NAVIGATE = "navigate"
    SNAPSHOT = "snapshot"
    CLICK = "click"
    FILL = "fill"
    SELECT_OPTION = "select_option"
    PRESS = "press"
    SCROLL = "scroll"


@dataclass(frozen=True)
class BrowserAction:
    kind: BrowserActionKind
    url: str | None = None
    selector: str | None = None
    value: str | None = None


def _normalize_domain(domain: str) -> str:
    value = (domain or "").strip().rstrip(".").lower()
    if not value or "/" in value or ":" in value or "@" in value:
        raise BrowserPolicyError("The browser domain allowlist contains an invalid entry.")
    try:
        return value.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise BrowserPolicyError("The browser domain allowlist contains an invalid entry.") from exc


def validate_target_url(url: str, allowed_domains: set[str] | frozenset[str]) -> str:
    """Require HTTPS and an exact hostname allowlist match; never accept IP literals."""
    if not isinstance(url, str) or not url or len(url) > MAX_URL_LENGTH:
        raise BrowserPolicyError("Provide a valid HTTPS website URL.")
    if any(ord(char) < 32 for char in url):
        raise BrowserPolicyError("The website URL contains invalid characters.")
    try:
        parsed = urlsplit(url.strip())
        host = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise BrowserPolicyError("Provide a valid HTTPS website URL.") from exc
    if parsed.scheme.lower() != "https" or not host:
        raise BrowserPolicyError("Interactive browsing supports HTTPS URLs only.")
    if parsed.username is not None or parsed.password is not None:
        raise BrowserPolicyError("URLs containing embedded credentials are blocked.")
    if port not in (None, 443):
        raise BrowserPolicyError("Only the standard HTTPS port is allowed.")
    try:
        ip_address(host)
    except ValueError:
        pass
    else:
        raise BrowserPolicyError("Direct IP-address browsing is blocked.")
    try:
        normalized_host = host.rstrip(".").encode("idna").decode("ascii").lower()
        normalized_allowlist = {_normalize_domain(item) for item in allowed_domains}
    except UnicodeError as exc:
        raise BrowserPolicyError("The website hostname is invalid.") from exc
    if normalized_host not in normalized_allowlist:
        raise BrowserPolicyError("This website is not on the user's approved domain allowlist.")
    return url.strip()


def action_requires_approval(kind: BrowserActionKind | str) -> bool:
    """All state-changing interactions require a separate user approval."""
    try:
        action = BrowserActionKind(kind)
    except ValueError as exc:
        raise BrowserPolicyError("This browser action is not supported.") from exc
    return action not in {
        BrowserActionKind.NAVIGATE,
        BrowserActionKind.SNAPSHOT,
        BrowserActionKind.SCROLL,
    }


def validate_action(
    action: BrowserAction,
    allowed_domains: set[str] | frozenset[str],
    *,
    approved: bool = False,
) -> BrowserAction:
    """Validate an action before dispatching it to an isolated browser provider."""
    if not isinstance(action, BrowserAction):
        raise BrowserPolicyError("A structured browser action is required.")
    if action.kind not in BrowserActionKind:
        raise BrowserPolicyError("This browser action is not supported.")
    if action.kind is BrowserActionKind.NAVIGATE:
        if not action.url:
            raise BrowserPolicyError("A URL is required for browser navigation.")
        validate_target_url(action.url, allowed_domains)
        if action.selector is not None or action.value is not None:
            raise BrowserPolicyError("Navigation cannot include a selector or input value.")
    else:
        if action.url is not None:
            raise BrowserPolicyError("Only navigation actions may specify a URL.")
        if action.kind in {
            BrowserActionKind.CLICK,
            BrowserActionKind.FILL,
            BrowserActionKind.SELECT_OPTION,
            BrowserActionKind.PRESS,
        }:
            if not action.selector or len(action.selector) > MAX_SELECTOR_LENGTH:
                raise BrowserPolicyError("A bounded page selector is required.")
        if action.kind in {BrowserActionKind.FILL, BrowserActionKind.SELECT_OPTION, BrowserActionKind.PRESS}:
            if action.value is None or len(action.value) > MAX_INPUT_LENGTH:
                raise BrowserPolicyError("A bounded action value is required.")
        elif action.value is not None:
            raise BrowserPolicyError("This browser action does not accept an input value.")

    if action_requires_approval(action.kind) and not approved:
        raise PermissionError("This browser interaction requires explicit user approval.")
    return action


@dataclass(frozen=True)
class BrowserRunBudget:
    max_actions: int = MAX_ACTIONS_PER_RUN

    def validate_count(self, action_count: int) -> None:
        if self.max_actions < 1 or self.max_actions > MAX_ACTIONS_PER_RUN:
            raise BrowserPolicyError("The browser action budget is outside the permitted range.")
        if action_count < 0 or action_count > self.max_actions:
            raise BrowserPolicyError("The browser run exceeded its action budget.")
