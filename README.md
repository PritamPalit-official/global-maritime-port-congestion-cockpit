# Global Maritime & Air Supply Chain Port Congestion Cockpit

[![Python CI](https://github.com/PritamPalit-official/global-maritime-port-congestion-cockpit/actions/workflows/ci.yml/badge.svg)](https://github.com/PritamPalit-official/global-maritime-port-congestion-cockpit/actions/workflows/ci.yml)

**Live Streamlit App:** [https://pritampalit-official-global-maritime-port-congestion-app-6vm6ob.streamlit.app/](https://pritampalit-official-global-maritime-port-congestion-app-6vm6ob.streamlit.app/)

End-to-end supply chain bottleneck analytics, **DuckDB** warehouse & **Tableau Public** LOD parity layer, and an interactive **Freight Mode Rerouting Simulator** built on **180,000** international freight orders across **5 global markets** (`APAC`, `LATAM`, `Europe`, `USCA`, `Africa`), **7 origin fulfillment hubs**, and **17 destination country ports** (**119** active freight corridors).

---

## Key Verified Metrics (`assets/readout_snapshot.json`)

| Metric | Verified Value |
|---|---|
| Total Freight Orders (`seed=42`) | **180,000** |
| Total Order Sales | **\$85,686,681.57** |
| Total Order Profit | **\$15,912,035.57** |
| Global Late Delivery Rate | **77.82%** (`22.18%` On-Time SLA) |
| Mean Actual Shipping Duration | **5.45 days** (`1.42 days` avg customs dwell) |
| Highest `{FIXED [Destination_Country] : P90}` Country | **Nigeria** — **9.79 days** (`6.99 days` `{EXCLUDE [Shipping_Mode] : MEDIAN}`) |
| Highest Mode-Specific Transit Excess Country | **Mexico** — **+1.20 days** (`Standard Class` vs. cross-mode median) |

### Freight Mode Rerouting Simulator (`Margin >= P75` on Congested Corridors, `Profit >= $115.63`)
Eligible pool: **26,173** high-margin `Standard Class` orders on corridors with `>= 50%` late delivery rate.

| Target Reroute Mode (100% Eligible Pool) | Orders Cured | SLA Gain | Additional Freight Cost | Churn Penalty Saved | Net Margin Impact | ROI Ratio |
|---|---:|---:|---:|---:|---:|---:|
| **Second Class** (Priority Ocean / Rail) | **14,364** | **+7.98 pp** | \$633,386.60 | \$1,701,651.58 | **+\$1,068,264.97** | **2.69x** |
| **First Class** (Air Freight) | **21,401** | **+11.89 pp** | \$1,941,513.57 | \$2,533,202.10 | **+\$591,688.53** | **1.30x** |

---

## Visual Telemetry & Diagnostics

### 1. Global Maritime & Air Corridor Flow Map
![Global Corridor Congestion Map](images/01_global_corridor_congestion_map.png)

### 2. Tableau Benchmark LOD Parity: Customs Bottlenecks vs. Mode Transit Delays
![Tableau LOD Decomposition](images/02_lod_mode_vs_customs_decomposition.png)

### 3. Freight Mode Rerouting Simulator Trade-Off
![Freight Rerouting Simulator](images/03_freight_rerouting_simulator_tradeoff.png)

### 4. Market × Shipping Mode Late Rate Matrix & Monthly SLA Trend
![Market Mode SLA Heatmap and Trend](images/04_market_mode_sla_heatmap_and_trend.png)

---

## Architecture & Repository Layout

```text
global-maritime-port-congestion-cockpit/
├── sql/
│   └── prep_supply_corridors.sql          # DuckDB warehouse + EXCLUDE/FIXED Tableau LOD views
├── portkit/
│   ├── config.py                          # Origin hubs, destination ports (lat/lon), freight modes
│   ├── engine.py                          # Kaggle DataCo loader / deterministic 180k generator + DuckDB builder
│   ├── simulate.py                        # Freight Mode Rerouting Simulator (Second Class vs. First Class Air)
│   ├── charts.py                          # Publication-grade PNG generator (text.parse_math=False)
│   └── pipeline.py                        # End-to-end CLI orchestrator (`python -m portkit.pipeline`)
├── tableau/
│   └── tableau_port_set_actions_spec.md   # Tableau Public spec: Set Actions, MAKEPOINT/MAKELINE Map Layers & LODs
├── app.py                                 # Interactive Streamlit Port Flow Cockpit
├── assets/
│   └── readout_snapshot.json              # Verified pipeline metrics snapshot
├── data/
│   ├── raw/                               # Optional Kaggle DataCoSupplyChainDataset.csv drop-in
│   └── export/                            # Tableau-ready CSV exports (large fact CSV excluded from git)
├── images/                                # 4 verified cockpit PNG charts
├── tests/
│   └── test_port_cockpit.py               # 4-test pytest verification suite (LOD parity + simulator + E2E)
├── pytest.ini
├── requirements.txt
└── .github/workflows/ci.yml
```

---

## Quickstart

```bash
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

# 1. Build DuckDB warehouse, run rerouting simulator, export CSVs & generate charts
python -m portkit.pipeline

# 2. Run pytest verification suite (4/4 passing)
pytest -v

# 3. Launch interactive Streamlit Port Flow Cockpit
streamlit run app.py
```

---

## Tableau Public Benchmark LODs Implemented in DuckDB SQL

1. **Mode-Agnostic Country Baseline**: `{EXCLUDE [Shipping_Mode] : MEDIAN([Actual_Shipping_Days])}` -> `MEDIAN(actual_shipping_days)` grouped by `destination_country` in `vw_country_lod_anchor`.
2. **Destination Port Tail Bottleneck (P90)**: `{FIXED [Destination_Country] : PERCENTILE([Actual_Shipping_Days], 0.90)}` -> `QUANTILE_CONT(actual_shipping_days, 0.90)` grouped by `destination_country`.
3. **Mode-Specific Transit Excess**: `actual_median_days - exclude_mode_median_days`, separating **Customs & Port Bottlenecks** (e.g., Nigeria, Brazil, India) from **Mode-Specific Transit Delays** (e.g., Mexico, United Kingdom, Australia).

See [tableau/tableau_port_set_actions_spec.md](tableau/tableau_port_set_actions_spec.md) for the full Tableau Public **Map Layers** (`MAKEPOINT`/`MAKELINE`), **Set Actions**, and **Nested LOD** build specification.
