"""Streamlit Port Flow Cockpit for Global Maritime & Air Supply Chain Port Congestion."""

from __future__ import annotations

import json
import numpy as np
import pandas as pd
import streamlit as st

from portkit.charts import (
    plot_global_corridor_map,
    plot_lod_decomposition,
    plot_market_heatmap_and_trend,
    plot_rerouting_simulator,
)
from portkit.config import DATA_EXPORT_DIR, IMAGES_DIR, SNAPSHOT_PATH
from portkit.pipeline import run_pipeline
from portkit.simulate import simulate_freight_rerouting

st.set_page_config(
    page_title="Global Maritime & Air Port Congestion Cockpit",
    page_icon="🚢",
    layout="wide",
)


@st.cache_data(show_spinner=False)
def load_cockpit_data():
    fact_path = DATA_EXPORT_DIR / "fact_supply_orders_clean.csv"
    lod_path = DATA_EXPORT_DIR / "country_mode_lod_benchmark.csv"
    corridor_path = DATA_EXPORT_DIR / "corridor_flow_summary.csv"
    monthly_path = DATA_EXPORT_DIR / "market_monthly_trend.csv"
    grid_path = DATA_EXPORT_DIR / "rerouting_simulation_grid.csv"

    if not (fact_path.exists() and lod_path.exists() and corridor_path.exists() and SNAPSHOT_PATH.exists()):
        run_pipeline()

    fact_df = pd.read_csv(fact_path)
    lod_df = pd.read_csv(lod_path)
    corridor_df = pd.read_csv(corridor_path)
    monthly_df = pd.read_csv(monthly_path)
    grid_df = pd.read_csv(grid_path)
    snapshot = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    return fact_df, lod_df, corridor_df, monthly_df, grid_df, snapshot


fact_df, lod_df, corridor_df, monthly_df, grid_df, snapshot = load_cockpit_data()

st.title("Global Maritime & Air Supply Chain Port Congestion Cockpit")
st.caption(
    "DuckDB Warehouse & Tableau Benchmark LOD Parity (`EXCLUDE [Shipping_Mode] MEDIAN`, "
    "`FIXED [Destination_Country] P90`) + Interactive Freight Mode Rerouting Simulator"
)

# Sidebar Filters
st.sidebar.header("Corridor Scope Filters")
markets = sorted(fact_df["market"].unique().tolist())
selected_markets = st.sidebar.multiselect("Global Markets", markets, default=markets)

modes = ["Standard Class", "Second Class", "First Class", "Same Day"]
selected_modes = st.sidebar.multiselect("Shipping Modes", modes, default=modes)

filtered = fact_df[fact_df["market"].isin(selected_markets) & fact_df["shipping_mode"].isin(selected_modes)]
if filtered.empty:
    st.warning("No orders match the selected filters. Resetting to full global view.")
    filtered = fact_df

# KPI Header Strip
k1, k2, k3, k4, k5 = st.columns(5)
on_time_pct = (1.0 - filtered["late_delivery_risk"].mean()) * 100.0
late_pct = filtered["late_delivery_risk"].mean() * 100.0
avg_days = filtered["actual_shipping_days"].mean()
avg_customs = filtered["customs_clearance_days"].mean()

k1.metric("Filtered Freight Orders", f"{len(filtered):,}")
k2.metric("On-Time SLA %", f"{on_time_pct:.2f}%")
k3.metric("Late Delivery Rate", f"{late_pct:.2f}%")
k4.metric("Avg Actual Transit", f"{avg_days:.2f} days")
k5.metric("Avg Customs Dwell", f"{avg_customs:.2f} days")

tab_map, tab_lod, tab_sim, tab_matrix = st.tabs(
    [
        "1. Global Corridor Flow Map",
        "2. Tableau LOD Bottleneck Diagnostics",
        "3. Freight Mode Rerouting Simulator",
        "4. Market & Monthly Telemetry",
    ]
)

