# Tableau Public Specification: Global Maritime & Air Port Congestion Cockpit

This specification defines the **Tableau Public** workbook architecture for the **Global Maritime & Air Supply Chain Port Congestion Cockpit**, backed by the DuckDB warehouse exports in `data/export/`.

---

## 1. Data Model & Tableau Connections

Connect Tableau Desktop / Tableau Public to the exported CSV layer (`data/export/`):
1. **`fact_supply_orders_clean.csv`** *(Primary Order-Level Grain: 180,000 international freight orders)*
2. **`corridor_flow_summary.csv`** *(Corridor-level geospatial & P75 profit summary)*
3. **`country_mode_lod_benchmark.csv`** *(Pre-validated DuckDB parity check table)*
4. **`rerouting_simulation_grid.csv`** *(Pre-computed Second Class vs. Air/First Class trade-off matrix)*

> **Tip for Tableau Public**: Use `fact_supply_orders_clean.csv` directly as the single extracted table (180k rows fits comfortably inside Tableau Public's 15M-row limit) so all **Set Actions**, **Map Layers**, and **Nested LODs** evaluate live across every order.

---

## 2. Tableau Benchmark & Nested LOD Calculations

### A. Benchmark LOD #1 — Mode-Agnostic Country Baseline
Isolates baseline country delivery speed independent of `Shipping Mode` selection:
```tableau
// [LOD_Exclude_Mode_Median_Days]
{ EXCLUDE [Shipping_Mode] : MEDIAN([Actual_Shipping_Days]) }
```

### B. Benchmark LOD #2 — Destination Port Tail Bottleneck (P90)
Captures severe port / customs tail delays at the destination country grain:
```tableau
// [LOD_Fixed_Country_P90_Days]
{ FIXED [Destination_Country] : PERCENTILE([Actual_Shipping_Days], 0.90) }
```

### C. Mode-Specific Transit Excess (vs. Country Baseline)
Measures whether a shipping mode (e.g., `Standard Class` ocean freight) drives excess delay beyond the country's cross-mode median:
```tableau
// [Mode_Transit_Excess_Days]
MEDIAN([Actual_Shipping_Days]) - AVG([LOD_Exclude_Mode_Median_Days])
```

### D. Bottleneck Root-Cause Classifier (Customs vs. Transit)
```tableau
// [Bottleneck_Driver]
IF { FIXED [Destination_Country] : AVG([Customs_Clearance_Days]) } >= 1.80
   AND [LOD_Fixed_Country_P90_Days] >= 7.0 THEN
    "Customs & Port Bottleneck"
ELSEIF [Mode_Transit_Excess_Days] >= 1.00 THEN
    "Mode-Specific Transit Delay"
ELSEIF AVG([Late_Delivery_Risk]) >= 0.50 THEN
    "Mixed Schedule & Port Congestion"
ELSE
    "Controlled Corridor"
END
```

### E. Nested LOD — High-Margin Congested Reroute Eligibility (`Margin >= P75`)
Identifies high-margin `Standard Class` orders sitting on congested corridors (`Late Rate >= 50%`) that qualify for the **Freight Mode Rerouting Simulator**:
```tableau
// [Corridor_Std_Profit_P75]
{ FIXED [Corridor_Id] :
    PERCENTILE(
        IF [Shipping_Mode] = "Standard Class" THEN [Order_Profit] END,
        0.75
    )
}

// [Is_Reroute_Eligible_Order]
[Shipping_Mode] = "Standard Class"
AND { FIXED [Corridor_Id] : AVG([Late_Delivery_Risk]) } >= 0.50
AND [Order_Profit] >= [Corridor_Std_Profit_P75]
```

---

## 3. Geospatial Map Layers (`MAKEPOINT` & `MAKELINE`)

Create three spatial calculated fields in Tableau:

```tableau
// [Origin_Hub_Point]
MAKEPOINT([Origin_Lat], [Origin_Lon])

// [Destination_Port_Point]
MAKEPOINT([Dest_Lat], [Dest_Lon])

// [Freight_Corridor_Arc]
MAKELINE([Origin_Hub_Point], [Destination_Port_Point])
```

### Multi-Layer Map Stack (Worksheet: `Global Port Flow Map`)
1. **Layer 1 — Freight Corridor Arcs** (`Freight_Corridor_Arc`):
   - **Mark Type**: Line (Geographic Great-Circle Arcs)
   - **Color**: `AVG([Late_Delivery_Risk])` (Diverging Teal-Amber-Crimson, centered at 50%)
   - **Size**: `COUNT([Order_Id])`
   - **Opacity**: `62%` (highlight selected set corridors at `95%`, dim non-selected to `15%`)
2. **Layer 2 — Origin Fulfillment Hubs** (`Origin_Hub_Point`):
   - **Mark Type**: Shape (Diamond), Dark Navy `#0F172A`, white border
   - **Detail**: `[Origin_Hub]`, `[Origin_Country]`
3. **Layer 3 — Destination Country Ports** (`Destination_Port_Point`):
   - **Mark Type**: Circle, sized by `SUM([Order_Sales])`, colored by `[LOD_Fixed_Country_P90_Days]`
   - **Tooltip**: Country, Port, Orders, Late Rate %, `LOD_Exclude_Mode_Median_Days`, `LOD_Fixed_Country_P90_Days`, Avg Customs Days.

---

## 4. Interactive Set Actions & Parameter Actions

Create two Sets and one Parameter to power interactive asymmetric drill-downs:

| Control | Type | Source Field / Domain | Dashboard Action Behavior |
|---|---|---|---|
| `Origin Hub Set` | Set | `[Origin_Hub]` | **Set Action (Select)**: Clicking an origin hub on Layer 2 filters/highlights outbound corridors and updates KPIs without hiding sibling hubs on the map. Clearing selection resets to **All**. |
| `Destination Country Set` | Set | `[Destination_Country]` | **Set Action (Select)**: Clicking a destination port on Layer 3 isolates that country's shipping-mode breakdown in the **LOD Mode vs. Customs Diagnostic** sheet. |
| `p_Target_Reroute_Mode` | Parameter | `"Second Class"`, `"First Class"` | **Parameter Action**: Clicking a scenario card switches live tooltip & simulator comparison between Priority Ocean (`Second Class`) and Air Freight (`First Class`). |

### Set Highlight Calculation (for Map Layer Opacity & Filtering)
```tableau
// [In_Active_Corridor_Selection]
([Origin Hub Set] AND [Destination Country Set])
```

---

## 5. Dashboard Layout Blueprint (`1600 x 1000` Fixed Desktop)

1. **Header & Executive KPI Strip (`y: 0–110`)**:
   - Total Orders (`180,000`), Global On-Time SLA %, Late Delivery Rate %, High-Margin Reroute Pool, Best Net Margin Impact ($).
2. **Left Primary Canvas (`60% width`, `y: 120–620`)**:
   - `Global Port Flow Map` (3 Map Layers + Set Action triggers on Origin Hubs & Destination Ports).
3. **Right Diagnostic Panel (`40% width`, `y: 120–620`)**:
   - `LOD Bottleneck Quadrant` (`{EXCLUDE [Shipping_Mode] : MEDIAN}` vs. `{FIXED [Destination_Country] : P90}`) + Mode Transit Excess bar breakdown.
4. **Bottom Executive Action Strip (`y: 630–1000`)**:
   - **Left (`50%`)**: `Market x Shipping Mode Late Rate Matrix` & Monthly Congestion Trend.
   - **Right (`50%`)**: `Freight Mode Rerouting Simulator` (`SLA Gain pp` vs. `Net Margin Impact` across `Second Class` and `First Class`).

---

## 6. Tableau Public Publishing Checklist
- Extract data source before saving `.twbx` (verify `fact_supply_orders_clean.csv` is embedded as Hyper extract).
- Verify all `Set Actions` reset to *"Add all values to set"* when selection is cleared.
- Confirm `text.parse_math` / tooltip currency formatting uses `$#,##0` with zero overlapping map labels.
