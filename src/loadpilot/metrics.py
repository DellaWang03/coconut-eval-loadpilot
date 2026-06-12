from pathlib import Path

import pandas as pd


DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "load_readings.csv"


def load_readings(path: str | Path = DATA_PATH) -> pd.DataFrame:
    frame = pd.read_csv(path, parse_dates=["reading_date"])
    frame["net_grid_kwh"] = frame["load_kwh"] - frame["solar_kwh"] - frame["battery_discharge_kwh"]
    frame["flex_kwh"] = frame["battery_discharge_kwh"] + frame["shed_kwh"] + frame["shifted_kwh"]
    return frame


def filter_readings(
    frame: pd.DataFrame,
    *,
    campuses: list[str] | None = None,
    building_types: list[str] | None = None,
    tariff_periods: list[str] | None = None,
    demand_events: list[int] | None = None,
    dates: list | None = None,
) -> pd.DataFrame:
    filtered = frame.copy()
    if campuses is not None:
        filtered = filtered[filtered["campus"].isin(campuses)]
    if building_types is not None:
        filtered = filtered[filtered["building_type"].isin(building_types)]
    if tariff_periods is not None:
        filtered = filtered[filtered["tariff_period"].isin(tariff_periods)]
    if demand_events is not None:
        filtered = filtered[filtered["demand_event"].isin(demand_events)]
    if dates is not None:
        filtered = filtered[filtered["reading_date"].isin(pd.to_datetime(dates))]
    return filtered


def compute_kpis(frame: pd.DataFrame) -> dict:
    if frame.empty:
        return {
            "total_load_kwh": 0.0,
            "net_grid_kwh": 0.0,
            "peak_kw": 0.0,
            "solar_coverage": 0.0,
            "peak_shaving_achievement": 0.0,
            "comfort_impact_minutes": 0.0,
            "avg_price_per_kwh": 0.0,
            "demand_charge_exposure": 0.0,
        }
    total_load = frame["load_kwh"].sum()
    solar_total = frame["solar_kwh"].sum()
    flex_total = frame["flex_kwh"].sum()
    net_grid_cost = (frame["net_grid_kwh"] * frame["price_per_kwh"]).sum()
    return {
        "total_load_kwh": float(total_load),
        "net_grid_kwh": float(frame["net_grid_kwh"].sum()),
        "peak_kw": float(frame["peak_kw"].max()),
        "solar_coverage": min(1.0, float(solar_total / total_load)) if total_load > 0 else 0.0,
        "peak_shaving_achievement": min(1.0, float(flex_total / total_load)) if total_load > 0 else 0.0,
        "comfort_impact_minutes": float(frame["comfort_minutes"].sum()),
        "avg_price_per_kwh": float(net_grid_cost / total_load) if total_load > 0 else 0.0,
        "demand_charge_exposure": float(frame["peak_kw"].max() * frame["demand_charge_rate"].max()),
    }


