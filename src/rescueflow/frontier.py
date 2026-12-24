"""Multi-budget sensitivity analysis, coverage proxy, and frontier monotonicity validation."""
from __future__ import annotations

import pandas as pd
from .decisions import make_recommendations
from .report import impact_summary


def evaluate_budget_frontier(catalog: pd.DataFrame, forecast: pd.DataFrame,
                              budgets: list[float] | None = None,
                              safety_days: float = 1.5) -> pd.DataFrame:
    """Evaluate replenishment performance across a range of budget constraints.

    Provides an empirical estimate of lead-time demand coverage proxy and shortage risks.
    """
    if budgets is None:
        budgets = [100.0, 300.0, 600.0, 1000.0, 1500.0, 2200.0, 3000.0, 4000.0]

    results = []
    for b in budgets:
        decisions = make_recommendations(catalog, forecast, budget=b, safety_days=safety_days)
        summary = impact_summary(decisions, b)

        total_lead_demand = decisions["lead_days"].mul(decisions["daily_prediction"]).sum()
        total_stock_and_order = decisions["on_hand"].sum() + decisions["order_units"].sum()
        if total_lead_demand > 0:
            coverage_proxy = float(min(100.0, (total_stock_and_order / total_lead_demand) * 100.0))
        else:
            coverage_proxy = 100.0

        high_shortage_count = int((decisions["shortage_risk_units"] > 0).sum())

        results.append({
            "budget": float(b),
            "order_spend": float(summary["order_spend"]),
            "order_units": int(summary["order_units"]),
            "donation_kg": float(summary["donation_kg"]),
            "shortage_skus": high_shortage_count,
            "coverage_proxy_pct": coverage_proxy
        })

    return pd.DataFrame(results)


def verify_monotonic_frontier(frontier_df: pd.DataFrame) -> bool:
    """Verify that increasing budget is non-decreasing in order spend and order units.

    Returns True if monotonic behavior holds within tolerance for discrete pack constraints.
    """
    if frontier_df.empty or len(frontier_df) < 2:
        return True

    sorted_df = frontier_df.sort_values("budget").reset_index(drop=True)
    spends = sorted_df["order_spend"].tolist()
    units = sorted_df["order_units"].tolist()

    for i in range(len(spends) - 1):
        if spends[i + 1] < spends[i] - 1e-5:
            return False
        if units[i + 1] < units[i]:
            return False

    return True
