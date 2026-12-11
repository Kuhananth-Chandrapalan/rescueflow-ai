import pandas as pd
import pytest
from rescueflow.demo import inventory_catalog
from rescueflow.leadtime import evaluate_lead_time_scenarios


def sample_forecast(amount: float = 5.0) -> pd.DataFrame:
    catalog = inventory_catalog()
    return pd.DataFrame([{
        'sku': sku,
        'date': pd.Timestamp('2026-11-06') + pd.Timedelta(days=d),
        'predicted_units': amount
    } for sku in catalog.sku for d in range(7)])


def test_lead_time_scenarios_normal():
    catalog = inventory_catalog()
    forecast = sample_forecast(8.0)
    res = evaluate_lead_time_scenarios(catalog, forecast, budget=1500.0)
    assert 'scenario' in res.columns
    assert 'order_units' in res.columns
    assert set(res.scenario.unique()) == {'Optimistic', 'Expected', 'Pessimistic', 'Severe Delay'}
    assert len(res) == len(catalog) * 4


def test_lead_time_scenarios_pessimistic_increases_orders():
    catalog = inventory_catalog().copy()
    # Set stock such that lead time changes impact order urgency
    catalog['stock_units'] = 30.0
    forecast = sample_forecast(10.0)
    res = evaluate_lead_time_scenarios(catalog, forecast, budget=3000.0, safety_days=1.0)

    opt = res[res.scenario == 'Optimistic'].order_units.sum()
    sev = res[res.scenario == 'Severe Delay'].order_units.sum()
    # Longer lead times require higher order units or at least equal under constraints
    assert sev >= opt


def test_lead_time_scenarios_empty_raises():
    catalog = inventory_catalog()
    empty_forecast = pd.DataFrame(columns=['sku', 'date', 'predicted_units'])
    with pytest.raises(ValueError):
        evaluate_lead_time_scenarios(catalog, empty_forecast)
