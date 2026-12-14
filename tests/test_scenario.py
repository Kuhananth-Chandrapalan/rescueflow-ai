import pandas as pd
import pytest
from rescueflow.demo import inventory_catalog
from rescueflow.scenario import compare_scenarios


def sample_forecast() -> pd.DataFrame:
    catalog = inventory_catalog()
    return pd.DataFrame([{
        'sku': sku,
        'date': pd.Timestamp('2026-11-06') + pd.Timedelta(days=d),
        'predicted_units': 5.0
    } for sku in catalog.sku for d in range(7)])


def test_compare_scenarios_normal():
    cat = inventory_catalog()
    fc = sample_forecast()
    params_a = {"budget": 1000.0, "safety_days": 1.0}
    params_b = {"budget": 2000.0, "safety_days": 2.0}

    res = compare_scenarios(cat, fc, params_a, params_b)
    assert "summary_a" in res
    assert "summary_b" in res
    assert "diff_spend" in res
    assert res["summary_b"]["order_spend"] >= res["summary_a"]["order_spend"]


def test_compare_scenarios_edge_case_zero_budget():
    cat = inventory_catalog()
    fc = sample_forecast()
    params_a = {"budget": 0.0, "safety_days": 0.0}
    params_b = {"budget": 1500.0, "safety_days": 1.5}

    res = compare_scenarios(cat, fc, params_a, params_b)
    assert res["summary_a"]["order_spend"] == 0.0
    assert res["summary_b"]["order_spend"] > 0.0
    assert res["diff_spend"] > 0.0
