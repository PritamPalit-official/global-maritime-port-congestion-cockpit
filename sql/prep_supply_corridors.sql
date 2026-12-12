-- Global Maritime & Air Supply Chain Port Congestion Cockpit
-- DuckDB Warehouse & Tableau Benchmark LOD Parity SQL
-- Replicates:
--   1. {EXCLUDE [Shipping_Mode] : MEDIAN([Actual_Shipping_Days])}
--   2. {FIXED [Destination_Country] : PERCENTILE([Actual_Shipping_Days], 0.90)}

CREATE OR REPLACE TABLE fact_supply_orders AS
SELECT
    order_id,
    CAST(order_date AS DATE) AS order_date,
    DATE_TRUNC('month', CAST(order_date AS DATE)) AS order_month,
    market,
    origin_hub,
    origin_country,
    origin_region,
    origin_lat,
    origin_lon,
    destination_port,
    destination_country,
    dest_lat,
    dest_lon,
    corridor_id,
    shipping_mode,
    freight_tier,
    category,
    scheduled_shipping_days,
    transit_days,
    customs_clearance_days,
    actual_shipping_days,
    (actual_shipping_days - scheduled_shipping_days) AS schedule_slip_days,
    late_delivery_risk,
    delivery_status,
    order_sales,
    order_profit_margin,
    order_profit,
    freight_cost_usd
FROM raw_orders;

-- Tableau Benchmark LOD #1 & #2 at Destination Country grain:
--   exclude_mode_median_days == {EXCLUDE [Shipping_Mode] : MEDIAN([Actual_Shipping_Days])}
--   fixed_country_p90_days   == {FIXED [Destination_Country] : PERCENTILE([Actual_Shipping_Days], 0.90)}
CREATE OR REPLACE VIEW vw_country_lod_anchor AS
SELECT
    destination_country,
    market,
    COUNT(*) AS country_orders,
    AVG(late_delivery_risk) AS country_late_rate,
    MEDIAN(actual_shipping_days) AS exclude_mode_median_days,
    QUANTILE_CONT(actual_shipping_days, 0.90) AS fixed_country_p90_days,
    AVG(customs_clearance_days) AS country_avg_customs_days,
    AVG(transit_days) AS country_avg_transit_days
FROM fact_supply_orders
GROUP BY destination_country, market;

-- Country x Shipping_Mode Benchmark Table:
-- Isolates mode-specific transit delays (actual_median_days - exclude_mode_median_days)
-- from customs/port bottlenecks (fixed_country_p90_days & country_avg_customs_days).
CREATE OR REPLACE VIEW vw_lod_country_mode_benchmark AS
WITH mode_stats AS (
    SELECT
        destination_country,
        market,
        shipping_mode,
        freight_tier,
        COUNT(*) AS order_count,
        AVG(late_delivery_risk) AS late_rate,
        MEDIAN(actual_shipping_days) AS actual_median_days,
        AVG(actual_shipping_days) AS actual_mean_days,
        AVG(scheduled_shipping_days) AS avg_scheduled_days,
        AVG(transit_days) AS avg_transit_days,
        AVG(customs_clearance_days) AS avg_customs_days,
        SUM(order_sales) AS total_sales_usd,
        SUM(order_profit) AS total_profit_usd,
        AVG(order_profit) AS avg_profit_usd
    FROM fact_supply_orders
    GROUP BY destination_country, market, shipping_mode, freight_tier
)
SELECT
    m.destination_country,
    m.market,
    m.shipping_mode,
    m.freight_tier,
    m.order_count,
    ROUND(m.late_rate, 6) AS late_rate,
    ROUND(m.actual_median_days, 4) AS actual_median_days,
    ROUND(m.actual_mean_days, 4) AS actual_mean_days,
    ROUND(m.avg_scheduled_days, 4) AS avg_scheduled_days,
    ROUND(m.avg_transit_days, 4) AS avg_transit_days,
    ROUND(m.avg_customs_days, 4) AS avg_customs_days,
    ROUND(a.exclude_mode_median_days, 4) AS exclude_mode_median_days,
    ROUND(a.fixed_country_p90_days, 4) AS fixed_country_p90_days,
    ROUND(m.actual_median_days - a.exclude_mode_median_days, 4) AS mode_transit_excess_days,
    ROUND(a.fixed_country_p90_days - a.exclude_mode_median_days, 4) AS port_tail_spread_days,
    CASE
        WHEN a.country_avg_customs_days >= 1.80 AND a.fixed_country_p90_days >= 7.0
            THEN 'Customs & Port Bottleneck'
        WHEN (m.actual_median_days - a.exclude_mode_median_days) >= 1.00
            THEN 'Mode-Specific Transit Delay'
        WHEN m.late_rate >= 0.50
            THEN 'Mixed Schedule & Port Congestion'
        ELSE 'Controlled Corridor'
    END AS bottleneck_driver,
    ROUND(m.total_sales_usd, 2) AS total_sales_usd,
    ROUND(m.total_profit_usd, 2) AS total_profit_usd,
    ROUND(m.avg_profit_usd, 2) AS avg_profit_usd
