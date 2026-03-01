"""
position_now.py — One-shot aggressive repositioning.

Cancels all resting orders, then takes targeted directional positions
based on our fair value estimates vs the live market.

Run ONCE before restarting the main bot:
    python position_now.py
"""

import time
import sys
sys.path.insert(0, '.')

from bot_template import BaseBot, OrderBook, OrderRequest, Side, Trade
from algothon.config import EXCHANGE_URL, USERNAME, PASSWORD

# -----------------------------------------------------------------------
# Target positions (based on fair value analysis at ~16:50 UTC Feb 28)
# Fair vs market edges:
#   TIDE_SPOT  fair=2807 vs mkt=2670  → BUY  (137 tick edge, 4x scored)
#   TIDE_SWING fair= 165 vs mkt= 498  → SELL (333 tick edge)
#   WX_SPOT    fair=4368 vs mkt=4424  → SELL ( 56 tick edge, 4x scored)
#   WX_SUM     fair=3390 vs mkt=3352  → BUY  ( 38 tick edge)
#   LHR_COUNT  fair=1098 vs mkt=1298  → SELL (200 tick edge, 4x scored!)
#   LHR_INDEX  fair= 120 vs mkt= 181  → SELL ( 61 tick edge)
#   LON_ETF    fair=8273 vs mkt=8423  → SELL (150 tick edge, 4x scored)
#   LON_FLY    fair=2545 vs mkt=2838  → SELL (293 tick edge)
# -----------------------------------------------------------------------
TARGETS = {
    "TIDE_SPOT":  +100,   # buy from -18 → +100
    "TIDE_SWING": -100,   # sell from -35 → -100
    "WX_SPOT":    -80,    # sell from +29 → -80
    "WX_SUM":     +60,    # buy from  +37 → +60
    "LHR_COUNT":  -100,   # sell from +34 → -100  (4x score!)
    "LHR_INDEX":  -80,    # sell from -51 → -80 (market above our fair)
    "LON_ETF":    -100,   # sell from -97 → -100
    "LON_FLY":    -50,    # sell from -16 → -50
}

# Limit order to avoid crossing too much (send at best available price ± small buffer)
PRICE_BUFFER = 0  # tick improvement beyond best bid/ask (0 = hit at best)


class Positioner(BaseBot):
    def on_orderbook(self, ob): pass
    def on_trades(self, t): pass


def run():
    print(f"\nConnecting to {EXCHANGE_URL} as {USERNAME}...")
    bot = Positioner(EXCHANGE_URL, USERNAME, PASSWORD)

    # --- Step 1: Cancel all resting orders ---
    print("\n[1] Cancelling all resting orders...")
    bot.cancel_all_orders()
    time.sleep(2)

    # --- Step 2: Get current positions ---
    print("[2] Fetching current positions...")
    positions = bot.get_positions()
    print("   ", positions)

    # --- Step 3: Fetch live orderbooks ---
    print("[3] Fetching live orderbooks...")
    books = {}
    products = list(TARGETS.keys())
    for sym in products:
        books[sym] = bot.get_orderbook(sym)
        time.sleep(0.3)

    # Print market summary
    print("\n   Product       | Fair Tgt | Cur Pos | Mkt Bid | Mkt Ask | Delta")
    print("   " + "-"*70)
    from algothon.fair_values import FairValueEngine
    fv = FairValueEngine()
    fv.update_all()

    orders_to_send = []
    for sym in products:
        cur = positions.get(sym, 0)
        tgt = TARGETS[sym]
        delta = tgt - cur
        ob = books[sym]
        bid = ob.buy_orders[0].price if ob.buy_orders else None
        ask = ob.sell_orders[0].price if ob.sell_orders else None
        fair = fv.values.get(sym)
        print(f"   {sym:>12} | {tgt:>8} | {cur:>7} | {str(bid):>7} | {str(ask):>7} | {delta:>+6}")

        if delta == 0:
            continue
        if delta > 0 and ask is not None:
            orders_to_send.append((sym, Side.BUY, ask, abs(delta)))
        elif delta < 0 and bid is not None:
            orders_to_send.append((sym, Side.SELL, bid, abs(delta)))

    # --- Step 4: Send orders ---
    print(f"\n[4] Sending {len(orders_to_send)} positioning orders (1.2s apart)...")
    for i, (sym, side, price, vol) in enumerate(orders_to_send):
        print(f"   [{i+1}/{len(orders_to_send)}] {side.value} {vol}x {sym} @ {price}")
        bot.send_order(OrderRequest(product=sym, price=price, side=side, volume=vol))
        time.sleep(1.2)

    # --- Step 5: Confirm ---
    time.sleep(2)
    print("\n[5] Final positions:")
    final = bot.get_positions()
    for sym, pos in sorted(final.items()):
        tgt = TARGETS.get(sym, "?")
        marker = "✓" if pos == tgt else f"→ target {tgt}"
        print(f"   {sym:>12}: {pos:+d}  {marker}")

    pnl = bot.get_pnl()
    print(f"\n[PNL] Total: {pnl.get('totalProfit', '?')}")
    print("\nDone. Restart the bot with: python -m algothon.bot --live")


if __name__ == "__main__":
    run()
