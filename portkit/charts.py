"""Publication-grade charts for Global Maritime & Air Port Congestion Cockpit."""

from __future__ import annotations

from pathlib import Path
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np
import pandas as pd
import seaborn as sns


def _configure_style() -> None:
    plt.rcParams.update(
        {
            "text.parse_math": False,
            "font.family": "DejaVu Sans",
            "axes.edgecolor": "#CBD5E1",
            "axes.linewidth": 0.8,
            "axes.grid": True,
            "grid.color": "#E2E8F0",
            "grid.linestyle": "--",
            "grid.linewidth": 0.6,
            "figure.facecolor": "#FFFFFF",
            "axes.facecolor": "#F8FAFC",
        }
    )


def _draw_bezier_arc(
    ax: plt.Axes,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    color: str,
    lw: float,
    alpha: float,
) -> None:
    t = np.linspace(0, 1, 40)
    mx = 0.5 * (x0 + x1)
    dist = np.hypot(x1 - x0, y1 - y0)
    my = 0.5 * (y0 + y1) + min(18.0, 0.16 * dist)
    xs = (1 - t) ** 2 * x0 + 2 * (1 - t) * t * mx + t**2 * x1
    ys = (1 - t) ** 2 * y0 + 2 * (1 - t) * t * my + t**2 * y1
    ax.plot(xs, ys, color=color, linewidth=lw, alpha=alpha, zorder=2)


def plot_global_corridor_map(corridor_df: pd.DataFrame, out_path: Path) -> None:
    """Plot global origin-hub to destination-port flow corridors colored by late delivery risk."""
    _configure_style()
    fig, ax = plt.subplots(figsize=(14.5, 7.6), dpi=180)
    ax.set_facecolor("#EFF6FF")

    # Simplified continent bounding reference patches for clean geospatial context
    continents = [
        # North America
        [(-132, 55), (-58, 52), (-78, 25), (-105, 16), (-125, 32)],
        # South America
        [(-80, 12), (-35, -5), (-52, -38), (-73, -45), (-81, -5)],
        # Europe
        [(-10, 36), (32, 36), (40, 62), (-8, 60)],
        # Africa
        [(-17, 15), (12, 35), (48, 12), (32, -34), (14, -33), (-15, 10)],
        # Asia + India + SE Asia
        [(35, 38), (142, 55), (138, 22), (105, 1), (75, 8), (55, 22)],
        # Australia
        [(114, -22), (153, -24), (149, -38), (116, -34)],
    ]
    for poly in continents:
        patch = mpatches.Polygon(poly, closed=True, facecolor="#E2E8F0", edgecolor="#CBD5E1", linewidth=0.9, zorder=1)
        ax.add_patch(patch)

    top_corridors = corridor_df.sort_values("order_count", ascending=False).head(36).copy()
    cmap = plt.cm.RdYlGn_r
    norm = plt.Normalize(vmin=0.35, vmax=0.78)

    for _, row in top_corridors.iterrows():
        c = cmap(norm(row["late_rate"]))
        lw = 0.8 + 2.8 * (row["order_count"] / top_corridors["order_count"].max())
        _draw_bezier_arc(
            ax,
            float(row["origin_lon"]),
            float(row["origin_lat"]),
            float(row["dest_lon"]),
            float(row["dest_lat"]),
            color=c,
            lw=lw,
            alpha=0.58,
        )

    # Aggregate Origin Hubs & Destination Ports
    hubs = (
        corridor_df.groupby(["origin_hub", "origin_lat", "origin_lon"], as_index=False)["order_count"]
        .sum()
    )
    ports = (
        corridor_df.groupby(["destination_port", "destination_country", "dest_lat", "dest_lon"], as_index=False)
        .agg(order_count=("order_count", "sum"), late_rate=("late_rate", "mean"), p90=("p90_actual_days", "mean"))
    )

    ax.scatter(
        hubs["origin_lon"],
        hubs["origin_lat"],
        s=110,
        marker="D",
        color="#0F172A",
        edgecolor="#FFFFFF",
        linewidth=1.1,
        zorder=4,
        label="Origin Fulfillment Hub (n=7)",
    )
    sc = ax.scatter(
        ports["dest_lon"],
        ports["dest_lat"],
        s=65 + 220 * (ports["order_count"] / ports["order_count"].max()),
        c=ports["late_rate"],
        cmap=cmap,
        norm=norm,
        edgecolor="#0F172A",
        linewidth=0.9,
        zorder=5,
        label="Destination Port (sized by orders)",
    )

    # Non-overlapping hand-tuned label offsets for top congested ports & key hubs
    port_offsets = {
        "Apapa Port Lagos": (-18, -14),
        "Port of Santos": (10, -10),
        "Nhava Sheva (JNPT)": (-24, 11),
        "Tanjung Priok": (-20, -14),
        "Port of Manila": (10, 7),
        "Port of Durban": (10, -10),
        "Port of Cartagena": (10, 7),
        "Port of Felixstowe": (-26, 9),
    }
    top_ports = ports.sort_values("late_rate", ascending=False).head(7)
    for _, r in top_ports.iterrows():
        dx, dy = port_offsets.get(r["destination_port"], (8, 6))
        ax.annotate(
            f"{r['destination_country']} ({r['late_rate']*100:.0f}% late)",
            xy=(r["dest_lon"], r["dest_lat"]),
            xytext=(dx, dy),
            textcoords="offset points",
            fontsize=8.2,
            fontweight="bold",
            color="#0F172A",
            bbox=dict(boxstyle="round,pad=0.22", facecolor="#FFFFFF", edgecolor="#94A3B8", alpha=0.92),
            arrowprops=dict(arrowstyle="-", color="#64748B", lw=0.7),
            zorder=6,
        )

    cbar = fig.colorbar(sc, ax=ax, fraction=0.025, pad=0.02)
    cbar.set_label("Corridor Late Delivery Rate", fontsize=9.5, fontweight="bold")
    cbar.ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, _: f"{x*100:.0f}%"))

    ax.set_xlim(-142, 168)
    ax.set_ylim(-48, 66)
    ax.set_xlabel("Longitude", fontsize=10)
    ax.set_ylabel("Latitude", fontsize=10)
    ax.set_title(
        "Global Maritime & Air Freight Corridors: Origin Hubs to Destination Ports (n = 180,000 Orders)",
        fontsize=13,
        fontweight="bold",
        pad=12,
    )
    ax.legend(loc="lower left", frameon=True, facecolor="#FFFFFF", edgecolor="#CBD5E1", fontsize=9)
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight", dpi=180)
    plt.close(fig)