FROM mode_stats m
JOIN vw_country_lod_anchor a
  ON m.destination_country = a.destination_country
 AND m.market = a.market;

-- Corridor Flow Map Summary (Tableau Map Layers: Origin Hub -> Destination Port)
CREATE OR REPLACE VIEW vw_corridor_flow_summary AS
WITH corridor_p75 AS (
    SELECT
        corridor_id,
        QUANTILE_CONT(order_profit, 0.75) FILTER (WHERE shipping_mode = 'Standard Class') AS std_profit_p75
    FROM fact_supply_orders
    GROUP BY corridor_id
)
SELECT
    f.corridor_id,
    f.market,
    f.origin_hub,
    f.origin_country,
    f.origin_lat,
    f.origin_lon,
    f.destination_port,
    f.destination_country,
    f.dest_lat,
    f.dest_lon,
    COUNT(*) AS order_count,
    SUM(CASE WHEN f.shipping_mode = 'Standard Class' THEN 1 ELSE 0 END) AS std_class_orders,
    ROUND(AVG(f.late_delivery_risk), 6) AS late_rate,
    ROUND(AVG(CASE WHEN f.shipping_mode = 'Standard Class' THEN f.late_delivery_risk END), 6) AS std_late_rate,
    ROUND(MEDIAN(f.actual_shipping_days), 4) AS median_actual_days,
    ROUND(QUANTILE_CONT(f.actual_shipping_days, 0.90), 4) AS p90_actual_days,
    ROUND(AVG(f.customs_clearance_days), 4) AS avg_customs_days,
    ROUND(AVG(f.transit_days), 4) AS avg_transit_days,
    ROUND(SUM(f.order_sales), 2) AS total_sales_usd,
    ROUND(SUM(f.order_profit), 2) AS total_profit_usd,
    ROUND(COALESCE(p.std_profit_p75, 0.0), 2) AS std_profit_p75_usd
FROM fact_supply_orders f
LEFT JOIN corridor_p75 p
  ON f.corridor_id = p.corridor_id
GROUP BY
    f.corridor_id, f.market, f.origin_hub, f.origin_country, f.origin_lat, f.origin_lon,
    f.destination_port, f.destination_country, f.dest_lat, f.dest_lon, p.std_profit_p75;

-- Monthly Market & Mode Trend
CREATE OR REPLACE VIEW vw_market_monthly_trend AS
SELECT
    order_month,
    market,
    shipping_mode,
    COUNT(*) AS order_count,
    ROUND(AVG(late_delivery_risk), 6) AS late_rate,
    ROUND(1.0 - AVG(late_delivery_risk), 6) AS on_time_sla_rate,
    ROUND(AVG(actual_shipping_days), 4) AS avg_actual_days,
    ROUND(AVG(customs_clearance_days), 4) AS avg_customs_days,
    ROUND(SUM(order_sales), 2) AS total_sales_usd,
    ROUND(SUM(order_profit), 2) AS total_profit_usd
FROM fact_supply_orders
GROUP BY order_month, market, shipping_mode
ORDER BY order_month, market, shipping_mode;
