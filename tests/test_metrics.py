import pandas as pd
import pytest

from loadpilot.metrics import (
    building_risk_ranking,
    campus_building_type_matrix,
    compute_kpis,
    daily_totals,
    dispatch_recommendations,
    export_csv,
    filter_readings,
    load_readings,
)


@pytest.fixture
def readings():
    return load_readings()


def _make_frame(overrides=None, n=1):
    """Build a minimal single-row DataFrame with sensible defaults, then apply overrides."""
    base = {
        "reading_date": pd.Timestamp("2026-05-04"),
        "campus": "North",
        "building": "TestBldg",
        "building_type": "Lab",
        "tariff_period": "peak",
        "demand_event": 1,
        "load_kwh": 1000,
        "peak_kw": 400,
        "solar_kwh": 200,
        "battery_charge_kwh": 100,
        "battery_discharge_kwh": 80,
        "shed_kwh": 50,
        "shifted_kwh": 40,
        "comfort_minutes": 10,
        "critical_load_kwh": 500,
        "price_per_kwh": 0.30,
        "demand_charge_rate": 18,
    }
    if overrides:
        base.update(overrides)
    frame = pd.DataFrame([base] * n)
    frame["net_grid_kwh"] = frame["load_kwh"] - frame["solar_kwh"] - frame["battery_discharge_kwh"]
    frame["flex_kwh"] = frame["battery_discharge_kwh"] + frame["shed_kwh"] + frame["shifted_kwh"]
    return frame


# --- Filter tests ---

class TestFilter:
    def test_filter_by_campus(self, readings):
        result = filter_readings(readings, campuses=["North"])
        assert set(result["campus"].unique()) == {"North"}
        assert len(result) > 0

    def test_filter_by_building_type(self, readings):
        result = filter_readings(readings, building_types=["Lab"])
        assert set(result["building_type"].unique()) == {"Lab"}

    def test_filter_by_tariff_period(self, readings):
        result = filter_readings(readings, tariff_periods=["peak"])
        assert set(result["tariff_period"].unique()) == {"peak"}

    def test_filter_by_demand_event(self, readings):
        result = filter_readings(readings, demand_events=[1])
        assert set(result["demand_event"].unique()) == {1}

    def test_filter_by_date(self, readings):
        date = readings["reading_date"].iloc[0]
        result = filter_readings(readings, dates=[date])
        assert len(result) == 6

    def test_empty_campus_filter_returns_empty(self, readings):
        result = filter_readings(readings, campuses=[])
        assert len(result) == 0

    def test_empty_building_type_filter_returns_empty(self, readings):
        result = filter_readings(readings, building_types=[])
        assert len(result) == 0

    def test_empty_tariff_filter_returns_empty(self, readings):
        result = filter_readings(readings, tariff_periods=[])
        assert len(result) == 0

    def test_empty_demand_event_filter_returns_empty(self, readings):
        result = filter_readings(readings, demand_events=[])
        assert len(result) == 0

    def test_empty_date_filter_returns_empty(self, readings):
        result = filter_readings(readings, dates=[])
        assert len(result) == 0


# --- KPI tests ---

