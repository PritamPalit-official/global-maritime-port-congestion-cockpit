"""Configuration, geospatial hub/port catalog, and constants for Port Congestion Cockpit."""

from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_RAW_DIR = ROOT_DIR / "data" / "raw"
DATA_EXPORT_DIR = ROOT_DIR / "data" / "export"
SQL_PATH = ROOT_DIR / "sql" / "prep_supply_corridors.sql"
DUCKDB_PATH = ROOT_DIR / "data" / "port_congestion.duckdb"
ASSETS_DIR = ROOT_DIR / "assets"
IMAGES_DIR = ROOT_DIR / "images"
SNAPSHOT_PATH = ASSETS_DIR / "readout_snapshot.json"

SEED = 42
N_ORDERS = 180_000
RAW_DATASET_FILENAME = "DataCoSupplyChainDataset.csv"

MARKETS = ["APAC", "LATAM", "Europe", "USCA", "Africa"]
MARKET_WEIGHTS = [0.27, 0.25, 0.24, 0.15, 0.09]

# Shipping modes matching DataCo Supply Chain schema
# Standard Class & Second Class map primarily to Ocean/Feeder freight;
# First Class & Same Day map to Air / Expedited Air Cargo corridors.
SHIPPING_MODES = ["Standard Class", "Second Class", "First Class", "Same Day"]
MODE_WEIGHTS = [0.59, 0.19, 0.15, 0.07]

MODE_SPECS = {
    "Standard Class": {
        "scheduled_days": 5.5,
        "base_transit_days": 3.15,
        "transit_sigma": 1.05,
        "freight_cost_rate": 0.052,
        "fixed_freight_usd": 12.0,
        "freight_tier": "Ocean / Standard",
    },
    "Second Class": {
        "scheduled_days": 3.6,
        "base_transit_days": 2.05,
        "transit_sigma": 0.70,
        "freight_cost_rate": 0.072,
        "fixed_freight_usd": 19.0,
        "freight_tier": "Priority Ocean / Rail",
    },
    "First Class": {
        "scheduled_days": 2.2,
        "base_transit_days": 1.15,
        "transit_sigma": 0.42,
        "freight_cost_rate": 0.115,
        "fixed_freight_usd": 32.0,
        "freight_tier": "Air Freight",
    },
    "Same Day": {
        "scheduled_days": 1.3,
        "base_transit_days": 0.65,
        "transit_sigma": 0.25,
        "freight_cost_rate": 0.175,
        "fixed_freight_usd": 52.0,
        "freight_tier": "Express Air Charter",
    },
}

# Origin fulfillment hubs (real coordinates for Tableau MAKEPOINT / MAKELINE flow maps)
ORIGIN_HUBS = [
    {
        "origin_hub": "Shanghai Yangshan Hub",
        "origin_country": "China",
        "origin_region": "East Asia",
        "origin_lat": 30.626,
        "origin_lon": 122.065,
        "hub_congestion_factor": 1.22,
        "weight": 0.24,
    },
    {
        "origin_hub": "Singapore PSA MegaPort",
        "origin_country": "Singapore",
        "origin_region": "Southeast Asia",
        "origin_lat": 1.264,
        "origin_lon": 103.822,
        "hub_congestion_factor": 1.05,
        "weight": 0.18,
    },
    {
        "origin_hub": "Rotterdam Europort",
        "origin_country": "Netherlands",
        "origin_region": "Western Europe",
        "origin_lat": 51.949,
        "origin_lon": 4.142,
        "hub_congestion_factor": 1.08,
        "weight": 0.16,
    },
    {
        "origin_hub": "Los Angeles / Long Beach",
        "origin_country": "United States",
        "origin_region": "US West Coast",
        "origin_lat": 33.740,
        "origin_lon": -118.270,
        "hub_congestion_factor": 1.26,
        "weight": 0.15,
    },
    {
        "origin_hub": "Jebel Ali Logistics Hub",
        "origin_country": "UAE",
        "origin_region": "Middle East",
        "origin_lat": 25.011,
        "origin_lon": 55.061,
        "hub_congestion_factor": 1.02,
        "weight": 0.11,
    },
    {
        "origin_hub": "Busan New Port",
        "origin_country": "South Korea",
        "origin_region": "East Asia",
        "origin_lat": 35.076,
        "origin_lon": 128.831,
        "hub_congestion_factor": 1.12,
        "weight": 0.09,
    },
    {
        "origin_hub": "Miami Air & Sea Gateway",
        "origin_country": "United States",
        "origin_region": "US Southeast",
        "origin_lat": 25.778,
        "origin_lon": -80.179,
        "hub_congestion_factor": 1.09,
        "weight": 0.07,
    },
]

