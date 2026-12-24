"""RescueFlow AI — transparent, model-assisted food inventory decisions.

Run with `streamlit run app.py`. All built-in sales data are synthetic.
"""
from __future__ import annotations

import sys
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from rescueflow.demo import demo_history, inventory_catalog
from rescueflow.decisions import make_recommendations
from rescueflow.forecast import train_and_forecast
from rescueflow.report import impact_summary
from rescueflow.validation import validate_pair
from rescueflow.weather import get_weather
from rescueflow.stockout import calculate_stockout_risk
from rescueflow.holiday import apply_holiday_and_promotion_scenario, DEFAULT_REGIONAL_HOLIDAYS
from rescueflow.warehouse import add_warehouse_stock, filter_warehouse_catalog
from rescueflow.anomaly import detect_demand_anomalies
from rescueflow.leadtime import evaluate_lead_time_scenarios
from rescueflow.scenario import compare_scenarios
from rescueflow.frontier import evaluate_budget_frontier, verify_monotonic_frontier

st.set_page_config(page_title="RescueFlow AI | Decision Intelligence", page_icon="🌱",
                   layout="wide", initial_sidebar_state="expanded")

st.markdown("""<style>
.block-container {padding-top: 1.7rem; max-width: 1440px;}
[data-testid="stMetric"] {background:linear-gradient(145deg,#15253b,#102033);
 border:1px solid #263d4a;border-radius:14px;padding:16px 20px;}
[data-testid="stMetricLabel"] {color:#99b5bb;}
h1,h2,h3 {letter-spacing:-.03em;}
.hero {padding:26px 30px;border-radius:20px;border:1px solid #294452;
 background:radial-gradient(ellipse at 90% 10%,#1a604e 0%,transparent 35%),
 linear-gradient(120deg,#13293a,#102032); margin-bottom:22px;}
.kicker {color:#77e8b8;font-size:.77rem;letter-spacing:.2em;font-weight:800;}
.hero h1 {margin:6px 0 8px;font-size:2.25rem;}
.hero p {color:#b0c8cb;max-width:800px;font-size:1.05rem;}
.note {border-left:3px solid #70cbb2;padding:12px 18px;
 background:#142537;border-radius:0 10px 10px 0;color:#b8cecf;}
</style>""", unsafe_allow_html=True)