class TestKPIs:
    def test_kpis_full_data(self, readings):
        kpis = compute_kpis(readings)
        assert kpis["total_load_kwh"] == readings["load_kwh"].sum()
        assert kpis["net_grid_kwh"] == readings["net_grid_kwh"].sum()
        assert kpis["peak_kw"] == readings["peak_kw"].max()

    def test_solar_coverage_ratio(self, readings):
        kpis = compute_kpis(readings)
        expected = readings["solar_kwh"].sum() / readings["load_kwh"].sum()
        assert abs(kpis["solar_coverage"] - expected) < 1e-9

    def test_peak_shaving_achievement_ratio(self, readings):
        kpis = compute_kpis(readings)
        expected = readings["flex_kwh"].sum() / readings["load_kwh"].sum()
        assert abs(kpis["peak_shaving_achievement"] - expected) < 1e-9

    def test_kpis_empty_data(self, readings):
        empty = filter_readings(readings, campuses=[])
        kpis = compute_kpis(empty)
        assert kpis["total_load_kwh"] == 0.0
        assert kpis["solar_coverage"] == 0.0
        assert kpis["peak_shaving_achievement"] == 0.0
        assert kpis["demand_charge_exposure"] == 0.0

    def test_solar_coverage_between_0_and_1(self, readings):
        kpis = compute_kpis(readings)
        assert 0.0 <= kpis["solar_coverage"] <= 1.0

    def test_peak_shaving_between_0_and_1(self, readings):
        kpis = compute_kpis(readings)
        assert 0.0 <= kpis["peak_shaving_achievement"] <= 1.0

    def test_solar_exceeds_load_clamped_to_1(self):
        frame = _make_frame({"load_kwh": 100, "solar_kwh": 200, "battery_discharge_kwh": 0})
        kpis = compute_kpis(frame)
        assert kpis["solar_coverage"] == 1.0

    def test_flex_exceeds_load_clamped_to_1(self):
        frame = _make_frame({
            "load_kwh": 100,
            "battery_discharge_kwh": 60,
            "shed_kwh": 50,
            "shifted_kwh": 40,
        })
        kpis = compute_kpis(frame)
        assert kpis["peak_shaving_achievement"] == 1.0

    def test_zero_load_returns_zero_ratios(self):
        frame = _make_frame({
            "load_kwh": 0,
            "solar_kwh": 0,
            "battery_discharge_kwh": 0,
            "shed_kwh": 0,
            "shifted_kwh": 0,
            "peak_kw": 0,
        })
        kpis = compute_kpis(frame)
        assert kpis["solar_coverage"] == 0.0
        assert kpis["peak_shaving_achievement"] == 0.0
        assert kpis["avg_price_per_kwh"] == 0.0

    def test_avg_price_is_weighted_not_simple_mean(self):
        rows = pd.DataFrame([
            {
                "reading_date": pd.Timestamp("2026-05-04"),
                "campus": "N", "building": "A", "building_type": "Lab",
                "tariff_period": "peak", "demand_event": 1,
                "load_kwh": 800, "peak_kw": 300, "solar_kwh": 100,
                "battery_charge_kwh": 50, "battery_discharge_kwh": 50,
                "shed_kwh": 10, "shifted_kwh": 10,
                "comfort_minutes": 5, "critical_load_kwh": 400,
                "price_per_kwh": 0.40, "demand_charge_rate": 18,
            },
            {
                "reading_date": pd.Timestamp("2026-05-04"),
                "campus": "S", "building": "B", "building_type": "Office",
                "tariff_period": "offpeak", "demand_event": 0,
                "load_kwh": 200, "peak_kw": 100, "solar_kwh": 50,
                "battery_charge_kwh": 20, "battery_discharge_kwh": 20,
                "shed_kwh": 5, "shifted_kwh": 5,
                "comfort_minutes": 2, "critical_load_kwh": 100,
                "price_per_kwh": 0.10, "demand_charge_rate": 8,
            },
        ])
        rows["net_grid_kwh"] = rows["load_kwh"] - rows["solar_kwh"] - rows["battery_discharge_kwh"]
        rows["flex_kwh"] = rows["battery_discharge_kwh"] + rows["shed_kwh"] + rows["shifted_kwh"]
        kpis = compute_kpis(rows)
        # Weighted: (650*0.40 + 130*0.10) / 1000 = 0.273
        expected = (650 * 0.40 + 130 * 0.10) / 1000
        assert abs(kpis["avg_price_per_kwh"] - expected) < 1e-9
        # Simple mean would be 0.25, which is different
        assert abs(kpis["avg_price_per_kwh"] - 0.25) > 0.01


# --- Matrix tests ---

class TestMatrix:
    def test_matrix_shape(self, readings):
        matrix = campus_building_type_matrix(readings)
        assert set(matrix.index) == set(readings["campus"].unique())
        assert set(matrix.columns) == set(readings["building_type"].unique())

    def test_matrix_values_positive(self, readings):
        matrix = campus_building_type_matrix(readings)
        assert (matrix >= 0).all().all()

    def test_matrix_empty_input(self, readings):
        empty = filter_readings(readings, campuses=[])
        matrix = campus_building_type_matrix(empty)
        assert matrix.empty


# --- Risk ranking tests ---