def plot_lod_decomposition(lod_df: pd.DataFrame, out_path: Path) -> None:
    """Plot Tableau LOD decomposition: Customs Bottlenecks vs Mode-Specific Transit Delays."""
    _configure_style()
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15.2, 6.8), dpi=180)

    # Panel A: Country-level EXCLUDE Mode Median vs FIXED Country P90
    country_df = (
        lod_df.groupby(["destination_country", "market"], as_index=False)
        .agg(
            exclude_mode_median=("exclude_mode_median_days", "first"),
            fixed_p90=("fixed_country_p90_days", "first"),
            avg_customs=("avg_customs_days", "mean"),
            late_rate=("late_rate", "mean"),
            orders=("order_count", "sum"),
        )
    )
    country_df["regime"] = np.where(
        (country_df["avg_customs"] >= 1.80) & (country_df["fixed_p90"] >= 7.0),
        "Customs & Port Bottleneck",
        np.where(country_df["late_rate"] >= 0.50, "Mode-Specific Transit Delay", "Controlled Corridor"),
    )
    palette = {
        "Customs & Port Bottleneck": "#DC2626",
        "Mode-Specific Transit Delay": "#D97706",
        "Controlled Corridor": "#0D9488",
    }

    for regime, grp in country_df.groupby("regime"):
        ax1.scatter(
            grp["exclude_mode_median"],
            grp["fixed_p90"],
            s=95 + 160 * (grp["orders"] / country_df["orders"].max()),
            color=palette[regime],
            alpha=0.88,
            edgecolor="#0F172A",
            linewidth=0.8,
            label=regime,
            zorder=4,
        )

    ax1.axhline(7.0, color="#94A3B8", linestyle="--", linewidth=1.0, zorder=2)
    ax1.axvline(country_df["exclude_mode_median"].median(), color="#94A3B8", linestyle="--", linewidth=1.0, zorder=2)

    # Clean non-overlapping label placement on Panel A
    sorted_c = country_df.sort_values("fixed_p90", ascending=False).reset_index(drop=True)
    custom_offsets = {
        "Nigeria": (-52, -16),
        "Brazil": (10, -8),
        "Philippines": (-66, 8),
        "India": (-58, 22),
        "South Africa": (16, -4),
        "Indonesia": (-64, 6),
        "Colombia": (14, -16),
        "Mexico": (14, -8),
        "United Kingdom": (-88, 10),
        "Australia": (12, -8),
        "Chile": (-42, 10),
        "Canada": (-52, -10),
        "Germany": (10, -10),
    }
    for _, row in sorted_c.iterrows():
        cname = row["destination_country"]
        if cname in custom_offsets:
            dx, dy = custom_offsets[cname]
            ax1.annotate(
                cname,
                xy=(row["exclude_mode_median"], row["fixed_p90"]),
                xytext=(dx, dy),
                textcoords="offset points",
                fontsize=8.0,
                color="#1E293B",
                arrowprops=dict(arrowstyle="-", color="#94A3B8", lw=0.7),
                zorder=5,
            )

    ax1.set_xlabel("{EXCLUDE [Shipping_Mode] : MEDIAN([Actual_Shipping_Days])}", fontsize=9.5, fontweight="bold")
    ax1.set_ylabel("{FIXED [Destination_Country] : PERCENTILE([Actual_Shipping_Days], 0.90)}", fontsize=9.5, fontweight="bold")
    ax1.set_title("Tableau LOD Diagnostic: Port Bottleneck vs. Baseline Transit", fontsize=11.5, fontweight="bold")
    ax1.legend(loc="upper left", fontsize=8.5, frameon=True, facecolor="#FFFFFF")

    # Panel B: Mode Transit Excess Days (Actual Median - EXCLUDE Mode Median) for Top 10 P90 Countries
    top10_countries = sorted_c.head(10)["destination_country"].tolist()
    sub = lod_df[
        lod_df["destination_country"].isin(top10_countries)
        & lod_df["shipping_mode"].isin(["Standard Class", "First Class"])
    ].copy()
    pivot = sub.pivot(index="destination_country", columns="shipping_mode", values="mode_transit_excess_days").reindex(
        top10_countries[::-1]
    )

    y = np.arange(len(pivot))
    h = 0.36
    ax2.barh(y + h / 2, pivot["Standard Class"], height=h, color="#EA580C", label="Standard Class (Ocean)")
    ax2.barh(y - h / 2, pivot["First Class"], height=h, color="#0284C7", label="First Class (Air Freight)")
    ax2.axvline(0.0, color="#0F172A", linewidth=1.0)
    ax2.set_yticks(y)
    ax2.set_yticklabels(pivot.index, fontsize=9)
    ax2.set_xlabel("Mode Transit Excess vs. Country Median (Days)", fontsize=9.5, fontweight="bold")
    ax2.set_title("Mode-Specific Transit Spread Across Top 10 P90 Countries", fontsize=11.5, fontweight="bold")
    ax2.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, -0.14),
        ncol=2,
        fontsize=8.5,
        frameon=True,
        facecolor="#FFFFFF",
    )

    for i, val in enumerate(pivot["Standard Class"]):
        ax2.text(val + 0.06, i + h / 2, f"+{val:.2f}d", va="center", ha="left", fontsize=7.8, color="#9A3412")
    for i, val in enumerate(pivot["First Class"]):
        ax2.text(val - 0.06, i - h / 2, f"{val:.2f}d", va="center", ha="right", fontsize=7.8, color="#075985")

    ax2.set_xlim(pivot["First Class"].min() - 0.95, pivot["Standard Class"].max() + 0.95)
    fig.suptitle(
        "DuckDB Tableau LOD Parity: Separating Customs Bottlenecks from Mode Transit Delays",
        fontsize=13.5,
        fontweight="bold",
        y=1.02,
    )
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight", dpi=180)
    plt.close(fig)


