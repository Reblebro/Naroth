"""Level definitions and real budgets for the Naroth coding CLI.

The five level names are a fixed public contract: Simple, Smart, Super, Ultra,
MAX. MAX always uses all capitals. Budgets are real inputs to the CLI and are
reported in every report. A budget applies only to the code path it can change;
the honest scope note below is included in reports and docs.
"""
from __future__ import annotations

from dataclasses import dataclass

from .config import MAX_EDITS, CliError

LEVEL_NAMES = ("Simple", "Smart", "Super", "Ultra", "MAX")
DEFAULT_LEVEL = "Smart"
MAX_TIMEOUT = 900


@dataclass(frozen=True)
class LevelSpec:
    name: str
    edit_budget: int
    round_budget: int
    retry_budget: int
    default_timeout: int
    timeout_cap: int
    effects: str
    animation: bool
    attempt_budget: int = 40
    plan_deadline: int = 45


LEVEL_SPECS = {
    "Simple": LevelSpec("Simple", 4, 4, 0, 30, 60, "quiet", False, 20, 30),
    "Smart": LevelSpec("Smart", 8, 8, 1, 120, 180, "quiet", False, 40, 45),
    "Super": LevelSpec("Super", 16, 20, 2, 180, 300, "accent", False, 60, 60),
    "Ultra": LevelSpec("Ultra", 24, 40, 3, 300, 600, "strong", False, 80, 75),
    "MAX": LevelSpec("MAX", MAX_EDITS, 80, 5, 480, MAX_TIMEOUT, "full", True, 120, 600),
}

_SCOPE_NOTE = (
    "Edit budget, test timeout, and effects apply to every run. The planner step "
    "budget applies only to free-text --task mode, which uses Naroth's deterministic "
    "native planner. The planner retry budget unlocks up to five deterministic fallback "
    "passes: direct operator, absolute difference, average, double/twice, and "
    "negated-operator wording. Values above 1 add more passes up to that limit, and "
    "every pass must match all gathered examples. The project test command is never "
    "retried automatically. Effects change presentation only."
)


def get_level(name: str) -> LevelSpec:
    """Return the exact level spec. Unknown names, including wrong capitalization, fail."""
    if name not in LEVEL_SPECS:
        raise ValueError("level must be one of: " + ", ".join(LEVEL_NAMES))
    return LEVEL_SPECS[name]


def resolve_budgets(name: str, *, test_timeout=None, rounds=None) -> dict:
    """Resolve effective budgets for one run and reject values above the cap."""
    spec = get_level(name)
    if test_timeout is None:
        timeout = spec.default_timeout
    else:
        if type(test_timeout) is not int or not 1 <= test_timeout <= spec.timeout_cap:
            raise CliError(
                f"test timeout must be an integer from 1 to {spec.timeout_cap} seconds for level {spec.name}"
            )
        timeout = test_timeout
    if rounds is None:
        round_count = spec.round_budget
    else:
        if type(rounds) is not int or not 1 <= rounds <= spec.round_budget:
            raise CliError(
                f"rounds (native planner steps) must be an integer from 1 to {spec.round_budget} for level {spec.name}"
            )
        round_count = rounds
    return {
        "level": spec.name,
        "edit_budget": spec.edit_budget,
        "attempt_budget": spec.attempt_budget,
        "plan_deadline": spec.plan_deadline,
        "step_budget": round_count,
        "step_cap": spec.round_budget,
        "round_budget": round_count,
        "round_cap": spec.round_budget,
        "retry_budget": spec.retry_budget,
        "test_timeout": timeout,
        "default_test_timeout": spec.default_timeout,
        "timeout_cap": spec.timeout_cap,
        "effects": spec.effects,
        "animation": spec.animation,
        "applies": {
            "every_run": ["edit_budget", "test_timeout", "effects"],
            "free_text_native_planner": ["step_budget", "retry_budget"],
            "not_retried": ["project test command"],
        },
        "note": _SCOPE_NOTE,
    }
