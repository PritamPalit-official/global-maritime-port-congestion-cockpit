"""Freight Mode Rerouting Simulator: Margin vs. SLA trade-off on congested corridors."""

from __future__ import annotations

import numpy as np
import pandas as pd

from portkit.config import (
    AIR_CUSTOMS_SPEEDUP_FACTOR,
    CHURN_PENALTY_BASE_USD,
    CHURN_PENALTY_SALES_PCT,
    MODE_SPECS,
    SECOND_CLASS_CUSTOMS_FACTOR,
)


def simulate_freight_rerouting(
    orders_df: pd.DataFrame,
    target_mode: str = "Second Class",
    corridor_late_threshold: float = 0.50,
    margin_percentile: float = 0.75,
    reroute_share: float = 1.0,
    churn_multiplier: float = 1.0,
) -> dict[str, float | int | str]:
    """
    Simulate shifting late-prone, high-margin Standard Class orders (Margin >= P75 on congested
    corridors) onto Second Class or First Class (Air Freight).

    Returns exact SLA Gain (pp), Additional Freight Cost, Churn Penalty Saved, and Net Margin Impact.
    """
    if target_mode not in {"Second Class", "First Class"}:
        raise ValueError(f"Unsupported target_mode={target_mode!r}; choose 'Second Class' or 'First Class'.")
    if not 0.0 <= reroute_share <= 1.0:
        raise ValueError("reroute_share must be between 0.0 and 1.0.")
    if not 0.0 <= margin_percentile <= 1.0:
        raise ValueError("margin_percentile must be between 0.0 and 1.0.")

    df = orders_df
    total_orders = len(df)
    baseline_late_mask = df["late_delivery_risk"].to_numpy(dtype=int) == 1
    baseline_on_time_pct = float((1.0 - baseline_late_mask.mean()) * 100.0)

    # Identify congested corridors based on Standard Class late rate (or overall corridor late rate)
    corridor_late = df.groupby("corridor_id")["late_delivery_risk"].transform("mean").to_numpy()
    is_std = (df["shipping_mode"].to_numpy() == "Standard Class")
    is_congested = corridor_late >= corridor_late_threshold

    # Compute P75 profit threshold within Standard Class orders on congested corridors
    congested_std_mask = is_std & is_congested
    if congested_std_mask.sum() == 0:
        return {
            "target_mode": target_mode,
            "corridor_late_threshold": corridor_late_threshold,
            "margin_percentile": margin_percentile,
            "reroute_share": reroute_share,
            "eligible_orders": 0,
            "rerouted_orders": 0,
            "margin_p75_cutoff_usd": 0.0,
            "baseline_sla_on_time_pct": round(baseline_on_time_pct, 4),
            "simulated_sla_on_time_pct": round(baseline_on_time_pct, 4),
            "sla_gain_pp": 0.0,
            "additional_freight_cost_usd": 0.0,
            "churn_penalty_saved_usd": 0.0,
            "net_margin_impact_usd": 0.0,
            "roi_ratio": 0.0,
            "late_orders_cured": 0,
        }

    profits = df["order_profit"].to_numpy(dtype=float)
    p75_cutoff = float(np.quantile(profits[congested_std_mask], margin_percentile))

    # Eligible orders: Standard Class on congested corridors with Profit >= P75
    eligible_mask = congested_std_mask & (profits >= p75_cutoff)
    eligible_idx = np.flatnonzero(eligible_mask)
    eligible_count = len(eligible_idx)

    # Deterministic selection of top-profit / highest-slip orders up to reroute_share
    n_reroute = int(round(eligible_count * reroute_share))
    if n_reroute == 0:
        return {
            "target_mode": target_mode,
            "corridor_late_threshold": corridor_late_threshold,
            "margin_percentile": margin_percentile,
            "reroute_share": reroute_share,
            "eligible_orders": eligible_count,
            "rerouted_orders": 0,
            "margin_p75_cutoff_usd": round(p75_cutoff, 2),
            "baseline_sla_on_time_pct": round(baseline_on_time_pct, 4),
            "simulated_sla_on_time_pct": round(baseline_on_time_pct, 4),
            "sla_gain_pp": 0.0,
            "additional_freight_cost_usd": 0.0,
            "churn_penalty_saved_usd": 0.0,
            "net_margin_impact_usd": 0.0,
            "roi_ratio": 0.0,
            "late_orders_cured": 0,
        }

    # Rank eligible orders by profit descending (stable tie-break by order_id)
    order_scores = profits[eligible_idx]
    rank_order = np.argsort(-order_scores, kind="mergesort")
    chosen_idx = eligible_idx[rank_order[:n_reroute]]

    # Physics of rerouting:
    # Standard Class transit shrinks proportionally to target mode base transit ratio;
    # Customs dwell shrinks modestly for Second Class (6%) or Air First Class (22%).
    std_base = MODE_SPECS["Standard Class"]["base_transit_days"]
    tgt_spec = MODE_SPECS[target_mode]
    transit_scale = tgt_spec["base_transit_days"] / std_base
    customs_scale = SECOND_CLASS_CUSTOMS_FACTOR if target_mode == "Second Class" else AIR_CUSTOMS_SPEEDUP_FACTOR

    old_transit = df["transit_days"].to_numpy(dtype=float)[chosen_idx]
    old_customs = df["customs_clearance_days"].to_numpy(dtype=float)[chosen_idx]
    old_sched = df["scheduled_shipping_days"].to_numpy(dtype=float)[chosen_idx]
    old_late = baseline_late_mask[chosen_idx]

    # When rerouted, order is evaluated against original customer promised Standard Class SLA (old_sched)
    # so upgrading mode directly cures transit-driven lateness while respecting customs bottlenecks.
    new_transit = old_transit * transit_scale
    new_customs = old_customs * customs_scale
    new_actual = new_transit + new_customs
    new_late = new_actual > old_sched

    # Count cured late orders
    cured_mask = old_late & (~new_late)
    late_orders_cured = int(cured_mask.sum())

    # Updated global SLA
    total_late_after = int(baseline_late_mask.sum()) - late_orders_cured
    simulated_on_time_pct = float((1.0 - (total_late_after / total_orders)) * 100.0)
    sla_gain_pp = simulated_on_time_pct - baseline_on_time_pct

    # Economics: Additional Freight Cost vs Churn Penalty Saved on cured high-margin orders
    chosen_sales = df["order_sales"].to_numpy(dtype=float)[chosen_idx]
    old_freight = df["freight_cost_usd"].to_numpy(dtype=float)[chosen_idx]
    new_freight = tgt_spec["fixed_freight_usd"] + chosen_sales * tgt_spec["freight_cost_rate"]
    additional_freight_cost = float(np.sum(np.maximum(new_freight - old_freight, 0.0)))

    # Expected churn / SLA penalty saved per cured high-margin late order
    per_order_churn_penalty = (CHURN_PENALTY_BASE_USD + chosen_sales * CHURN_PENALTY_SALES_PCT) * churn_multiplier
    churn_penalty_saved = float(np.sum(per_order_churn_penalty * cured_mask.astype(float)))
    net_margin_impact = churn_penalty_saved - additional_freight_cost
    roi_ratio = (churn_penalty_saved / additional_freight_cost) if additional_freight_cost > 0 else 0.0

    return {
        "target_mode": target_mode,
        "corridor_late_threshold": round(corridor_late_threshold, 3),
        "margin_percentile": round(margin_percentile, 3),
        "reroute_share": round(reroute_share, 3),
        "eligible_orders": eligible_count,
        "rerouted_orders": n_reroute,
        "margin_p75_cutoff_usd": round(p75_cutoff, 2),
        "baseline_sla_on_time_pct": round(baseline_on_time_pct, 4),
        "simulated_sla_on_time_pct": round(simulated_on_time_pct, 4),
        "sla_gain_pp": round(sla_gain_pp, 4),
        "additional_freight_cost_usd": round(additional_freight_cost, 2),
        "churn_penalty_saved_usd": round(churn_penalty_saved, 2),
        "net_margin_impact_usd": round(net_margin_impact, 2),
        "roi_ratio": round(roi_ratio, 4),
        "late_orders_cured": late_orders_cured,
    }


def run_rerouting_grid(orders_df: pd.DataFrame) -> pd.DataFrame:
    """Evaluate a structured grid of rerouting scenarios across Second Class & First Class (Air)."""
    rows = []
    for target_mode in ("Second Class", "First Class"):
        for share in (0.25, 0.50, 0.75, 1.00):
            rows.append(
                simulate_freight_rerouting(
                    orders_df=orders_df,
                    target_mode=target_mode,
                    corridor_late_threshold=0.50,
                    margin_percentile=0.75,
                    reroute_share=share,
                )
            )
    return pd.DataFrame(rows)
