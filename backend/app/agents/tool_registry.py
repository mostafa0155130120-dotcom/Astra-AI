"""Central policy registry for Astra tool execution.

Unknown tools fail closed. External side effects must opt into an explicit
approval policy before an executor can run them.
"""
from dataclasses import dataclass
from enum import Enum


class ToolRisk(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass(frozen=True)
class ToolPolicy:
    name: str
    risk: ToolRisk
    enabled: bool = True
    requires_approval: bool = False
    external_side_effect: bool = False
    verify_result: bool = True
    requires_explicit_intent: bool = False


_TOOL_POLICIES: dict[str, ToolPolicy] = {
    "task.list": ToolPolicy("task.list", ToolRisk.LOW),
    "task.create": ToolPolicy("task.create", ToolRisk.LOW),
    "task.update": ToolPolicy("task.update", ToolRisk.LOW),
    "task.delete": ToolPolicy("task.delete", ToolRisk.MEDIUM, requires_explicit_intent=True),
    "memory.read": ToolPolicy("memory.read", ToolRisk.LOW),
    "memory.create": ToolPolicy("memory.create", ToolRisk.LOW),
    "memory.delete": ToolPolicy("memory.delete", ToolRisk.MEDIUM, requires_explicit_intent=True),
    "gmail.send": ToolPolicy(
        "gmail.send",
        ToolRisk.HIGH,
        requires_approval=True,
        external_side_effect=True,
        verify_result=True,
    ),
    "browser.navigate": ToolPolicy("browser.navigate", ToolRisk.LOW),
    "browser.snapshot": ToolPolicy("browser.snapshot", ToolRisk.LOW),
    "browser.scroll": ToolPolicy("browser.scroll", ToolRisk.LOW),
    "browser.click": ToolPolicy(
        "browser.click", ToolRisk.MEDIUM, requires_approval=True, external_side_effect=True
    ),
    "browser.fill": ToolPolicy(
        "browser.fill", ToolRisk.MEDIUM, requires_approval=True, external_side_effect=True
    ),
    "browser.select_option": ToolPolicy(
        "browser.select_option", ToolRisk.MEDIUM, requires_approval=True, external_side_effect=True
    ),
    "browser.press": ToolPolicy(
        "browser.press", ToolRisk.MEDIUM, requires_approval=True, external_side_effect=True
    ),
}


def get_tool_policy(name: str) -> ToolPolicy | None:
    """Return a registered policy; unknown tools are denied by callers."""
    return _TOOL_POLICIES.get((name or "").strip().lower())


def can_execute_automatically(name: str) -> bool:
    """Only enabled, registered, non-approval actions may run automatically."""
    policy = get_tool_policy(name)
    return bool(policy and policy.enabled and not policy.requires_approval and not policy.requires_explicit_intent)


def requires_explicit_approval(name: str) -> bool:
    """Unknown tools are not considered safe and therefore cannot auto-execute."""
    policy = get_tool_policy(name)
    return policy is None or not policy.enabled or policy.requires_approval


def can_execute_with_explicit_intent(name: str, explicit_intent: bool = False) -> bool:
    """Allow guarded actions only when the current user message directly requests them."""
    policy = get_tool_policy(name)
    if policy is None or not policy.enabled or policy.requires_approval:
        return False
    return not policy.requires_explicit_intent or explicit_intent