def plot_rerouting_simulator(sim_grid_df: pd.DataFrame, out_path: Path) -> None:
    """Plot Freight Mode Rerouting Simulator trade-offs (SLA Gain vs Net Margin Impact)."""
    _configure_style()
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.6, 6.2), dpi=180)

    mode_colors = {"Second Class": "#0284C7", "First Class": "#7C3AED"}
    mode_labels = {"Second Class": "Reroute to Second Class", "First Class": "Reroute to First Class (Air)"}

    for mode, grp in sim_grid_df.groupby("target_mode"):
        grp = grp.sort_values("reroute_share")
        ax1.plot(
            grp["sla_gain_pp"],
            grp["net_margin_impact_usd"] / 1e6,
            marker="o",
            markersize=8,
            linewidth=2.4,
            color=mode_colors[mode],
            label=mode_labels[mode],
        )
        for idx, r in grp.reset_index(drop=True).iterrows():
            dy = 10 if mode == "Second Class" else -16
            ax1.annotate(
                f"{int(r['reroute_share']*100)}%",
                xy=(r["sla_gain_pp"], r["net_margin_impact_usd"] / 1e6),
                xytext=(0, dy),
                textcoords="offset points",
                ha="center",
                fontsize=8.2,
                fontweight="bold",
                color=mode_colors[mode],
            )

    ax1.axhline(0.0, color="#64748B", linestyle="--", linewidth=1.0)
    ax1.set_xlabel("Global On-Time SLA Gain (Percentage Points)", fontsize=10, fontweight="bold")
    ax1.set_ylabel("Net Margin Impact ($ Millions USD)", fontsize=10, fontweight="bold")
    ax1.set_title("SLA Gain vs. Net Margin Frontier (Margin >= P75 on Congested Corridors)", fontsize=11, fontweight="bold")
    ax1.legend(loc="best", frameon=True, facecolor="#FFFFFF", fontsize=9)
    # Give extra y-headroom so labels never collide with frame
    ymin, ymax = ax1.get_ylim()
    ax1.set_ylim(ymin - 0.12 * abs(ymax - ymin + 0.1), ymax + 0.15 * abs(ymax - ymin + 0.1))

    # Panel B: 100% Reroute Economics Breakdown
    full_df = sim_grid_df[sim_grid_df["reroute_share"] == 1.0].set_index("target_mode").loc[["Second Class", "First Class"]]
    x = np.arange(2)
    w = 0.25
    saved_m = full_df["churn_penalty_saved_usd"].to_numpy() / 1e6
    cost_m = full_df["additional_freight_cost_usd"].to_numpy() / 1e6
    net_m = full_df["net_margin_impact_usd"].to_numpy() / 1e6

    b1 = ax2.bar(x - w, saved_m, width=w, color="#10B981", label="Churn Penalty Saved")
    b2 = ax2.bar(x, cost_m, width=w, color="#F59E0B", label="Additional Freight Cost")
    b3 = ax2.bar(x + w, net_m, width=w, color="#2563EB", label="Net Margin Impact")

    for bars in (b1, b2, b3):
        for bar in bars:
            val = bar.get_height()
            offset = 0.025 if val >= 0 else -0.055
            va = "bottom" if val >= 0 else "top"
            ax2.text(
                bar.get_x() + bar.get_width() / 2,
                val + offset,
                f"${val:.2f}M",
                ha="center",
                va=va,
                fontsize=8.3,
                fontweight="bold",
                color="#0F172A",
            )

    ax2.axhline(0.0, color="#0F172A", linewidth=0.9)
    ax2.set_xticks(x)
    ax2.set_xticklabels(["Second Class\n(Priority Ocean/Rail)", "First Class\n(Air Freight)"], fontsize=9.5, fontweight="bold")
    ax2.set_ylabel("USD ($ Millions)", fontsize=10, fontweight="bold")
    ax2.set_title("100% Eligible Reroute Economics Breakdown", fontsize=11, fontweight="bold")
    ax2.legend(loc="upper left", frameon=True, facecolor="#FFFFFF", fontsize=8.5)
    bmin, bmax = ax2.get_ylim()
    ax2.set_ylim(min(bmin, -0.15) - 0.08, bmax * 1.18)

    fig.suptitle(
        "Freight Mode Rerouting Simulator: Margin-vs-SLA Trade-Off on Congested Corridors",
        fontsize=13.5,
        fontweight="bold",
        y=1.02,
    )
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight", dpi=180)
    plt.close(fig)


