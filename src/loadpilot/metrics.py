from pathlib import Path

import pandas as pd


DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "load_readings.csv"


def load_readings(path: str | Path = DATA_PATH) -> pd.DataFrame:
    frame = pd.read_csv(path, parse_dates=["reading_date"])
    frame["net_grid_kwh"] = frame["load_kwh"] - frame["solar_kwh"] - frame["battery_discharge_kwh"]
    frame["flex_kwh"] = frame["battery_discharge_kwh"] + frame["shed_kwh"] + frame["shifted_kwh"]
    return frame


def daily_totals(frame: pd.DataFrame) -> pd.DataFrame:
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


def building_summary(frame: pd.DataFrame) -> pd.DataFrame:
    summary = (
        frame.groupby("building", as_index=False)
        .agg(
            load_kwh=("load_kwh", "sum"),
            net_grid_kwh=("net_grid_kwh", "sum"),
            peak_kw=("peak_kw", "max"),
            flex_kwh=("flex_kwh", "sum"),
        )
        .sort_values("building")
    )
    summary["grid_share"] = summary["net_grid_kwh"] / summary["load_kwh"].replace(0, 1)
    return summary
