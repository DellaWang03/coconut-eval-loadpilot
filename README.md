# LoadPilot – Energy Dispatch Morning Meeting Dashboard

LoadPilot is a Streamlit dashboard for energy dispatch morning meetings. It helps operations teams identify buildings that need peak shaving, evaluate battery/storage strategies, and generate actionable dispatch recommendations.

## Features

- **Sidebar filters**: campus, building type, tariff period, demand event, date (multi-select; clearing any filter shows empty results)
- **KPI bar**: total load, net grid purchase, peak demand, solar coverage ratio, peak shaving achievement, comfort impact, average price per kWh, demand charge exposure
- **Daily load trend**: time-series chart of load, net grid, and solar generation
- **Campus × Building Type matrix**: pivot table of total load by campus and building type
- **Building risk ranking**: all buildings with composite risk score (high/medium/low); low-risk buildings with "monitor" action stay here for visibility
- **Dispatch recommendations**: actionable dispatch list — only medium/high risk buildings with non-monitor actions, sorted by action priority
- **CSV export**: same dataset as dispatch recommendations table (medium/high, no monitor); empty data preserves header row

## KPI Formulas

| KPI | Formula |
|-----|---------|
| Total Load | `sum(load_kwh)` |
| Net Grid | `sum(load_kwh - solar_kwh - battery_discharge_kwh)` |
| Peak | `max(peak_kw)` |
| Solar Coverage | `min(1.0, sum(solar_kwh) / sum(load_kwh))` — clamped to [0, 1] |
| Peak Shaving Achievement | `min(1.0, sum(flex_kwh) / sum(load_kwh))` where flex = battery_discharge + shed + shifted — clamped to [0, 1] |
| Comfort Impact | `sum(comfort_minutes)` |
| Avg Price ($/kWh) | `sum(net_grid_kwh × price_per_kwh) / sum(load_kwh)` — net-grid-cost-weighted, not simple average |
| Demand Charge Exposure | `max(peak_kw) × max(demand_charge_rate)` |

## Risk Scoring

Composite score = weighted sum of five sub-scores:

| Sub-score | Weight | Calculation |
|-----------|--------|-------------|
| Demand charge | 30% | `peak_kw × demand_charge_rate / 10000` (capped at 1.0) |
| Grid dependency | 25% | `net_grid_kwh / load_kwh` |
| Comfort | 20% | `comfort_minutes / 60` (capped at 1.0) |
| Critical shed | 15% | `shed_kwh / critical_load_kwh` |
| Battery underuse | 10% | `1 - battery_discharge_kwh / battery_charge_kwh` (floored at 0) |

Risk levels: **high** ≥ 0.6, **medium** ≥ 0.35, **low** < 0.35

## Action Selection (priority order)

1. `protect_critical_load` — critical_shed_score ≥ 0.3
2. `adjust_battery` — battery_underuse_score ≥ 0.5
3. `reduce_peak` — demand_charge_score ≥ 0.5
4. `review_comfort` — comfort_score ≥ 0.5
5. `monitor` — default (stays in risk ranking, excluded from dispatch table)

## Setup

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
```

## Run

```bash
.venv/bin/streamlit run streamlit_app.py
```

## Test

```bash
.venv/bin/python -m pytest -q
```

## Project Structure

```
src/loadpilot/metrics.py   – filtering, KPIs, matrix, risk scoring, dispatch, CSV export
streamlit_app.py           – UI layer (display only, no business logic)
data/load_readings.csv     – sample data
tests/test_metrics.py      – unit tests covering filters, KPIs, edge cases, matrix, risk, actions, export
```