def plot_market_heatmap_and_trend(
    fact_df: pd.DataFrame,
    monthly_df: pd.DataFrame,
    out_path: Path,
) -> None:
    """Plot Market x Shipping Mode late rate heatmap and monthly SLA trend."""
    _configure_style()
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.8, 6.0), dpi=180)

    mode_order = ["Standard Class", "Second Class", "First Class", "Same Day"]
    market_order = ["Africa", "LATAM", "APAC", "Europe", "USCA"]
    hm = (
        fact_df.groupby(["market", "shipping_mode"])["late_delivery_risk"]
        .mean()
        .unstack("shipping_mode")
        .reindex(index=market_order, columns=mode_order)
        * 100.0
    )

    sns.heatmap(
        hm,
        annot=True,
        fmt=".1f",
        cmap="YlOrRd",
        linewidths=0.8,
        linecolor="#FFFFFF",
        cbar_kws={"label": "Late Delivery Rate (%)"},
        ax=ax1,
    )
    ax1.grid(False)
    ax1.set_title("Late Delivery Rate (%) by Market & Shipping Mode", fontsize=11.5, fontweight="bold")
    ax1.set_xlabel("Shipping Mode", fontsize=9.5, fontweight="bold")
    ax1.set_ylabel("Global Market", fontsize=9.5, fontweight="bold")
    ax1.tick_params(axis="x", rotation=15)

    monthly_df = monthly_df.copy()
    monthly_df["order_month"] = pd.to_datetime(monthly_df["order_month"])
    agg_m = (
        monthly_df.groupby(["order_month", "shipping_mode"], as_index=False)
        .apply(
            lambda g: pd.Series(
                {"on_time_pct": np.average(g["on_time_sla_rate"] * 100.0, weights=g["order_count"])}
            ),
            include_groups=False,
        )
    )

    palette = {
        "Standard Class": "#EA580C",
        "Second Class": "#0284C7",
        "First Class": "#7C3AED",
        "Same Day": "#0D9488",
    }
    for mode in mode_order:
        sub = agg_m[agg_m["shipping_mode"] == mode].sort_values("order_month")
        ax2.plot(
            sub["order_month"],
            sub["on_time_pct"],
            linewidth=2.0,
            marker="o",
            markersize=3.5,
            color=palette[mode],
            label=mode,
        )

    ax2.set_title("Monthly On-Time SLA (%) Trajectory by Shipping Mode", fontsize=11.5, fontweight="bold")
    ax2.set_xlabel("Order Month", fontsize=9.5, fontweight="bold")
    ax2.set_ylabel("On-Time SLA (%)", fontsize=9.5, fontweight="bold")
    ax2.tick_params(axis="x", rotation=25)
    ax2.legend(loc="lower left", ncol=2, frameon=True, facecolor="#FFFFFF", fontsize=8.5)
    ax2.set_ylim(0, 100)

    fig.suptitle(
        "Global Supply Chain SLA Telemetry: Market Bottleneck Matrix & Seasonal Congestion Cycle",
        fontsize=13.5,
        fontweight="bold",
        y=1.02,
    )
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight", dpi=180)
    plt.close(fig)


def generate_all_charts(
    fact_df: pd.DataFrame,
    corridor_df: pd.DataFrame,
    lod_df: pd.DataFrame,
    monthly_df: pd.DataFrame,
    sim_grid_df: pd.DataFrame,
    images_dir: Path,
) -> list[Path]:
    """Generate and save all 4 cockpit charts in images/."""
    images_dir.mkdir(parents=True, exist_ok=True)
    paths = [
        images_dir / "01_global_corridor_congestion_map.png",
        images_dir / "02_lod_mode_vs_customs_decomposition.png",
        images_dir / "03_freight_rerouting_simulator_tradeoff.png",
        images_dir / "04_market_mode_sla_heatmap_and_trend.png",
    ]
    plot_global_corridor_map(corridor_df, paths[0])
    plot_lod_decomposition(lod_df, paths[1])
    plot_rerouting_simulator(sim_grid_df, paths[2])
    plot_market_heatmap_and_trend(fact_df, monthly_df, paths[3])
    return paths
