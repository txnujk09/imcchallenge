# IMC Algothon IMCity Challenge — Team SSTD

**+279,454 raw PnL | +965,068 scored PnL | Top 15 finish**

A fully automated algorithmic trading bot built in Python for the IMC Algothon IMCity London Challenge (Feb 28 – Mar 1 2026). Traded 8 products on a live exchange over 24 hours, anchored to real-time fair values computed from external London data feeds.

## Team

Tanuj Kakumani, Suchir Gupta, David Tran, Srinivas Medida (all 1st years, Imperial College London)

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                      DATA LAYER                         │
│  Thames API (env.data.gov.uk) · Open-Meteo · LHR est.  │
└──────────────────────┬──────────────────────────────────┘
                       ▼
┌─────────────────────────────────────────────────────────┐
│                  FAIR VALUE ENGINE                       │
│  Sine-wave tidal model (refit live) · Weather forecast  │
│  Flight fundamentals · ETF/FLY analytical pricing       │
└──────────────────────┬──────────────────────────────────┘
                       ▼
┌─────────────────────────────────────────────────────────┐
│                   STRATEGY LAYER                        │
│  ETF Arbitrage · Directional Alpha · A-S Market Making  │
└─────────────────────────────────────────────────────────┘
```

## Strategies

### 1. Directional Alpha (Core PnL Driver)
Mean-reversion against independently computed fair values across all 8 products. Buys when market mid < fair - half_spread, sells when mid > fair + half_spread. 25 units per trade, 2s cooldowns, position limit guards.

### 2. ETF Arbitrage
LON_ETF = TIDE_SPOT + WX_SPOT + LHR_COUNT at settlement. Traded the spread when mispriced by >15 ticks. Also ran sell-only LON_FLY arbitrage against the theoretical option payoff.

### 3. Avellaneda-Stoikov Market Making
Inventory-aware quoting for WX_SUM and LHR_INDEX with a **fair-value gate**: bids only below fair, asks only above. Prevents the A-S inventory skew from trading against our fundamental directional view.

## Fair Value Models

| Product | Model | Settlement Fair Value |
|---------|-------|---------------------|
| TIDE_SPOT | Sine-wave fit to live EA tidal readings (refit mid-session, 11mm error) | 2,925 |
| WX_SPOT | Open-Meteo 15-min forecast: round(temp_F) × humidity | ~4,500 |
| LHR_COUNT | Sunday Heathrow traffic fundamental estimate | 1,098 |
| LON_ETF | Sum of components | 8,523 |
| LON_FLY | Analytical option payoff at ETF fair | 3,046 |
| TIDE_SWING | Hybrid: observed diffs + sine-wave forecast | ~509 |
| WX_SUM | Cumulative temp×humidity/100 over 96 intervals | ~3,374 |
| LHR_INDEX | Symmetric flow estimate | ~120 |

## Final Results

| Product | Group | Position | Scored PnL |
|---------|-------|----------|-----------|
| WX_SPOT | A (4×) | -100 | +334,704 |
| TIDE_SPOT | A (4×) | -100 | +294,884 |
| LON_ETF | A (4×) | -100 | +196,844 |
| LHR_COUNT | A (4×) | -100 | +87,720 |
| WX_SUM | C (1×) | +100 | +30,939 |
| LHR_INDEX | D (1×) | -100 | +16,371 |
| TIDE_SWING | B (1×) | -70 | +3,488 |
| LON_FLY | E (1×) | -100 | +118 |
| **TOTAL** | | | **+965,068** |

## Key Technical Challenges

- **Global Rate Limiter**: Thread-safe 1.1s interval limiter (exchange enforced 1 req/s)
- **GTC Stale Orders**: Discovered persistent orders blocking position capacity across restarts
- **Position Sync Race**: Data thread firing before initial position sync — fixed with periodic re-sync
- **Live Tidal Refit**: Updated sine-wave parameters mid-session from new high tide observation
- **Python 3.14**: Fixed `self.__annotations__` breaking change for dataclass inspection

## Project Structure

```
├── algothon/
│   ├── strategies/
│   │   ├── directional.py     # Fair-value mean reversion
│   │   ├── etf_arb.py         # ETF + FLY arbitrage
│   │   └── market_maker.py    # Avellaneda-Stoikov with fair-value gate
│   ├── bot.py                 # Main orchestrator
│   ├── config.py              # Exchange credentials + parameters
│   ├── data_feeds.py          # Live data from Thames/Weather/Flight APIs
│   └── fair_values.py         # Settlement fair value computation
├── bot_template.py            # CMI exchange API wrapper
├── go_all_in.py               # Emergency directional position script
└── position_now.py            # Position monitoring utility
```

## Tech Stack

- Python 3.14 (requests, numpy)
- REST API polling against CMI exchange
- Live data: UK Environment Agency, Open-Meteo
- Rate-limited to 1 req/s with thread-safe global limiter

## License

Built for the IMC Algothon 2026. Educational purposes.