@st.cache_data(show_spinner=False)
def get_demo(as_of: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    cat = inventory_catalog()
    cat_multi = add_warehouse_stock(cat)
    return demo_history(as_of=as_of), cat_multi

@st.cache_data(show_spinner="Training demand model and backtesting...")
def compute_predictions(history: pd.DataFrame, horizon: int, shift: float,
                        weather: pd.DataFrame | None):
    return train_and_forecast(history, horizon=horizon, temperature_shift=shift, weather=weather)


today = datetime.now(ZoneInfo("Asia/Colombo")).date().isoformat()

st.sidebar.markdown("## 🌱 RescueFlow AI")
st.sidebar.caption("FOOD SYSTEM DECISION INTELLIGENCE")
st.sidebar.markdown("---")
st.sidebar.subheader("Warehouse & Site Selection")
warehouse_options = ["All Warehouses", "Central Warehouse", "North Hub", "South Hub"]
selected_warehouse = st.sidebar.selectbox("Select warehouse / fulfillment node", warehouse_options, index=0)

st.sidebar.markdown("---")
st.sidebar.subheader("Scenario controls")
forecast_days = st.sidebar.slider("Planning horizon (days)", 7, 14, 14)
budget = st.sidebar.slider("Replenishment budget ($)", 100, 3500, 1200, step=50)
safety_days = st.sidebar.slider("Safety stock (days)", 0.0, 5.0, 1.5, step=0.5)
temp_shift = st.sidebar.slider("Temperature scenario (°C)", -3.0, 5.0, 0.0, step=0.5)

st.sidebar.markdown("---")
st.sidebar.subheader("Regional Holiday & Promotion Scenarios")
apply_holidays = st.sidebar.checkbox("Simulate regional holidays", value=False,
                                    help="Applies standard regional festival demand multipliers.")
holiday_multiplier = st.sidebar.slider("Holiday demand surge multiplier", 1.0, 2.0, 1.35, step=0.05)

st.sidebar.markdown("---")
st.sidebar.subheader("Input data")
mode = st.sidebar.radio("Data source", ["Synthetic demonstration", "Upload business CSVs"], index=0)

if mode == "Synthetic demonstration":
    history, catalog_full = get_demo(today)
    catalog = filter_warehouse_catalog(catalog_full, selected_warehouse)
    st.sidebar.success("Reproducible demo dataset")
else:
    history_file = st.sidebar.file_uploader("Demand history (CSV)", type="csv")
    stock_file = st.sidebar.file_uploader("Inventory catalog (CSV)", type="csv")
    if history_file is None or stock_file is None:
        st.info("Upload both the demand history and the inventory catalog, matching the sample schema in Data & Methodology.")
        st.stop()
    try:
        history, catalog_full = pd.read_csv(history_file), pd.read_csv(stock_file)
        catalog = filter_warehouse_catalog(catalog_full, selected_warehouse)
    except Exception as exc:
        st.error(f"Unable to read CSV files: {exc}")
        st.stop()

if apply_holidays:
    history = apply_holiday_and_promotion_scenario(history, holiday_dates=DEFAULT_REGIONAL_HOLIDAYS, demand_multiplier=holiday_multiplier)

try:
    history, catalog = validate_pair(history, catalog)
except (ValueError, TypeError) as exc:
    st.error(f"Data validation failed: {exc}")
    st.stop()

st.sidebar.markdown("---")
use_weather = st.sidebar.checkbox("Use live Open-Meteo weather forecast", value=False,
                                   help="Non-commercial free API; no key needed. Demo remains illustrative.")
weather = None
if use_weather:
    if st.sidebar.button("Fetch weather for Colombo"):
        try:
            weather = get_weather(days=forecast_days)
            st.session_state["weather"] = weather
            st.sidebar.success("Weather forecast loaded")
        except Exception as exc:
            st.sidebar.warning(
                f"Weather unavailable; using last observed weather. Details: {exc}"
            )
    weather = st.session_state.get("weather")
    if weather is not None and not weather.empty:
        st.sidebar.caption("Source: Open-Meteo, CC BY 4.0. Weather dates may not match a fixed synthetic demonstration period.")

with st.container():
    st.markdown(f"""<div class="hero">
      <div class="kicker">SUPPLY CHAIN / PREDICTIVE INTELLIGENCE</div>
      <h1>RescueFlow AI <span style="color:#77e8b8">/ Control Tower ({selected_warehouse})</span></h1>
      <p>Forecast product demand, prioritize restocking within a fixed budget under supplier pack sizing and minimum order constraints, and identify potential food rescue opportunities across warehouses.</p>
    </div>""", unsafe_allow_html=True)

try:
    forecasts = compute_predictions(history, forecast_days, temp_shift, weather)
    decisions = make_recommendations(catalog, forecasts.forecasts, budget, safety_days)
    summary = impact_summary(decisions, budget)
    stockout_risk_df = calculate_stockout_risk(catalog, forecasts.forecasts)
    anomaly_df = detect_demand_anomalies(history)
    lead_time_df = evaluate_lead_time_scenarios(catalog, forecasts.forecasts, budget, safety_days)
    frontier_df = evaluate_budget_frontier(catalog, forecasts.forecasts, safety_days=safety_days)
except Exception as exc:
    st.error(f"Forecast or decision engine failed: {exc}")
    st.stop()

if mode == "Synthetic demonstration":
    st.warning("**Demonstration data:** All demand, stock, costs and emissions factors are synthetic. Forecasts and operational recommendations must not be used as real business decisions without validation on real data.", icon="⚠️")

kpis = st.columns(5)
high_risk_count = int((stockout_risk_df.stockout_probability >= 0.75).sum())
for col, label, value, help_text in zip(kpis,
    ["7-day demand", "Suggested units to order", "Order budget", "Rescue opportunity", "Stockout-risk SKUs"],
    [f"{summary['total_forecast_units']:,} units", f"{summary['order_units']:,} units",
     f"${summary['order_spend']:,.0f} / ${budget:,.0f}", f"{summary['donation_kg']:.1f} kg",
     str(high_risk_count)],
    ["*Sum over next 7 days", "Heuristic recommendations with pack sizes", "Estimated cost, not a purchase order",
     "A conservative donation screening proxy", "SKUs with high stockout probability (>= 75%)"]):
    col.metric(label, value, help=help_text)

st.caption("Demand and purchase planning totals cover 7 days; the forecast chart spans the selected 7–14 days. Currency values are illustrative USD equivalents, not live market prices.")

t1, t2, t3, t4, t5, t6, t7, t8, t9, t10 = st.tabs(["📈 Demand Intelligence", "🧭 Replenishment", "⚖️ Scenario Compare", "⏱️ Lead Time Scenarios", "📊 Budget Frontier", "⚠️ Stockout Risk", "🥬 Food Rescue",
                                         "🔍 Demand Anomalies", "🧪 Model Quality", "📚 Data & Methodology"])

with t1:
    left, right = st.columns([1.85, 1])
    with left:
        st.subheader("Forecast trajectory")
        options = catalog.set_index(
            "sku"
        )["product"].to_dict()
        selected = st.selectbox(
            "Inspect SKU",
            list(options),
            format_func=lambda x: f"{options[x]}  ·  {x}",
        )
        past = history[history.sku == selected].sort_values("date").tail(45)
        future = forecasts.forecasts[forecasts.forecasts.sku == selected]
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=past.date, y=past.units_sold, name="Observed (synthetic)",
                                 line=dict(color="#76a7c9", width=2)))
        fig.add_trace(go.Scatter(x=future.date, y=future.upper_units,
                                 mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=future.date, y=future.lower_units,
                                 mode="lines", line=dict(width=0), fillcolor="rgba(120, 226, 178, 0.2)",
                                 fill="tonexty", name="Empirical band (80%)", hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=future.date, y=future.predicted_units,
                                 name="AI forecast", line=dict(color="#78e2b2", width=3)))
        fig.update_layout(height=405, template="plotly_dark", margin=dict(l=5, r=5, t=15, b=5),
                          paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                          yaxis_title="Units", legend_orientation="h")
        st.plotly_chart(fig, use_container_width=True)
    with right:
        st.subheader("Projected demand by category")
        chart = decisions.groupby("category", as_index=False).forecast_7d.sum()
        fig = px.bar(chart, x="forecast_7d", y="category", orientation="h", color="category",
                     labels={"forecast_7d": "Forecast units", "category": ""},
                     color_discrete_sequence=["#76c9a8", "#7ca3e7", "#d5aa77", "#ae8fd8", "#df8997"])
        fig.update_layout(height=405, template="plotly_dark", showlegend=False,
                          margin=dict(l=0, r=0, t=15, b=0),
                          paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig, use_container_width=True)
    st.markdown('<div class="note">Forecasts use a supervised random forest trained on prior demand, calendar and weather features. Shaded empirical quantile bands reflect historical holdout residual spreads scaled by horizon length. External validation is required before relying on intervals for safety stock.</div>', unsafe_allow_html=True)

