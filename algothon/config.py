"""Configuration file for IMC Trading Bot."""

# Exchange credentials - FILL IN YOUR ACTUAL CREDENTIALS
EXCHANGE_URL = "http://ec2-52-19-74-159.eu-west-1.compute.amazonaws.com/"
USERNAME = "SSTD"  # Replace with your actual username
PASSWORD = "Davidlikesmen!"  # Replace with your actual password

# API Keys
RAPIDAPI_KEY = "b2b9375871mshf180f7dc7605d6cp11a213jsnf670049e1ce2"  # Fill in your RapidAPI key for flight data

# Data source URLs
THAMES_API_URL = "https://environment.data.gov.uk/flood-monitoring/id/measures/0006-level-tidal_level-i-15_min-mAOD/readings"
WEATHER_API_URL = "https://api.open-meteo.com/v1/forecast"
AIRPORT_API_URL = "https://aerodatabox.p.rapidapi.com/flights/airports/iata/LHR"

# Trading parameters  
POSITION_LIMIT = 100  # Maximum position per product
ETF_ARB_THRESHOLD = 25  # More aggressive threshold for ETF arbitrage (in ticks)
MARKET_MAKING_SPREAD = 50  # Tighter initial spread for market making (in ticks) 
POLL_INTERVAL = 5  # Faster data updates

# London coordinates for weather API
LONDON_LAT = 51.5074
LONDON_LON = -0.1278

# Product names - match exactly what's on the exchange
PRODUCTS = {
    "TIDE_SPOT": "TIDE_SPOT",
    "TIDE_SWING": "TIDE_SWING", 
    "WX_SPOT": "WX_SPOT",
    "WX_SUM": "WX_SUM",
    "LHR_COUNT": "LHR_COUNT",
    "LHR_INDEX": "LHR_INDEX",
    "LON_ETF": "LON_ETF",
    "LON_FLY": "LON_FLY"
}

# Market groups and scoring multipliers
MARKET_GROUPS = {
    "GROUP_A": {"products": ["TIDE_SPOT", "WX_SPOT", "LHR_COUNT", "LON_ETF"], "multiplier": 4},
    "GROUP_B": {"products": ["TIDE_SWING"], "multiplier": 1},
    "GROUP_C": {"products": ["WX_SUM"], "multiplier": 1},
    "GROUP_D": {"products": ["LHR_INDEX"], "multiplier": 1},
    "GROUP_E": {"products": ["LON_FLY"], "multiplier": 1}
}

# Settlement time (Sunday 12:00 PM UTC)
SETTLEMENT_TIME = "2026-03-01T12:00:00Z"  # Update this to the actual settlement time

# Strangle parameters for TIDE_SWING
STRANGLE_PUT_STRIKE = 0.2
STRANGLE_CALL_STRIKE = 0.25

# LON_FLY options structure strikes
LON_FLY_STRIKES = [6200, 6600, 7000]

# Logging configuration
LOG_LEVEL = "INFO"
LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"