# Destination ports by Market with real lat/lon, customs clearance delay & transit congestion profile
# High customs_mean + low transit_penalty => Customs/Port Bottleneck (hits all modes)
# Moderate customs_mean + high standard_transit_penalty => Mode-Specific Transit Delay (reroutable!)
DESTINATION_PORTS = [
    # APAC
    {"destination_port": "Port Klang", "destination_country": "Malaysia", "market": "APAC", "dest_lat": 3.000, "dest_lon": 101.392, "customs_mean": 0.85, "customs_sigma": 0.45, "std_transit_penalty": 1.85, "weight": 0.055},
    {"destination_port": "Nhava Sheva (JNPT)", "destination_country": "India", "market": "APAC", "dest_lat": 18.950, "dest_lon": 72.949, "customs_mean": 2.45, "customs_sigma": 0.90, "std_transit_penalty": 0.95, "weight": 0.075},
    {"destination_port": "Tanjung Priok", "destination_country": "Indonesia", "market": "APAC", "dest_lat": -6.105, "dest_lon": 106.880, "customs_mean": 2.25, "customs_sigma": 0.85, "std_transit_penalty": 1.10, "weight": 0.050},
    {"destination_port": "Port of Manila", "destination_country": "Philippines", "market": "APAC", "dest_lat": 14.585, "dest_lon": 120.962, "customs_mean": 2.15, "customs_sigma": 0.80, "std_transit_penalty": 1.55, "weight": 0.045},
    {"destination_port": "Port Botany", "destination_country": "Australia", "market": "APAC", "dest_lat": -33.972, "dest_lon": 151.225, "customs_mean": 0.65, "customs_sigma": 0.35, "std_transit_penalty": 2.10, "weight": 0.045},
    # LATAM
    {"destination_port": "Port of Santos", "destination_country": "Brazil", "market": "LATAM", "dest_lat": -23.961, "dest_lon": -46.302, "customs_mean": 2.65, "customs_sigma": 0.95, "std_transit_penalty": 1.25, "weight": 0.075},
    {"destination_port": "Port of Manzanillo", "destination_country": "Mexico", "market": "LATAM", "dest_lat": 19.054, "dest_lon": -104.316, "customs_mean": 1.05, "customs_sigma": 0.50, "std_transit_penalty": 2.20, "weight": 0.070},
    {"destination_port": "Port of Cartagena", "destination_country": "Colombia", "market": "LATAM", "dest_lat": 10.405, "dest_lon": -75.534, "customs_mean": 1.95, "customs_sigma": 0.75, "std_transit_penalty": 1.45, "weight": 0.055},
    {"destination_port": "San Antonio Terminal", "destination_country": "Chile", "market": "LATAM", "dest_lat": -33.593, "dest_lon": -71.617, "customs_mean": 0.90, "customs_sigma": 0.45, "std_transit_penalty": 1.95, "weight": 0.050},
    # Europe
    {"destination_port": "Port of Hamburg", "destination_country": "Germany", "market": "Europe", "dest_lat": 53.546, "dest_lon": 9.966, "customs_mean": 0.55, "customs_sigma": 0.30, "std_transit_penalty": 1.75, "weight": 0.070},
    {"destination_port": "Port of Le Havre", "destination_country": "France", "market": "Europe", "dest_lat": 49.483, "dest_lon": 0.117, "customs_mean": 0.65, "customs_sigma": 0.35, "std_transit_penalty": 1.65, "weight": 0.060},
    {"destination_port": "Port of Felixstowe", "destination_country": "United Kingdom", "market": "Europe", "dest_lat": 51.954, "dest_lon": 1.312, "customs_mean": 1.35, "customs_sigma": 0.55, "std_transit_penalty": 1.90, "weight": 0.060},
    {"destination_port": "Port of Algeciras", "destination_country": "Spain", "market": "Europe", "dest_lat": 36.132, "dest_lon": -5.442, "customs_mean": 0.75, "customs_sigma": 0.38, "std_transit_penalty": 1.55, "weight": 0.050},
    # USCA
    {"destination_port": "Port of Savannah", "destination_country": "United States", "market": "USCA", "dest_lat": 32.083, "dest_lon": -81.099, "customs_mean": 0.60, "customs_sigma": 0.32, "std_transit_penalty": 2.05, "weight": 0.085},
    {"destination_port": "Port of Vancouver", "destination_country": "Canada", "market": "USCA", "dest_lat": 49.289, "dest_lon": -123.111, "customs_mean": 0.70, "customs_sigma": 0.36, "std_transit_penalty": 1.85, "weight": 0.065},
    # Africa
    {"destination_port": "Apapa Port Lagos", "destination_country": "Nigeria", "market": "Africa", "dest_lat": 6.447, "dest_lon": 3.364, "customs_mean": 3.15, "customs_sigma": 1.10, "std_transit_penalty": 1.15, "weight": 0.045},
    {"destination_port": "Port of Durban", "destination_country": "South Africa", "market": "Africa", "dest_lat": -29.869, "dest_lon": 31.045, "customs_mean": 2.10, "customs_sigma": 0.80, "std_transit_penalty": 1.40, "weight": 0.045},
]

CATEGORIES = [
    ("Industrial Electronics", 480.0, 0.18),
    ("Medical & Pharma Cold-Chain", 620.0, 0.24),
    ("Automotive Precision Parts", 390.0, 0.16),
    ("Apparel & Footwear", 210.0, 0.14),
    ("Consumer Appliances", 340.0, 0.15),
    ("Renewable Energy Components", 540.0, 0.21),
]
CATEGORY_WEIGHTS = [0.22, 0.14, 0.18, 0.20, 0.15, 0.11]

# Simulator economic defaults
CHURN_PENALTY_BASE_USD = 28.0
CHURN_PENALTY_SALES_PCT = 0.105
AIR_CUSTOMS_SPEEDUP_FACTOR = 0.78  # Expedited air clearance trims ~22% of port dwell
SECOND_CLASS_CUSTOMS_FACTOR = 0.94