with t2:
    st.subheader(f"Replenishment decision queue ({selected_warehouse})")
    st.caption("Priority is based on expected avoidable shortage margin per dollar, constrained by available budget, supplier pack sizes, and minimum order quantities (MOQ).")
    shown = decisions[["product", "category", "on_hand", "daily_prediction", "shortage_risk_units",
                       "pack_size", "min_order_qty", "order_needed", "order_units", "order_cost", "reason"]].copy()
    shown.columns = ["Product", "Category", "In stock", "Demand/day", "Lead shortage",
                     "Pack", "MOQ", "Wanted units", "Suggested order", "Est. spend ($)", "Why this recommendation"]
    st.dataframe(shown, hide_index=True, use_container_width=True, column_config={
        "Demand/day": st.column_config.NumberColumn(format="%.1f"),
        "Lead shortage": st.column_config.NumberColumn(format="%.1f"),
        "Est. spend ($)": st.column_config.NumberColumn(format="$%.2f")})
    st.download_button("Download replenishment plan (CSV)", data=shown.to_csv(index=False),
                       file_name=f"rescueflow_replenishment_{selected_warehouse.lower().replace(' ', '_')}.csv", mime="text/csv")
    st.markdown(f"**Unspent simulated budget:** ${summary['budget_remaining']:,.2f}")
    st.info("Supplier pack sizes and minimum order quantities are enforced as integer multiples. Unspent budget reflects hard budget constraints.")

