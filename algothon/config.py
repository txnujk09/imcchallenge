# ============================================================
# CONFIG — Fill in your team credentials
# ============================================================

EXCHANGE_URL = "wss://YOUR_EXCHANGE_URL_HERE"  # e.g. "wss://cmi.example.com/ws"
USERNAME = "YOUR_USERNAME"
PASSWORD = "YOUR_PASSWORD"

# RapidAPI key for AeroDataBox (Heathrow flights)
RAPIDAPI_KEY = ""  # Optional — leave blank to use estimates

# Trading parameters
POSITION_LIMIT = 100       # Max ±100 per product
ARB_THRESHOLD = 15         # Min profit to trigger ETF arb
SPREAD_WIDE = 100          # Initial spread (uncertain)
SPREAD_NARROW = 30         # Tight spread (confident)
POLL_INTERVAL = 60         # Seconds between data feed updates

# Products
PRODUCTS = [
    "TIDE_SPOT", "TIDE_SWING", "WX_SPOT", "WX_SUM",
    "LHR_COUNT", "LHR_INDEX", "LON_ETF", "LON_FLY"
]
