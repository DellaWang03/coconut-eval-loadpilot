import streamlit as st

from loadpilot.metrics import (
    campus_building_type_matrix,
    compute_kpis,
    daily_totals,
    dispatch_recommendations,
    building_risk_ranking,
    export_csv,
    filter_readings,
    load_readings,
)


st.set_page_config(page_title="LoadPilot – Energy Dispatch", layout="wide")
st.title("LoadPilot – Energy Dispatch Morning Meeting")

readings = load_readings()

# --- Sidebar filters ---
st.sidebar.header("Filters")

all_campuses = sorted(readings["campus"].unique())
all_building_types = sorted(readings["building_type"].unique())
all_tariff_periods = sorted(readings["tariff_period"].unique())
all_demand_events = sorted(readings["demand_event"].unique())
all_dates = sorted(readings["reading_date"].dt.date.unique())

sel_campuses = st.sidebar.multiselect("Campus", all_campuses, default=all_campuses)
sel_building_types = st.sidebar.multiselect("Building Type", all_building_types, default=all_building_types)
sel_tariff_periods = st.sidebar.multiselect("Tariff Period", all_tariff_periods, default=all_tariff_periods)
sel_demand_events = st.sidebar.multiselect("Demand Event", all_demand_events, default=all_demand_events)
sel_dates = st.sidebar.multiselect("Date", all_dates, default=all_dates)

filtered = filter_readings(
    readings,
    campuses=sel_campuses,
    building_types=sel_building_types,
    tariff_periods=sel_tariff_periods,
    demand_events=sel_demand_events,
    dates=sel_dates,
)

# --- KPI metrics ---
kpis = compute_kpis(filtered)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Total Load (kWh)", f"{kpis['total_load_kwh']:,.0f}")
c2.metric("Net Grid (kWh)", f"{kpis['net_grid_kwh']:,.0f}")
c3.metric("Peak (kW)", f"{kpis['peak_kw']:,.0f}")
c4.metric("Solar Coverage", f"{kpis['solar_coverage']:.1%}")

c5, c6, c7, c8 = st.columns(4)
c5.metric("Peak Shaving Achievement", f"{kpis['peak_shaving_achievement']:.1%}")
c6.metric("Comfort Impact (min)", f"{kpis['comfort_impact_minutes']:,.0f}")
c7.metric("Avg Price ($/kWh)", f"{kpis['avg_price_per_kwh']:.3f}")
c8.metric("Demand Charge Exposure ($)", f"{kpis['demand_charge_exposure']:,.0f}")

# --- Daily trend ---
st.subheader("Daily Load Trend")
daily = daily_totals(filtered)
if not daily.empty:
    st.line_chart(daily.set_index("reading_date")[["load_kwh", "net_grid_kwh", "solar_kwh"]])
else:
    st.info("No data for current filter selection.")

# --- Campus × Building Type matrix ---
st.subheader("Campus × Building Type Matrix (kWh)")
matrix = campus_building_type_matrix(filtered)
if not matrix.empty:
    st.dataframe(matrix, use_container_width=True)
else:
    st.info("No data for current filter selection.")

# --- Risk ranking ---
st.subheader("Building Risk Ranking")
risk = building_risk_ranking(filtered)
if not risk.empty:
    st.dataframe(risk, use_container_width=True)
else:
    st.info("No data for current filter selection.")

# --- Dispatch recommendations ---
st.subheader("Morning Dispatch Recommendations")
recs = dispatch_recommendations(filtered)
if not recs.empty:
    st.dataframe(recs, use_container_width=True)
else:
    st.info("No data for current filter selection.")

# --- CSV export ---
st.subheader("Export")
csv_data = export_csv(filtered)
st.download_button("Download Risk Report (CSV)", csv_data, file_name="risk_report.csv", mime="text/csv")