with t3:
    st.subheader("Side-by-Side Planning Scenario Comparison")
    st.caption("Compare Scenario A (baseline settings) against Scenario B (custom budget, safety stock, and weather shift) side by side to evaluate differences in units, cost, and downside risks.")

    scen_col1, scen_col2 = st.columns(2)
    with scen_col1:
        st.markdown("### Scenario A (Baseline)")
        a_budget = st.slider("Scenario A Budget ($)", 100, 3500, int(budget), step=50, key="a_bud")
        a_safety = st.slider("Scenario A Safety Stock (days)", 0.0, 5.0, float(safety_days), step=0.5, key="a_saf")
    with scen_col2:
        st.markdown("### Scenario B (Alternative)")
        b_budget = st.slider("Scenario B Budget ($)", 100, 3500, int(budget * 1.25), step=50, key="b_bud")
        b_safety = st.slider("Scenario B Safety Stock (days)", 0.0, 5.0, float(min(5.0, safety_days + 1.0)), step=0.5, key="b_saf")

    try:
        comp_res = compare_scenarios(
            catalog, forecasts.forecasts,
            {"budget": a_budget, "safety_days": a_safety, "horizon_days": 7},
            {"budget": b_budget, "safety_days": b_safety, "horizon_days": 7}
        )
    except Exception as exc:
        st.error(f"Scenario comparison failed: {exc}")
        st.stop()

    sa = comp_res["summary_a"]
    sb = comp_res["summary_b"]

    col_comp1, col_comp2, col_comp3 = st.columns(3)
    col_comp1.metric("Suggested Units Delta (B - A)", f"{sb['order_units'] - sa['order_units']:,} units",
                     delta=f"{sb['order_units'] - sa['order_units']:,} units")
    col_comp2.metric(
        "Order Spend Delta (B - A)",
        f"${sb['order_spend']:,.2f} vs ${sa['order_spend']:,.2f}",
        delta=f"${comp_res['diff_spend']:,.2f}"
    )
    col_comp3.metric(
        "Rescue Potential Delta (B - A)",
        f"{sb['donation_kg']:.1f} kg vs {sa['donation_kg']:.1f} kg",
        delta=f"{comp_res['diff_donation']:.1f} kg"
    )

    st.markdown("### Detailed Scenario Summary Table")
    comparison_table = pd.DataFrame([
        {
            "Metric": "Total Forecast Demand (7d)",
            "Scenario A": f"{sa['total_forecast_units']:,} units",
            "Scenario B": f"{sb['total_forecast_units']:,} units"
        },
        {
            "Metric": "Suggested Order Units",
            "Scenario A": f"{sa['order_units']:,} units",
            "Scenario B": f"{sb['order_units']:,} units"
        },
        {
            "Metric": "Total Order Spend",
            "Scenario A": f"${sa['order_spend']:,.2f}",
            "Scenario B": f"${sb['order_spend']:,.2f}"
        },
        {
            "Metric": "Budget Remaining",
            "Scenario A": f"${sa['budget_remaining']:,.2f}",
            "Scenario B": f"${sb['budget_remaining']:,.2f}"
        },
        {
            "Metric": "Food Rescue / Donation Potential",
            "Scenario A": f"{sa['donation_kg']:.1f} kg",
            "Scenario B": f"{sb['donation_kg']:.1f} kg"
        },
        {
            "Metric": "Illustrative Carbon Proxy",
            "Scenario A": f"{sa['proxy_co2_kg']:.1f} kg CO₂e",
            "Scenario B": f"{sb['proxy_co2_kg']:.1f} kg CO₂e"
        }
    ])
    st.dataframe(comparison_table, hide_index=True, use_container_width=True)
    st.markdown('<div class="note"><strong>Scenario Comparison Interpretation & Downside Risks:</strong> Comparing planning scenarios helps supply chain managers evaluate the financial and operational trade-offs of higher buffer stocks versus tighter capital expenditure constraints. Increasing safety stock or budget mitigates stockout risks during demand surges but may reduce short-term surplus rescue opportunities or tie up capital.</div>', unsafe_allow_html=True)

