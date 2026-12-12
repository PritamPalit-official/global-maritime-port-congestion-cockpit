"""Data ingestion, deterministic synthetic DataCo generator, and DuckDB warehouse builder."""

from __future__ import annotations

from pathlib import Path
import duckdb
import numpy as np
import pandas as pd

from portkit.config import (
    CATEGORIES,
    CATEGORY_WEIGHTS,
    DATA_EXPORT_DIR,
    DATA_RAW_DIR,
    DESTINATION_PORTS,
    DUCKDB_PATH,
    MODE_SPECS,
    MODE_WEIGHTS,
    N_ORDERS,
    ORIGIN_HUBS,
    RAW_DATASET_FILENAME,
    SEED,
    SQL_PATH,
)


def _normalize_weights(items: list[dict], key: str = "weight") -> np.ndarray:
    arr = np.array([item[key] for item in items], dtype=float)
    return arr / arr.sum()


def generate_dataco_freight_orders(n_orders: int = N_ORDERS, seed: int = SEED) -> pd.DataFrame:
    """Deterministically generate 180,000 international freight orders matching DataCo schema."""
    rng = np.random.default_rng(seed)

    # Date span: 2023-01-01 to 2024-12-31 (731 days)
    start_ts = np.datetime64("2023-01-01")
    day_offsets = rng.integers(0, 731, size=n_orders)
    order_dates = start_ts + day_offsets.astype("timedelta64[D]")
    months = pd.DatetimeIndex(order_dates).month.to_numpy()

    # Seasonal peak multiplier (Q4 Peak Oct-Dec & Feb Lunar New Year congestion)
    seasonal_mult = np.where(
        np.isin(months, [10, 11, 12]),
        1.18,
        np.where(months == 2, 1.12, np.where(np.isin(months, [6, 7]), 0.94, 1.00)),
    )

    # Sample Origin Hubs
    hub_probs = _normalize_weights(ORIGIN_HUBS)
    hub_idx = rng.choice(len(ORIGIN_HUBS), size=n_orders, p=hub_probs)
    hub_names = np.array([h["origin_hub"] for h in ORIGIN_HUBS])[hub_idx]
    hub_countries = np.array([h["origin_country"] for h in ORIGIN_HUBS])[hub_idx]
    hub_regions = np.array([h["origin_region"] for h in ORIGIN_HUBS])[hub_idx]
    origin_lats = np.array([h["origin_lat"] for h in ORIGIN_HUBS])[hub_idx]
    origin_lons = np.array([h["origin_lon"] for h in ORIGIN_HUBS])[hub_idx]
    hub_congestion = np.array([h["hub_congestion_factor"] for h in ORIGIN_HUBS])[hub_idx]

    # Sample Destination Ports
    port_probs = _normalize_weights(DESTINATION_PORTS)
    port_idx = rng.choice(len(DESTINATION_PORTS), size=n_orders, p=port_probs)
    dest_ports = np.array([p["destination_port"] for p in DESTINATION_PORTS])[port_idx]
    dest_countries = np.array([p["destination_country"] for p in DESTINATION_PORTS])[port_idx]
    markets = np.array([p["market"] for p in DESTINATION_PORTS])[port_idx]
    dest_lats = np.array([p["dest_lat"] for p in DESTINATION_PORTS])[port_idx]
    dest_lons = np.array([p["dest_lon"] for p in DESTINATION_PORTS])[port_idx]
    customs_means = np.array([p["customs_mean"] for p in DESTINATION_PORTS])[port_idx]
    customs_sigmas = np.array([p["customs_sigma"] for p in DESTINATION_PORTS])[port_idx]
    std_penalties = np.array([p["std_transit_penalty"] for p in DESTINATION_PORTS])[port_idx]

    # Sample Shipping Modes
    modes = list(MODE_SPECS.keys())
    mode_probs = np.array(MODE_WEIGHTS, dtype=float)
    mode_probs /= mode_probs.sum()
    mode_idx = rng.choice(len(modes), size=n_orders, p=mode_probs)
    shipping_modes = np.array(modes)[mode_idx]
    freight_tiers = np.array([MODE_SPECS[m]["freight_tier"] for m in modes])[mode_idx]
    scheduled_days = np.array([MODE_SPECS[m]["scheduled_days"] for m in modes])[mode_idx]
    base_transits = np.array([MODE_SPECS[m]["base_transit_days"] for m in modes])[mode_idx]
    transit_sigmas = np.array([MODE_SPECS[m]["transit_sigma"] for m in modes])[mode_idx]
    freight_rates = np.array([MODE_SPECS[m]["freight_cost_rate"] for m in modes])[mode_idx]
    fixed_freights = np.array([MODE_SPECS[m]["fixed_freight_usd"] for m in modes])[mode_idx]

    # Mode-specific transit delay (Standard Class carries full std_transit_penalty; Second Class 35%; Air negligible)
    mode_penalty_mult = np.where(
        shipping_modes == "Standard Class",
        1.00,
        np.where(shipping_modes == "Second Class", 0.35, 0.08),
    )

    transit_noise = rng.normal(0.0, transit_sigmas)
    transit_days = np.clip(
        (base_transits * hub_congestion * seasonal_mult) + (std_penalties * mode_penalty_mult) + transit_noise,
        0.35,
        14.0,
    )

    # Customs clearance delay affects all modes at the destination port (Air slightly faster clearance)
    air_clearance_mult = np.where(np.isin(shipping_modes, ["First Class", "Same Day"]), 0.78, 1.00)
    customs_noise = rng.normal(0.0, customs_sigmas)
    customs_days = np.clip((customs_means * seasonal_mult * air_clearance_mult) + customs_noise, 0.15, 9.0)

    actual_days = np.round(transit_days + customs_days, 2)
    transit_days = np.round(transit_days, 2)
    customs_days = np.round(customs_days, 2)

    late_risk = (actual_days > scheduled_days).astype(int)
    delivery_status = np.where(
        late_risk == 1,
        "Late delivery",
        np.where(actual_days < (scheduled_days - 0.5), "Advance shipping", "Shipping on time"),
    )

    # Sample Product Categories, Sales, Profit Margin, Freight Cost
    cat_probs = np.array(CATEGORY_WEIGHTS, dtype=float)
    cat_probs /= cat_probs.sum()
    cat_idx = rng.choice(len(CATEGORIES), size=n_orders, p=cat_probs)
    cat_names = np.array([c[0] for c in CATEGORIES])[cat_idx]
    cat_sales_mean = np.array([c[1] for c in CATEGORIES])[cat_idx]
    cat_margin_mean = np.array([c[2] for c in CATEGORIES])[cat_idx]

    # Log-normal order sales for realistic heavy-tailed high-margin enterprise orders
    sales_mult = rng.lognormal(mean=0.0, sigma=0.52, size=n_orders)
    order_sales = np.round(np.clip(cat_sales_mean * sales_mult, 45.0, 6500.0), 2)
    margin_noise = rng.normal(0.0, 0.055, size=n_orders)
    order_margin = np.round(np.clip(cat_margin_mean + margin_noise, 0.02, 0.48), 4)
    order_profit = np.round(order_sales * order_margin, 2)
    freight_cost = np.round(fixed_freights + order_sales * freight_rates, 2)

    corridor_ids = np.char.add(np.char.add(hub_names.astype(str), " -> "), dest_ports.astype(str))
    order_ids = np.arange(100001, 100001 + n_orders, dtype=np.int64)

    df = pd.DataFrame(
        {
            "order_id": order_ids,
            "order_date": pd.to_datetime(order_dates).strftime("%Y-%m-%d"),
            "market": markets,
            "origin_hub": hub_names,
            "origin_country": hub_countries,
            "origin_region": hub_regions,
            "origin_lat": origin_lats,
            "origin_lon": origin_lons,
            "destination_port": dest_ports,
            "destination_country": dest_countries,
            "dest_lat": dest_lats,
            "dest_lon": dest_lons,
            "corridor_id": corridor_ids,
            "shipping_mode": shipping_modes,
            "freight_tier": freight_tiers,
            "category": cat_names,
            "scheduled_shipping_days": scheduled_days,
            "transit_days": transit_days,
            "customs_clearance_days": customs_days,
            "actual_shipping_days": actual_days,
            "late_delivery_risk": late_risk,
            "delivery_status": delivery_status,
            "order_sales": order_sales,
            "order_profit_margin": order_margin,
            "order_profit": order_profit,
            "freight_cost_usd": freight_cost,
        }
    )
    return df


