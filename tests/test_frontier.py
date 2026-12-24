import pandas as pd
import pytest
from rescueflow.demo import inventory_catalog
from rescueflow.frontier import evaluate_budget_frontier, verify_monotonic_frontier


def sample_forecast() -> pd.DataFrame:
    catalog = inventory_catalog()
    return pd.DataFrame([{
        'sku': sku,
        'date': pd.Timestamp('2026-11-06') + pd.Timedelta(days=d),
        'predicted_units': 6.0
    } for sku in catalog.sku for d in range(7)])


def test_budget_frontier_normal():
    cat = inventory_catalog()
    fc = sample_forecast()
    budgets = [200.0, 800.0, 2000.0, 3500.0]
    res = evaluate_budget_frontier(cat, fc, budgets=budgets)
    assert 'budget' in res.columns
    assert 'order_spend' in res.columns
    assert 'coverage_proxy_pct' in res.columns
    assert len(res) == len(budgets)
    assert verify_monotonic_frontier(res) is True


def test_budget_frontier_edge_case_zero_budget():
    cat = inventory_catalog()
    fc = sample_forecast()
    budgets = [0.0, 500.0, 2000.0]
    res = evaluate_budget_frontier(cat, fc, budgets=budgets)
    assert res.iloc[0].order_spend == 0.0
    assert res.iloc[0].order_units == 0
    assert verify_monotonic_frontier(res) is True


def test_monotonic_frontier_validation():
    valid_df = pd.DataFrame([{"budget": 100, "order_spend": 90, "order_units": 45},
                             {"budget": 200, "order_spend": 180, "order_units": 90}])
    assert verify_monotonic_frontier(valid_df) is True

    invalid_df = pd.DataFrame([{"budget": 100, "order_spend": 150, "order_units": 60},
                             {"budget": 200, "order_spend": 100, "order_units": 40}])
    assert verify_monotonic_frontier(invalid_df) is False