with t4:
    st.subheader("Supplier Lead Time Uncertainty Scenarios")
    st.caption("Model bounded lead-time variation (Optimistic, Expected, Pessimistic, Severe Delay) and compare recommended order sizes across scenarios.")

    sku_options = catalog.set_index("sku")["product"].to_dict()
    selected_lt_sku = st.selectbox("Select SKU for Lead Time Scenario Comparison", list(sku_options), format_func=lambda x: f"{sku_options[x]}  ·  {x}", key="lt_sku_sel")

    sku_lt_data = lead_time_df[lead_time_df.sku == selected_lt_sku]
    fig_lt = px.bar(sku_lt_data, x="scenario", y="order_units", color="scenario",
                    labels={"scenario": "Lead Time Scenario", "order_units": "Suggested Order Units"},
                    color_discrete_sequence=["#76c9a8", "#7ca3e7", "#d5aa77", "#df8997"])
    fig_lt.update_layout(height=350, template="plotly_dark", showlegend=False,
                         margin=dict(l=0, r=0, t=15, b=0),
                         paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
    st.plotly_chart(fig_lt, use_container_width=True)

    st.markdown("### Scenario Comparison Table")
    lt_table_view = sku_lt_data[["scenario", "product", "category", "lead_days", "order_units", "order_cost", "shortage_risk_units"]].copy()
    lt_table_view.columns = ["Scenario", "Product", "Category", "Lead Days", "Order Units", "Est. Spend ($)", "Lead Shortage"]
    st.dataframe(lt_table_view, hide_index=True, use_container_width=True, column_config={
        "Est. Spend ($)": st.column_config.NumberColumn(format="$%.2f"),
        "Lead Shortage": st.column_config.NumberColumn(format="%.1f")
    })
    st.markdown('<div class="note"><strong>Lead Time Uncertainty Interpretation:</strong> Unbounded supply chains experience shipping delays, port congestion, or regional transit disruptions. Comparing optimistic (-1 day), expected (baseline), pessimistic (+2 days), and severe delay (+4 days) scenarios reveals inventory fragility and helps determine robust safety buffers against unexpected replenishment bottlenecks.</div>', unsafe_allow_html=True)

with t5:
    st.subheader("Multi-Budget Sensitivity & Risk-Coverage Frontier")
    st.caption("Analyze the trade-off between replenishment capital expenditure (budget) and supply chain performance, including lead-time demand coverage proxy, stockout-risk SKUs, and monotonic behavior validation.")

    is_monotonic = verify_monotonic_frontier(frontier_df)
    if is_monotonic:
        st.success("✅ Monotonicity verified: Increasing budget monotonically increases or maintains capital deployment and order units without unexpected regression.")
    else:
        st.warning("⚠️ Monotonicity warning: Non-monotonic order behavior detected across budget increments due to integer pack sizing or MOQ constraints.")

    f_col1, f_col2 = st.columns(2)
    with f_col1:
        fig_cov = px.line(frontier_df, x="budget", y="coverage_proxy_pct", markers=True,
                          labels={"budget": "Replenishment Budget ($)", "coverage_proxy_pct": "Lead Demand Coverage Proxy (%)_"},
                          color_discrete_sequence=["#78e2b2"])
        fig_cov.update_layout(height=370, template="plotly_dark", margin=dict(l=0, r=0, t=15, b=0),
                              paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                              yaxis_title="Coverage Proxy (%)")
        st.plotly_chart(fig_cov, use_container_width=True)
    with f_col2:
        fig_risk = px.line(frontier_df, x="budget", y="shortage_skus", markers=True,
                           labels={"budget": "Replenishment Budget ($)", "shortage_skus": "High-Shortage SKUs"},
                           color_discrete_sequence=["#df8997"])
        fig_risk.update_layout(height=370, template="plotly_dark", margin=dict(l=0, r=0, t=15, b=0),
                               paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                               yaxis_title="High-Shortage SKUs")
        st.plotly_chart(fig_risk, use_container_width=True)

    st.markdown("### Budget Frontier Sensitivity Table")
    frontier_view = frontier_df.copy()
    frontier_view.columns = ["Budget ($)", "Est. Spend ($)", "Order Units", "Donation (kg)", "High Shortage SKUs", "Coverage Proxy (%)"]
    st.dataframe(frontier_view, hide_index=True, use_container_width=True, column_config={
        "Budget ($)": st.column_config.NumberColumn(format="$%.2f"),
        "Est. Spend ($)": st.column_config.NumberColumn(format="$%.2f"),
        "Coverage Proxy (%)": st.column_config.NumberColumn(format="%.1f%%")
    })
    st.markdown('<div class="note"><strong>Budget Frontier Assumptions & Interpretation:</strong> The budget-to-risk frontier evaluates inventory resilience across varying capital constraints. The coverage proxy measures the proportion of expected lead-time demand satisfied by available stock plus feasible replenishment orders. While higher budgets improve coverage and reduce shortage risks, step-function jumps may occur due to minimum order quantities (MOQ) and supplier pack sizes.</div>', unsafe_allow_html=True)

with t6:
    st.subheader("Stockout Risk Scoring & Priority Badges")
    st.caption("Calibrated proxy risk score estimating stockout probability before supplier lead-time replenishment arrives.")
    risk_view = stockout_risk_df[["product", "category", "stock_units", "lead_days", "daily_demand", "lead_time_demand", "stockout_probability", "risk_badge"]].copy()
    risk_view.columns = ["Product", "Category", "In Stock", "Lead (days)", "Demand/day", "Lead Demand", "Risk Probability", "Priority Badge"]
    st.dataframe(risk_view, hide_index=True, use_container_width=True, column_config={
        "Demand/day": st.column_config.NumberColumn(format="%.1f"),
        "Lead Demand": st.column_config.NumberColumn(format="%.1f"),
        "Risk Probability": st.column_config.NumberColumn(format="%.3f")
    })
    st.markdown('<div class="note"><strong>Probability Disclaimer & Interpretation:</strong> Stockout probabilities are calibrated heuristic proxy scores comparing current stock levels against expected lead-time demand. High Risk (>= 75%) indicates stock is likely to deplete before replenishment; Moderate Risk (40-74%) indicates tight margins; Secure (< 40%) indicates adequate buffer. Probabilities assume stationary demand and must not be used as guaranteed operational failure rates without physical warehouse auditing.</div>', unsafe_allow_html=True)

with t7:
    st.subheader("Potential food rescue opportunities")
    st.caption("Donation screening only: inventory above expected demand before shelf-life expiry plus a safety buffer.")
    donation = decisions[decisions.donation_units > 0][["product", "category", "donation_units", "donation_kg", "avoided_co2_kg_proxy"]]
    if len(donation):
        fig = px.bar(donation.sort_values("donation_kg"), y="product", x="donation_kg",
                     orientation="h", color="category", height=320,
                     labels={"donation_kg": "Potential donation (kg)", "product": ""})
        fig.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                          plot_bgcolor="rgba(0,0,0,0)", margin=dict(l=0, r=0, t=5, b=0))
        st.plotly_chart(fig, use_container_width=True)
        st.dataframe(donation, use_container_width=True, hide_index=True)
    else:
        st.info("No donation candidates in this simulated scenario; increase on-hand stock to explore rescue cases.")
    st.metric("Potential carbon impact (illustrative factor only)", f"{summary['proxy_co2_kg']:.1f} kg CO₂e")
    st.warning("Never donate solely based on this estimate. Inspect expiry dates, food handling, allergen labeling, beneficiary demand, transport, and local food-safety law.")

