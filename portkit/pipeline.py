"""End-to-end pipeline orchestrator for Global Maritime & Air Port Congestion Cockpit."""

from __future__ import annotations

import json
from pathlib import Path

from portkit.charts import generate_all_charts
from portkit.config import (
    DATA_EXPORT_DIR,
    DATA_RAW_DIR,
    DUCKDB_PATH,
    IMAGES_DIR,
    N_ORDERS,
    SEED,
    SNAPSHOT_PATH,
    SQL_PATH,
)
from portkit.engine import build_warehouse, load_or_generate_orders
from portkit.simulate import run_rerouting_grid, simulate_freight_rerouting


def run_pipeline(
    raw_dir: Path = DATA_RAW_DIR,
    export_dir: Path = DATA_EXPORT_DIR,
    db_path: Path = DUCKDB_PATH,
    images_dir: Path = IMAGES_DIR,
    snapshot_path: Path = SNAPSHOT_PATH,
    n_orders: int = N_ORDERS,
    seed: int = SEED,
) -> dict:
    """Execute ingestion, DuckDB LOD warehouse build, rerouting simulator, charts, and snapshot."""
    orders_df, data_source = load_or_generate_orders(raw_dir=raw_dir, n_orders=n_orders, seed=seed)
    tables = build_warehouse(
        orders_df=orders_df,
        sql_path=SQL_PATH,
        db_path=db_path,
        export_dir=export_dir,
        write_exports=True,
    )

    fact_df = tables["fact_orders"]
    lod_df = tables["country_mode_lod"]
    corridor_df = tables["corridor_summary"]
    monthly_df = tables["monthly_trend"]

    sim_grid_df = run_rerouting_grid(fact_df)
    export_dir.mkdir(parents=True, exist_ok=True)
    sim_grid_df.to_csv(export_dir / "rerouting_simulation_grid.csv", index=False)

    sec_full = simulate_freight_rerouting(fact_df, target_mode="Second Class", reroute_share=1.0)
    air_full = simulate_freight_rerouting(fact_df, target_mode="First Class", reroute_share=1.0)

    chart_paths = generate_all_charts(
        fact_df=fact_df,
        corridor_df=corridor_df,
        lod_df=lod_df,
        monthly_df=monthly_df,
        sim_grid_df=sim_grid_df,
        images_dir=images_dir,
    )

    # Top congested destination countries by FIXED P90
    country_summary = (
        lod_df.groupby(["destination_country", "market"], as_index=False)
        .agg(
            exclude_mode_median_days=("exclude_mode_median_days", "first"),
            fixed_country_p90_days=("fixed_country_p90_days", "first"),
            avg_customs_days=("avg_customs_days", "mean"),
            country_late_rate=("late_rate", "mean"),
        )
        .sort_values("fixed_country_p90_days", ascending=False)
    )

    top_customs_country = country_summary.iloc[0]
    std_excess_max = lod_df[lod_df["shipping_mode"] == "Standard Class"].sort_values(
        "mode_transit_excess_days", ascending=False
    ).iloc[0]

    snapshot = {
        "project": "Global Maritime & Air Supply Chain Port Congestion Cockpit",
        "data_source": data_source,
        "seed": seed,
        "total_orders": int(len(fact_df)),
        "total_sales_usd": round(float(fact_df["order_sales"].sum()), 2),
        "total_profit_usd": round(float(fact_df["order_profit"].sum()), 2),
        "global_late_rate_pct": round(float(fact_df["late_delivery_risk"].mean() * 100.0), 2),
        "global_on_time_sla_pct": round(float((1.0 - fact_df["late_delivery_risk"].mean()) * 100.0), 2),
        "avg_actual_shipping_days": round(float(fact_df["actual_shipping_days"].mean()), 2),
        "avg_customs_clearance_days": round(float(fact_df["customs_clearance_days"].mean()), 2),
        "distinct_corridors": int(corridor_df["corridor_id"].nunique()),
        "distinct_destination_countries": int(country_summary["destination_country"].nunique()),
        "lod_highlights": {
            "highest_p90_country": str(top_customs_country["destination_country"]),
            "highest_p90_days": round(float(top_customs_country["fixed_country_p90_days"]), 2),
            "highest_p90_exclude_mode_median_days": round(float(top_customs_country["exclude_mode_median_days"]), 2),
            "highest_mode_excess_country": str(std_excess_max["destination_country"]),
            "highest_mode_excess_days": round(float(std_excess_max["mode_transit_excess_days"]), 2),
        },
        "reroute_second_class_100pct": sec_full,
        "reroute_first_class_air_100pct": air_full,
        "charts_generated": [p.name for p in chart_paths],
    }

    snapshot_path.parent.mkdir(parents=True, exist_ok=True)
    snapshot_path.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
    return snapshot


if __name__ == "__main__":
    result = run_pipeline()
    print(json.dumps(result, indent=2))