def _load_raw_dataco_csv(csv_path: Path) -> pd.DataFrame:
    """Adapt Kaggle DataCoSupplyChainDataset.csv into the standardized port corridor schema."""
    raw = pd.read_csv(csv_path, encoding="latin-1")
    rng = np.random.default_rng(SEED)
    n = len(raw)

    # Map core DataCo columns cleanly
    hub_probs = _normalize_weights(ORIGIN_HUBS)
    hub_idx = rng.choice(len(ORIGIN_HUBS), size=n, p=hub_probs)
    port_by_market = {}
    for p in DESTINATION_PORTS:
        port_by_market.setdefault(p["market"], []).append(p)

    markets_raw = raw.get("Market", pd.Series(["APAC"] * n)).astype(str).tolist()
    dest_ports, dest_lats, dest_lons = [], [], []
    for m in markets_raw:
        pool = port_by_market.get(m, DESTINATION_PORTS)
        choice = pool[int(rng.integers(0, len(pool)))]
        dest_ports.append(choice["destination_port"])
        dest_lats.append(choice["dest_lat"])
        dest_lons.append(choice["dest_lon"])

    hub_names = np.array([h["origin_hub"] for h in ORIGIN_HUBS])[hub_idx]
    hub_countries = np.array([h["origin_country"] for h in ORIGIN_HUBS])[hub_idx]
    hub_regions = np.array([h["origin_region"] for h in ORIGIN_HUBS])[hub_idx]
    origin_lats = np.array([h["origin_lat"] for h in ORIGIN_HUBS])[hub_idx]
    origin_lons = np.array([h["origin_lon"] for h in ORIGIN_HUBS])[hub_idx]

    actual_days = pd.to_numeric(raw["Days for shipping (real)"], errors="coerce").fillna(4.0).to_numpy()
    sched_days = pd.to_numeric(raw["Days for shipment (scheduled)"], errors="coerce").fillna(4.0).to_numpy()
    shipping_mode = raw["Shipping Mode"].astype(str).to_numpy()
    customs_days = np.round(np.clip(actual_days * 0.28, 0.2, 5.0), 2)
    transit_days = np.round(np.clip(actual_days - customs_days, 0.2, 14.0), 2)
    sales = pd.to_numeric(raw["Sales"], errors="coerce").fillna(250.0).to_numpy()
    profit = pd.to_numeric(raw["Order Profit Per Order"], errors="coerce").fillna(35.0).to_numpy()
    margin = np.round(np.where(sales > 0, profit / sales, 0.12), 4)

    df = pd.DataFrame(
        {
            "order_id": pd.to_numeric(raw["Order Id"], errors="coerce").fillna(0).astype(np.int64),
            "order_date": pd.to_datetime(raw["order date (DateOrders)"], errors="coerce").dt.strftime("%Y-%m-%d"),
            "market": markets_raw,
            "origin_hub": hub_names,
            "origin_country": hub_countries,
            "origin_region": hub_regions,
            "origin_lat": origin_lats,
            "origin_lon": origin_lons,
            "destination_port": dest_ports,
            "destination_country": raw["Order Country"].astype(str),
            "dest_lat": dest_lats,
            "dest_lon": dest_lons,
            "corridor_id": [f"{h} -> {p}" for h, p in zip(hub_names, dest_ports)],
            "shipping_mode": shipping_mode,
            "freight_tier": [MODE_SPECS.get(m, MODE_SPECS["Standard Class"])["freight_tier"] for m in shipping_mode],
            "category": raw.get("Category Name", pd.Series(["General Cargo"] * n)).astype(str),
            "scheduled_shipping_days": sched_days,
            "transit_days": transit_days,
            "customs_clearance_days": customs_days,
            "actual_shipping_days": actual_days,
            "late_delivery_risk": pd.to_numeric(raw["Late_delivery_risk"], errors="coerce").fillna(0).astype(int),
            "delivery_status": raw.get("Delivery Status", pd.Series(["Late delivery"] * n)).astype(str),
            "order_sales": np.round(sales, 2),
            "order_profit_margin": margin,
            "order_profit": np.round(profit, 2),
            "freight_cost_usd": np.round(
                [MODE_SPECS.get(m, MODE_SPECS["Standard Class"])["fixed_freight_usd"] + s * MODE_SPECS.get(m, MODE_SPECS["Standard Class"])["freight_cost_rate"] for m, s in zip(shipping_mode, sales)],
                2,
            ),
        }
    )
    return df