with t8:
    st.subheader("Historical Demand Anomaly Detection")
    st.caption("Rolling historical baseline anomaly detection identifying unexpected sales surges or drops per SKU using robust moving z-scores.")
    anomalies_filtered = anomaly_df[anomaly_df.sku.isin(catalog.sku)].copy()
    anomaly_table = anomalies_filtered[["date", "sku", "units_sold", "expected_demand", "z_score", "anomaly_type", "anomaly_flag"]].sort_values("date", ascending=False)
    st.dataframe(anomaly_table.head(100), hide_index=True, use_container_width=True, column_config={
        "units_sold": st.column_config.NumberColumn(format="%.0f"),
        "expected_demand": st.column_config.NumberColumn(format="%.1f"),
        "z_score": st.column_config.NumberColumn(format="%.2f")
    })
    st.markdown('<div class="note"><strong>False-Positive Guidance & Interpretation:</strong> Historical demand anomalies flag statistical outliers in past sales. These may correspond to unrecorded promotional events, stockouts, data recording errors, or regional holidays. Operators should inspect anomalies before treating them as structural changes in demand.</div>', unsafe_allow_html=True)

with t9:
    st.subheader("Model Quality & Backtesting Metrics")
    st.caption("Chronological holdout performance evaluated against a rolling 7-day moving average baseline across all SKUs.")
    metrics_view = forecasts.metrics.copy()
    metrics_view.columns = ["SKU", "Model MAE", "Baseline MAE", "Validation Days", "Residual Std"]
    st.dataframe(metrics_view, hide_index=True, use_container_width=True, column_config={
        "Model MAE": st.column_config.NumberColumn(format="%.2f"),
        "Baseline MAE": st.column_config.NumberColumn(format="%.2f"),
        "Residual Std": st.column_config.NumberColumn(format="%.2f")
    })
    st.markdown("### Multi-Horizon Autoregressive Backtest")
    st.dataframe(forecasts.multiday_metrics, hide_index=True, use_container_width=True, column_config={
        "multiday_mae": st.column_config.NumberColumn(format="%.2f")
    })
    st.markdown('<div class="note"><strong>Model Limits:</strong> The Random Forest regressor is trained on synthetic features. Backtesting uses chronological holdouts. Multi-horizon rollouts simulate multi-day dependencies. Performance on real retail data requires periodic re-training and drift monitoring.</div>', unsafe_allow_html=True)