def daily_totals(frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty:
        return pd.DataFrame(columns=["reading_date", "load_kwh", "net_grid_kwh", "solar_kwh", "shed_kwh"])
    return (
        frame.groupby("reading_date", as_index=False)
        .agg(
            load_kwh=("load_kwh", "sum"),
            net_grid_kwh=("net_grid_kwh", "sum"),
            solar_kwh=("solar_kwh", "sum"),
            shed_kwh=("shed_kwh", "sum"),
        )
        .sort_values("reading_date")
    )


def campus_building_type_matrix(frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty:
        return pd.DataFrame()
    return frame.pivot_table(
        index="campus",
        columns="building_type",
        values="load_kwh",
        aggfunc="sum",
        fill_value=0,
    )


_RISK_WEIGHTS = {
    "demand_charge_score": 0.30,
    "grid_dependency_score": 0.25,
    "comfort_score": 0.20,
    "critical_shed_score": 0.15,
    "battery_underuse_score": 0.10,
}

_ACTION_PRIORITY = [
    "protect_critical_load",
    "adjust_battery",
    "reduce_peak",
    "review_comfort",
    "monitor",
]


def _score_demand_charge(row: pd.Series) -> float:
    exposure = row["peak_kw"] * row["demand_charge_rate"]
    if exposure >= 10000:
        return 1.0
    return exposure / 10000


def _score_grid_dependency(row: pd.Series) -> float:
    if row["load_kwh"] == 0:
        return 0.0
    return row["net_grid_kwh"] / row["load_kwh"]


def _score_comfort(row: pd.Series) -> float:
    if row["comfort_minutes"] >= 60:
        return 1.0
    return row["comfort_minutes"] / 60


def _score_critical_shed(row: pd.Series) -> float:
    if row["critical_load_kwh"] == 0:
        return 0.0
    return row["shed_kwh"] / row["critical_load_kwh"]


def _score_battery_underuse(row: pd.Series) -> float:
    capacity = row["battery_charge_kwh"]
    if capacity == 0:
        return 0.0
    utilization = row["battery_discharge_kwh"] / capacity
    return max(0.0, 1.0 - utilization)


def _composite_risk(scores: dict) -> float:
    return sum(scores[k] * _RISK_WEIGHTS[k] for k in _RISK_WEIGHTS)


def _risk_level(composite: float) -> str:
    if composite >= 0.6:
        return "high"
    if composite >= 0.35:
        return "medium"
    return "low"


def _select_action(scores: dict) -> str:
    if scores["critical_shed_score"] >= 0.3:
        return "protect_critical_load"
    if scores["battery_underuse_score"] >= 0.5:
        return "adjust_battery"
    if scores["demand_charge_score"] >= 0.5:
        return "reduce_peak"
    if scores["comfort_score"] >= 0.5:
        return "review_comfort"
    return "monitor"


def building_risk_ranking(frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty:
        return pd.DataFrame(columns=[
            "building", "campus", "building_type", "risk_level",
            "composite_score", "action",
            "demand_charge_score", "grid_dependency_score",
            "comfort_score", "critical_shed_score", "battery_underuse_score",
        ])
    agg = frame.groupby(["building", "campus", "building_type"], as_index=False).agg(
        load_kwh=("load_kwh", "sum"),
        net_grid_kwh=("net_grid_kwh", "sum"),
        peak_kw=("peak_kw", "max"),
        solar_kwh=("solar_kwh", "sum"),
        battery_charge_kwh=("battery_charge_kwh", "sum"),
        battery_discharge_kwh=("battery_discharge_kwh", "sum"),
        shed_kwh=("shed_kwh", "sum"),
        shifted_kwh=("shifted_kwh", "sum"),
        comfort_minutes=("comfort_minutes", "sum"),
        critical_load_kwh=("critical_load_kwh", "sum"),
        demand_charge_rate=("demand_charge_rate", "max"),
    )
    rows = []
    for _, row in agg.iterrows():
        scores = {
            "demand_charge_score": _score_demand_charge(row),
            "grid_dependency_score": _score_grid_dependency(row),
            "comfort_score": _score_comfort(row),
            "critical_shed_score": _score_critical_shed(row),
            "battery_underuse_score": _score_battery_underuse(row),
        }
        composite = _composite_risk(scores)
        rows.append({
            "building": row["building"],
            "campus": row["campus"],
            "building_type": row["building_type"],
            "risk_level": _risk_level(composite),
            "composite_score": round(composite, 4),
            "action": _select_action(scores),
            **{k: round(v, 4) for k, v in scores.items()},
        })
    result = pd.DataFrame(rows)
    level_order = {"high": 0, "medium": 1, "low": 2}
    result["_level_sort"] = result["risk_level"].map(level_order)
    result = result.sort_values(["_level_sort", "composite_score"], ascending=[True, False]).drop(columns="_level_sort").reset_index(drop=True)
    return result


_DISPATCH_COLUMNS = [
    "building", "campus", "building_type", "risk_level",
    "composite_score", "action",
    "demand_charge_score", "grid_dependency_score",
    "comfort_score", "critical_shed_score", "battery_underuse_score",
]


def dispatch_recommendations(frame: pd.DataFrame) -> pd.DataFrame:
    ranking = building_risk_ranking(frame)
    if ranking.empty:
        return pd.DataFrame(columns=_DISPATCH_COLUMNS)
    result = ranking[ranking["risk_level"].isin(["high", "medium"])].copy()
    result = result[result["action"] != "monitor"]
    if result.empty:
        return pd.DataFrame(columns=_DISPATCH_COLUMNS)
    action_order = {a: i for i, a in enumerate(_ACTION_PRIORITY)}
    result["_action_sort"] = result["action"].map(action_order)
    level_order = {"high": 0, "medium": 1, "low": 2}
    result["_level_sort"] = result["risk_level"].map(level_order)
    result = result.sort_values(["_action_sort", "_level_sort", "composite_score"], ascending=[True, True, False])
    result = result[_DISPATCH_COLUMNS].reset_index(drop=True)
    return result


def export_csv(frame: pd.DataFrame) -> str:
    recs = dispatch_recommendations(frame)
    if recs.empty:
        return ",".join(_DISPATCH_COLUMNS) + "\n"
    return recs.to_csv(index=False)