def load_or_generate_orders(
    raw_dir: Path = DATA_RAW_DIR,
    n_orders: int = N_ORDERS,
    seed: int = SEED,
) -> tuple[pd.DataFrame, str]:
    """Load Kaggle DataCoSupplyChainDataset.csv if present, else generate 180,000 orders."""
    raw_path = raw_dir / RAW_DATASET_FILENAME
    if raw_path.exists():
        return _load_raw_dataco_csv(raw_path), "kaggle_raw_csv"
    return generate_dataco_freight_orders(n_orders=n_orders, seed=seed), "synthetic_dataco_seed42"


def build_warehouse(
    orders_df: pd.DataFrame,
    sql_path: Path = SQL_PATH,
    db_path: Path = DUCKDB_PATH,
    export_dir: Path = DATA_EXPORT_DIR,
    write_exports: bool = True,
) -> dict[str, pd.DataFrame]:
    """Run DuckDB SQL corridor & LOD views and export Tableau-ready CSV datasets."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    export_dir.mkdir(parents=True, exist_ok=True)

    if db_path.exists():
        db_path.unlink()

    sql_text = sql_path.read_text(encoding="utf-8")
    con = duckdb.connect(str(db_path))
    try:
        con.register("raw_orders", orders_df)
        con.execute(sql_text)

        fact_df = con.execute("SELECT * FROM fact_supply_orders").fetchdf()
        lod_df = con.execute(
            "SELECT * FROM vw_lod_country_mode_benchmark ORDER BY fixed_country_p90_days DESC, shipping_mode"
        ).fetchdf()
        corridor_df = con.execute(
            "SELECT * FROM vw_corridor_flow_summary ORDER BY order_count DESC"
        ).fetchdf()
        monthly_df = con.execute(
            "SELECT * FROM vw_market_monthly_trend ORDER BY order_month, market, shipping_mode"
        ).fetchdf()
    finally:
        con.close()

    if write_exports:
        fact_df.to_csv(export_dir / "fact_supply_orders_clean.csv", index=False)
        lod_df.to_csv(export_dir / "country_mode_lod_benchmark.csv", index=False)
        corridor_df.to_csv(export_dir / "corridor_flow_summary.csv", index=False)
        monthly_df.to_csv(export_dir / "market_monthly_trend.csv", index=False)

    return {
        "fact_orders": fact_df,
        "country_mode_lod": lod_df,
        "corridor_summary": corridor_df,
        "monthly_trend": monthly_df,
    }