with t10:
    st.subheader("Data Sources, Assumptions & Methodology")
    st.markdown("""
    ### 1. Overview
    RescueFlow AI provides transparent decision support for food inventory management, replenishment optimization, and surplus rescue screening. All calculations operate on user-provided or demonstration synthetic data.

    ### 2. Core Modules & Methodology
    - **Demand Intelligence:** Random Forest regression incorporating calendar features, rolling lag features, weather covariates, and promotion flags.
    - **Replenishment Engine:** Ranks reorder urgency based on expected avoidable shortage margin per dollar, constrained by strict capital budgets, supplier pack sizes, and minimum order quantities (MOQ).
    - **Budget Frontier Analysis:** Evaluates multi-budget sensitivity and risk-coverage trade-offs, computing lead-time demand coverage and verifying monotonic behavior.
    - **Stockout Risk Scoring:** Heuristic probabilistic scoring estimating stockout likelihood prior to lead-time replenishment delivery.
    - **Food Rescue Screening:** Conservative inventory screening identifying surplus stock exceeding expected demand and safety buffers before shelf-life expiration.

    ### 3. Model & Data Limits
    - **Synthetic Data:** Demonstration data is entirely synthetic and must not be used for live commercial procurement or food safety decisions without empirical validation.
    - **Uncertainty Intervals:** Empirical quantile residual bands are heuristic approximations of forecast variance.
    - **Carbon & Emissions Proxies:** Illustrative emission factors are non-audited estimates.
    """)
