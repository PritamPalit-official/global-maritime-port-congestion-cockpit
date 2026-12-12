"""Pytest verification suite for Global Maritime & Air Port Congestion Cockpit."""

from __future__ import annotations

import json
from pathlib import Path
import numpy as np
import pandas as pd
import pytest

from portkit.config import MARKETS, N_ORDERS, SEED, SHIPPING_MODES
from portkit.engine import build_warehouse, load_or_generate_orders
from portkit.pipeline import run_pipeline
from portkit.simulate import run_rerouting_grid, simulate_freight_rerouting


@pytest.fixture(scope="module")
def sample_warehouse(tmp_path_factory):
    """Build a deterministic 20,000-order warehouse in a temp dir for fast unit verification."""
    tmp_dir = tmp_path_factory.mktemp("port_unit")
    orders_df, source = load_or_generate_orders(raw_dir=tmp_dir, n_orders=20_000, seed=SEED)
    tables = build_warehouse(
        orders_df=orders_df,
        db_path=tmp_dir / "test_port.duckdb",
        export_dir=tmp_dir / "export",
        write_exports=True,
    )
    return orders_df, source, tables


def test_deterministic_generation_and_schema(sample_warehouse):
    orders_df, source, _ = sample_warehouse
    assert source == "synthetic_dataco_seed42"
    assert len(orders_df) == 20_000
    assert set(orders_df["market"].unique()) == set(MARKETS)
    assert set(orders_df["shipping_mode"].unique()) == set(SHIPPING_MODES)

    # Coordinate sanity for Tableau MAKEPOINT / MAKELINE
    assert orders_df["origin_lat"].between(-90, 90).all()
    assert orders_df["origin_lon"].between(-180, 180).all()
    assert orders_df["dest_lat"].between(-90, 90).all()
    assert orders_df["dest_lon"].between(-180, 180).all()

    # Determinism check
    orders_again, _ = load_or_generate_orders(raw_dir=Path("/nonexistent"), n_orders=20_000, seed=SEED)
    pd.testing.assert_frame_equal(orders_df, orders_again)


def test_tableau_lod_sql_parity(sample_warehouse):
    """Verify DuckDB SQL replicates Tableau EXCLUDE [Shipping_Mode] MEDIAN and FIXED [Country] P90."""
    orders_df, _, tables = sample_warehouse
    lod_df = tables["country_mode_lod"]

    # Reference pandas computation of Tableau LODs
    ref_country = (
        orders_df.groupby("destination_country")["actual_shipping_days"]
        .agg(
            ref_exclude_median="median",
            ref_fixed_p90=lambda s: float(np.quantile(s.to_numpy(), 0.90)),
        )
        .reset_index()
    )

    merged = lod_df.merge(ref_country, on="destination_country", how="left")
    assert np.allclose(merged["exclude_mode_median_days"], merged["ref_exclude_median"], atol=1e-3)
    assert np.allclose(merged["fixed_country_p90_days"], merged["ref_fixed_p90"], atol=1e-3)

    # Mode transit excess = actual_median_days - exclude_mode_median_days
    calc_excess = merged["actual_median_days"] - merged["exclude_mode_median_days"]
    assert np.allclose(merged["mode_transit_excess_days"], calc_excess, atol=1e-3)

    # Standard Class must exhibit positive transit excess relative to First Class on average
    std_excess = lod_df[lod_df["shipping_mode"] == "Standard Class"]["mode_transit_excess_days"].mean()
    air_excess = lod_df[lod_df["shipping_mode"] == "First Class"]["mode_transit_excess_days"].mean()
    assert std_excess > air_excess


def test_freight_rerouting_simulator_invariants(sample_warehouse):
    orders_df, _, _ = sample_warehouse
    sec_50 = simulate_freight_rerouting(orders_df, target_mode="Second Class", reroute_share=0.50)
    sec_100 = simulate_freight_rerouting(orders_df, target_mode="Second Class", reroute_share=1.00)
    air_100 = simulate_freight_rerouting(orders_df, target_mode="First Class", reroute_share=1.00)

    assert sec_100["eligible_orders"] > 0
    assert sec_100["rerouted_orders"] == sec_100["eligible_orders"]
    assert sec_50["rerouted_orders"] < sec_100["rerouted_orders"]

    # Monotonicity & Accounting Identity: Net Margin Impact == Churn Penalty Saved - Additional Freight Cost
    for res in (sec_50, sec_100, air_100):
        assert res["sla_gain_pp"] > 0.0
        assert res["additional_freight_cost_usd"] > 0.0
        assert res["churn_penalty_saved_usd"] > 0.0
        assert res["net_margin_impact_usd"] == pytest.approx(
            res["churn_penalty_saved_usd"] - res["additional_freight_cost_usd"], abs=0.05
        )

    assert sec_100["sla_gain_pp"] >= sec_50["sla_gain_pp"]
    # First Class (Air) delivers >= SLA gain than Second Class at higher freight cost
    assert air_100["sla_gain_pp"] >= sec_100["sla_gain_pp"]
    assert air_100["additional_freight_cost_usd"] > sec_100["additional_freight_cost_usd"]

    grid = run_rerouting_grid(orders_df)
    assert len(grid) == 8
    assert set(grid["target_mode"].unique()) == {"Second Class", "First Class"}


def test_full_pipeline_end_to_end(tmp_path):
    """Verify full 180,000-order pipeline execution, exports, snapshot JSON, and PNG charts."""
    export_dir = tmp_path / "export"
    images_dir = tmp_path / "images"
    snapshot_path = tmp_path / "readout_snapshot.json"
    db_path = tmp_path / "port_full.duckdb"

    snap = run_pipeline(
        raw_dir=tmp_path / "raw_empty",
        export_dir=export_dir,
        db_path=db_path,
        images_dir=images_dir,
        snapshot_path=snapshot_path,
        n_orders=N_ORDERS,
        seed=SEED,
    )

    assert snap["total_orders"] == 180_000
    assert snapshot_path.exists()
    loaded_snap = json.loads(snapshot_path.read_text(encoding="utf-8"))
    assert loaded_snap["total_orders"] == 180_000
    assert loaded_snap["reroute_second_class_100pct"]["eligible_orders"] > 0

    expected_exports = [
        "fact_supply_orders_clean.csv",
        "country_mode_lod_benchmark.csv",
        "corridor_flow_summary.csv",
        "market_monthly_trend.csv",
        "rerouting_simulation_grid.csv",
    ]
    for fname in expected_exports:
        fpath = export_dir / fname
        assert fpath.exists(), f"Missing export: {fname}"
        assert fpath.stat().st_size > 0

    for chart_name in snap["charts_generated"]:
        cpath = images_dir / chart_name
        assert cpath.exists(), f"Missing chart: {chart_name}"
        assert cpath.stat().st_size > 10_000