with tab_map:
    st.subheader("Origin Fulfillment Hubs -> Destination Country Ports")
    filtered_corr = corridor_df[corridor_df["market"].isin(selected_markets)]
    map_img = IMAGES_DIR / "01_global_corridor_congestion_map.png"
    if len(selected_markets) == len(markets) and map_img.exists():
        st.image(str(map_img), use_container_width=True)
    else:
        tmp_map = IMAGES_DIR / "_filtered_map_tmp.png"
        plot_global_corridor_map(filtered_corr if not filtered_corr.empty else corridor_df, tmp_map)
        st.image(str(tmp_map), use_container_width=True)

    st.markdown("#### Top Congested Freight Corridors")
    st.dataframe(
        filtered_corr.sort_values("late_rate", ascending=False)[
            [
                "corridor_id",
                "market",
                "order_count",
                "late_rate",
                "median_actual_days",
                "p90_actual_days",
                "avg_customs_days",
                "std_profit_p75_usd",
            ]
        ].head(15),
        use_container_width=True,
        hide_index=True,
    )

with tab_lod:
    st.subheader("Tableau Benchmark LOD Parity: Customs Bottlenecks vs. Mode Transit Delays")
    lod_img = IMAGES_DIR / "02_lod_mode_vs_customs_decomposition.png"
    if lod_img.exists():
        st.image(str(lod_img), use_container_width=True)

    filtered_lod = lod_df[lod_df["market"].isin(selected_markets) & lod_df["shipping_mode"].isin(selected_modes)]
    st.dataframe(
        filtered_lod[
            [
                "destination_country",
                "market",
                "shipping_mode",
                "order_count",
                "late_rate",
                "actual_median_days",
                "exclude_mode_median_days",
                "fixed_country_p90_days",
                "mode_transit_excess_days",
                "avg_customs_days",
                "bottleneck_driver",
            ]
        ],
        use_container_width=True,
        hide_index=True,
    )

with tab_sim:
    st.subheader("Interactive Freight Mode Rerouting Simulator (Standard Class High-Margin Pool)")
    c1, c2, c3, c4 = st.columns(4)
    target_mode = c1.selectbox("Reroute Target Mode", ["Second Class", "First Class"], index=0)
    corridor_thresh = c2.slider("Congested Corridor Late Threshold", 0.30, 0.75, 0.50, 0.05)
    margin_pct = c3.slider("Margin Percentile Cutoff", 0.50, 0.90, 0.75, 0.05)
    reroute_share = c4.slider("Share of Eligible Orders Rerouted", 0.10, 1.00, 1.00, 0.05)

    sim_res = simulate_freight_rerouting(
        orders_df=fact_df,
        target_mode=target_mode,
        corridor_late_threshold=corridor_thresh,
        margin_percentile=margin_pct,
        reroute_share=reroute_share,
    )

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Rerouted Orders", f"{sim_res['rerouted_orders']:,}")
    m2.metric("SLA Gain", f"+{sim_res['sla_gain_pp']:.2f} pp")
    m3.metric("Additional Freight Cost", f"${sim_res['additional_freight_cost_usd']:,.0f}")
    m4.metric("Churn Penalty Saved", f"${sim_res['churn_penalty_saved_usd']:,.0f}")
    m5.metric("Net Margin Impact", f"${sim_res['net_margin_impact_usd']:,.0f}")

    sim_img = IMAGES_DIR / "03_freight_rerouting_simulator_tradeoff.png"
    if sim_img.exists():
        st.image(str(sim_img), use_container_width=True)

    st.markdown("#### Scenario Sweep Matrix (`Second Class` vs. `First Class / Air`)")
    st.dataframe(grid_df, use_container_width=True, hide_index=True)

with tab_matrix:
    st.subheader("Market x Shipping Mode Late Rate Matrix & Monthly SLA Trend")
    matrix_img = IMAGES_DIR / "04_market_mode_sla_heatmap_and_trend.png"
    if matrix_img.exists():
        st.image(str(matrix_img), use_container_width=True)
