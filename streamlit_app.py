import streamlit as st

from loadpilot.metrics import building_summary, daily_totals, load_readings


st.set_page_config(page_title="LoadPilot", layout="wide")
st.title("LoadPilot")
st.caption("Building load operations review")

readings = load_readings()
daily = daily_totals(readings)
buildings = building_summary(readings)

col1, col2, col3 = st.columns(3)
col1.metric("Load kWh", f"{readings['load_kwh'].sum():,.0f}")
col2.metric("Net grid kWh", f"{readings['net_grid_kwh'].sum():,.0f}")
col3.metric("Peak kW", f"{readings['peak_kw'].max():,.0f}")

st.subheader("Daily totals")
st.line_chart(daily.set_index("reading_date")[["load_kwh", "net_grid_kwh", "solar_kwh"]])

st.subheader("Building summary")
st.dataframe(buildings, use_container_width=True)
