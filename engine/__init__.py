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

__all__ = [
    "EngineThresholds",
    "OptimismResult",
    "RegretWindowAlert",
    "RoleConfig",
    "compute_cost_per_use",
    "compute_optimism_multiplier",
    "compute_utilization",
    "evaluate_regret_window",
    "get_role_config",
    "has_sufficient_pattern_data",
    "normalize_monthly_cost",
]
