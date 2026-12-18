import pytest

from app.agents.browser_automation import (
    BrowserAction,
    BrowserActionKind,
    BrowserPolicyError,
    BrowserRunBudget,
    action_requires_approval,
    validate_action,
    validate_target_url,
)


ALLOWED = {"example.com", "accounts.example.com"}


@pytest.mark.parametrize("url", [
    "http://example.com",
    "https://evil.example",
    "https://user:secret@example.com",
    "https://127.0.0.1",
    "https://example.com:8443",
    "file:///etc/passwd",
])
def test_target_url_rejects_unsafe_or_unapproved_destinations(url):
    with pytest.raises(BrowserPolicyError):
        validate_target_url(url, ALLOWED)


def test_target_url_accepts_exact_allowlisted_https_host():
    assert validate_target_url("https://example.com/path?q=1", ALLOWED) == "https://example.com/path?q=1"


def test_target_url_does_not_allow_implicit_subdomains():
    with pytest.raises(BrowserPolicyError, match="allowlist"):
        validate_target_url("https://shop.example.com", {"example.com"})


@pytest.mark.parametrize("kind", [
    BrowserActionKind.CLICK,
    BrowserActionKind.FILL,
    BrowserActionKind.SELECT_OPTION,
    BrowserActionKind.PRESS,
])
def test_state_changing_actions_require_explicit_approval(kind):
    assert action_requires_approval(kind) is True
    action = BrowserAction(kind=kind, selector="button#continue", value="x" if kind is not BrowserActionKind.CLICK else None)
    with pytest.raises(PermissionError, match="approval"):
        validate_action(action, ALLOWED)


@pytest.mark.parametrize("kind", [
    BrowserActionKind.NAVIGATE,
    BrowserActionKind.SNAPSHOT,
    BrowserActionKind.SCROLL,
])
def test_read_only_actions_do_not_require_approval(kind):
    action = BrowserAction(
        kind=kind,
        url="https://example.com" if kind is BrowserActionKind.NAVIGATE else None,
    )
    assert validate_action(action, ALLOWED) == action


def test_approved_fill_action_is_validated():
    action = BrowserAction(kind=BrowserActionKind.FILL, selector="input[name='q']", value="weather")
    assert validate_action(action, ALLOWED, approved=True) == action


def test_navigation_rejects_selector_and_value():
    action = BrowserAction(kind=BrowserActionKind.NAVIGATE, url="https://example.com", selector="body")
    with pytest.raises(BrowserPolicyError, match="cannot include"):
        validate_action(action, ALLOWED)


def test_selector_and_input_values_are_bounded():
    with pytest.raises(BrowserPolicyError, match="selector"):
        validate_action(
            BrowserAction(kind=BrowserActionKind.CLICK, selector="x" * 501),
            ALLOWED,
            approved=True,
        )
    with pytest.raises(BrowserPolicyError, match="input value"):
        validate_action(
            BrowserAction(kind=BrowserActionKind.FILL, selector="#search", value="x" * 4001),
            ALLOWED,
            approved=True,
        )


def test_unknown_action_is_rejected():
    with pytest.raises(BrowserPolicyError, match="not supported"):
        action_requires_approval("execute_javascript")


def test_browser_run_budget_is_bounded():
    budget = BrowserRunBudget()
    budget.validate_count(20)
    with pytest.raises(BrowserPolicyError, match="action budget"):
        budget.validate_count(21)