class TestRiskRanking:
    def test_risk_levels_valid(self, readings):
        ranking = building_risk_ranking(readings)
        assert set(ranking["risk_level"].unique()).issubset({"high", "medium", "low"})

    def test_sorted_by_risk_level(self, readings):
        ranking = building_risk_ranking(readings)
        levels = ranking["risk_level"].tolist()
        order = {"high": 0, "medium": 1, "low": 2}
        mapped = [order[l] for l in levels]
        assert mapped == sorted(mapped)

    def test_action_values_in_priority_list(self, readings):
        ranking = building_risk_ranking(readings)
        valid_actions = {"protect_critical_load", "adjust_battery", "reduce_peak", "review_comfort", "monitor"}
        assert set(ranking["action"].unique()).issubset(valid_actions)

    def test_empty_input_returns_empty_with_columns(self, readings):
        empty = filter_readings(readings, campuses=[])
        ranking = building_risk_ranking(empty)
        assert len(ranking) == 0
        assert "building" in ranking.columns
        assert "risk_level" in ranking.columns
        assert "action" in ranking.columns

    def test_composite_score_range(self, readings):
        ranking = building_risk_ranking(readings)
        assert (ranking["composite_score"] >= 0).all()
        assert (ranking["composite_score"] <= 1).all()


# --- Dispatch action priority tests ---

class TestDispatchRecommendations:
    def test_action_priority_order(self, readings):
        recs = dispatch_recommendations(readings)
        priority = ["protect_critical_load", "adjust_battery", "reduce_peak", "review_comfort", "monitor"]
        action_order = {a: i for i, a in enumerate(priority)}
        indices = [action_order[a] for a in recs["action"]]
        assert indices == sorted(indices)

    def test_only_medium_and_high(self, readings):
        recs = dispatch_recommendations(readings)
        if not recs.empty:
            assert set(recs["risk_level"].unique()).issubset({"high", "medium"})

    def test_no_monitor_action(self, readings):
        recs = dispatch_recommendations(readings)
        if not recs.empty:
            assert "monitor" not in recs["action"].values

    def test_columns_match_csv(self, readings):
        recs = dispatch_recommendations(readings)
        csv = export_csv(readings)
        csv_header = csv.strip().split("\n")[0].split(",")
        assert list(recs.columns) == csv_header

    def test_empty_input(self, readings):
        empty = filter_readings(readings, campuses=[])
        recs = dispatch_recommendations(empty)
        assert len(recs) == 0


# --- CSV export tests ---

class TestExportCSV:
    def test_csv_excludes_low_risk(self, readings):
        csv = export_csv(readings)
        lines = csv.strip().split("\n")
        header = lines[0].split(",")
        risk_idx = header.index("risk_level")
        for line in lines[1:]:
            assert line.split(",")[risk_idx] in ("high", "medium")

    def test_csv_excludes_monitor(self, readings):
        csv = export_csv(readings)
        lines = csv.strip().split("\n")
        header = lines[0].split(",")
        action_idx = header.index("action")
        for line in lines[1:]:
            assert line.split(",")[action_idx] != "monitor"

    def test_csv_column_order(self, readings):
        csv = export_csv(readings)
        header = csv.strip().split("\n")[0].split(",")
        expected = [
            "building", "campus", "building_type", "risk_level",
            "composite_score", "action",
            "demand_charge_score", "grid_dependency_score",
            "comfort_score", "critical_shed_score", "battery_underuse_score",
        ]
        assert header == expected

    def test_csv_empty_preserves_header(self, readings):
        empty = filter_readings(readings, campuses=[])
        csv = export_csv(empty)
        lines = csv.strip().split("\n")
        assert len(lines) == 1
        assert "building" in lines[0]

    def test_csv_no_risk_preserves_header(self, readings):
        low_only = filter_readings(readings, tariff_periods=["offpeak"])
        csv = export_csv(low_only)
        lines = csv.strip().split("\n")
        assert "building" in lines[0]

    def test_dispatch_and_csv_same_data(self, readings):
        recs = dispatch_recommendations(readings)
        csv = export_csv(readings)
        csv_lines = csv.strip().split("\n")
        assert len(csv_lines) - 1 == len(recs)
