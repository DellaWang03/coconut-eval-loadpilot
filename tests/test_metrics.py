from loadpilot.metrics import building_summary, daily_totals, load_readings


def test_load_readings_adds_derived_columns():
    frame = load_readings()

    assert len(frame) == 30
    assert "net_grid_kwh" in frame.columns
    assert "flex_kwh" in frame.columns
    assert frame.iloc[0]["net_grid_kwh"] == 1310
    assert frame.iloc[0]["flex_kwh"] == 355


def test_daily_totals_are_sorted_and_aggregated():
    frame = load_readings()

    daily = daily_totals(frame)

    assert daily["reading_date"].is_monotonic_increasing
    assert daily.iloc[0]["load_kwh"] == 8560
    assert daily.iloc[-1]["solar_kwh"] == 1188
    assert daily.iloc[-1]["shed_kwh"] == 196


def test_building_summary_has_grid_share():
    frame = load_readings()

    buildings = building_summary(frame)
    compute = buildings[buildings["building"] == "Compute Hall"].iloc[0]

    assert compute["load_kwh"] == 11900
    assert compute["peak_kw"] == 562
    assert round(compute["grid_share"], 3) == 0.821
