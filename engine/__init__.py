"""Pure-Python rules engine for UnRegret.

This package MUST remain free of Django imports so all worthiness,
allocation, regret-window, and recommendation math stays fast, portable,
and deterministically testable in isolation.
"""

from engine.rules import (
    EngineThresholds,
    OptimismResult,
    RegretWindowAlert,
    RoleConfig,
    compute_cost_per_use,
    compute_optimism_multiplier,
    compute_utilization,
    evaluate_regret_window,
    get_role_config,
    has_sufficient_pattern_data,
    normalize_monthly_cost,
)
from engine.worth import (
    AllocationInput,
    AllocationResult,
    AllocationShare,
    BuddyNote,
    CostScoreResult,
    RenewalRecommendation,
    WorthResult,
    answer_template_question,
    build_template_buddy_note,
    compute_budget_allocation,
    compute_cost_per_use_score,
    compute_worth_score,
    recommend_renewal_action,
)

__all__ = [
    "AllocationInput",
    "AllocationResult",
    "AllocationShare",
    "BuddyNote",
    "CostScoreResult",
    "EngineThresholds",
    "OptimismResult",
    "RegretWindowAlert",
    "RenewalRecommendation",
    "RoleConfig",
    "WorthResult",
    "answer_template_question",
    "build_template_buddy_note",
    "compute_budget_allocation",
    "compute_cost_per_use",
    "compute_cost_per_use_score",
    "compute_optimism_multiplier",
    "compute_utilization",
    "compute_worth_score",
    "evaluate_regret_window",
    "get_role_config",
    "has_sufficient_pattern_data",
    "normalize_monthly_cost",
    "recommend_renewal_action",
]
