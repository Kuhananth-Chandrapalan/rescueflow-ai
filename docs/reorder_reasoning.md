# Human-Readable Reorder Reasoning & Decision Assumptions

## Overview
RescueFlow AI generates transparent, auditable decision recommendations for inventory replenishment and food rescue screening. The reorder reasoning engine synthesizes four core supply chain parameters into a clear, natural language explanation for every SKU:

1. **Demand**: Projected daily consumption and 7-day cumulative sales expectations derived from machine learning forecasts.
2. **Shelf-Life**: Maximum allowable storage duration constraints preventing over-accumulation of perishable goods.
3. **Shortage Risks**: Expected stock depletion relative to supplier lead times and safety stock buffers.
4. **Budget & Supplier Constraints**: Hard financial budget caps, minimum order quantities (MOQs), and supplier pack sizing multiples.

## Assumptions & Model Limits
- **Stationarity & Forecast Error**: Forecasts assume historical demand patterns and weather/calendar features generalize to future planning horizons. Actual demand spikes or supply chain shocks may deviate from empirical prediction bands.
- **Replenishment Atomicity**: Supplier pack sizes and MOQs are strictly enforced as integer multiples. Unspent budget reflects hard remaining capital limits.
- **Rescue Screening**: Food rescue surplus indicators are conservative heuristics comparing on-hand stock against expected consumption before expiry. Human physical inspection and food safety adherence are mandatory before any rescue or donation action.

## User-Facing Interpretation
Operators can inspect the exact reasoning string for each SKU in the Replenishment decision queue table. Explanations make explicit the quantitative factors driving whether an order was placed, constrained, or skipped.