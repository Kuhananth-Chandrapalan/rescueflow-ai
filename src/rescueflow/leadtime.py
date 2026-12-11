from __future__ import annotations

import math
import pandas as pd
from .decisions import make_recommendations


def evaluate_lead_time_scenarios(
    catalog: pd.DataFrame,
    forecast: pd.DataFrame,
    budget: float = 1200.0,
    safety_days: float = 1.5,
    scenarios: list[str] | None = None,
) -> pd.DataFrame:
    """Model bounded lead-time variation scenarios and compare recommended order sizes.

    Scenarios:
      - "Optimistic": Lead time reduced by 1 day (min 0)
      - "Expected": Baseline catalog lead time
      - "Pessimistic": Lead time increased by 2 days
      - "Severe Delay": Lead time increased by 4 days
    """
    if scenarios is None:
        scenarios = ["Optimistic", "Expected", "Pessimistic", "Severe Delay"]

    adjustment_map = {
        "Optimistic": -1,
        "Expected": 0,
        "Pessimistic": 2,
        "Severe Delay": 4,
    }

    results = []
    for scenario in scenarios:
        shift = adjustment_map.get(scenario, 0)
        mod_catalog = catalog.copy()
        mod_catalog["lead_days"] = (mod_catalog["lead_days"] + shift).clip(lower=0)

        decisions = make_recommendations(mod_catalog, forecast, budget=budget, safety_days=safety_days)
        for _, row in decisions.iterrows():
            results.append({
                "scenario": scenario,
                "sku": row["sku"],
                "product": row["product"],
                "category": row["category"],
                "lead_days": int(row["lead_days"]),
                "order_units": int(row["order_units"]),
                "order_cost": float(row["order_cost"]),
                "shortage_risk_units": float(row["shortage_risk_units"]),
                "donation_units": int(row["donation_units"]),
            })

    return pd.DataFrame(results)
