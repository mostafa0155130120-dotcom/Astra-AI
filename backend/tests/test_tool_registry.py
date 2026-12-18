from app.agents.tool_registry import (
    ToolRisk,
    can_execute_automatically,
    can_execute_with_explicit_intent,
    get_tool_policy,
    requires_explicit_approval,
)


def test_gmail_send_is_high_risk_and_requires_explicit_approval():
    policy = get_tool_policy("gmail.send")
    assert policy is not None
    assert policy.risk is ToolRisk.HIGH
    assert policy.external_side_effect is True
    assert policy.verify_result is True
    assert policy.requires_approval is True
    assert can_execute_automatically("gmail.send") is False


def test_native_non_destructive_actions_are_registered_for_automatic_execution():
    for name in ("task.list", "task.create", "task.update", "memory.read", "memory.create"):
        assert get_tool_policy(name) is not None
        assert can_execute_automatically(name) is True


def test_destructive_native_actions_require_direct_user_intent():
    for name in ("task.delete", "memory.delete"):
        policy = get_tool_policy(name)
        assert policy is not None
        assert policy.risk is ToolRisk.MEDIUM
        assert policy.requires_explicit_intent is True
        assert can_execute_automatically(name) is False
        assert can_execute_with_explicit_intent(name) is False
        assert can_execute_with_explicit_intent(name, explicit_intent=True) is True


def test_explicit_intent_does_not_bypass_high_risk_approval():
    assert can_execute_with_explicit_intent("gmail.send", explicit_intent=True) is False


def test_unknown_tools_fail_closed_and_require_approval():
    assert get_tool_policy("shell.execute") is None
    assert can_execute_automatically("shell.execute") is False
    assert requires_explicit_approval("shell.execute") is True


def test_tool_lookup_is_case_and_whitespace_normalized():
    assert get_tool_policy(" Gmail.Send ") == get_tool_policy("gmail.send")


def test_browser_read_only_actions_are_registered_for_automatic_execution():
    for name in ("browser.navigate", "browser.snapshot", "browser.scroll"):
        policy = get_tool_policy(name)
        assert policy is not None
        assert policy.risk is ToolRisk.LOW
        assert can_execute_automatically(name) is True


def test_browser_interactions_require_explicit_approval():
    for name in ("browser.click", "browser.fill", "browser.select_option", "browser.press"):
        policy = get_tool_policy(name)
        assert policy is not None
        assert policy.risk is ToolRisk.MEDIUM
        assert policy.external_side_effect is True
        assert policy.requires_approval is True
        assert can_execute_automatically(name) is False
        assert can_execute_with_explicit_intent(name, explicit_intent=True) is False
        assert requires_explicit_approval(name) is True

