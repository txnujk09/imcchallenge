"""
go_all_in.py — Maximum aggression repositioning.

Cancels ALL resting orders, then sends the largest possible orders
to max out every position at our fair-value edge.

Edge summary (market vs fair @ runtime):
  LHR_COUNT: fair=1098, mkt~1272 → SELL to -100  [4x scoring!]
  TIDE_SPOT: fair=2807, mkt~2737 → BUY  to +100  [4x scoring!]
  LON_ETF:   fair=8273, mkt~8420 → SELL to -100  [4x scoring!]
  LON_FLY:   fair=2545, mkt~2712 → SELL to -100  [1x]
  LHR_INDEX: fair= 120, mkt~ 184 → SELL to -100  [1x]
  TIDE_SWING:fair= 465, mkt~ 490 → SELL to -100  [1x]
  WX_SUM:    fair=3411, mkt~3400 → BUY  to  +80  [1x, small edge]
  WX_SPOT:   fair=4368, mkt~4350 → neutral        [4x, flat]
"""

import sys
import time
sys.path.insert(0, '.')

from bot_template import BaseBot, OrderRequest, Side
from algothon.config import EXCHANGE_URL, USERNAME, PASSWORD

# Absolute target positions — max out our edge
TARGETS = {
    "LHR_COUNT":  -100,   # 4x scoring — sell hard, huge edge
    "TIDE_SPOT":  +100,   # 4x scoring — buy hard
    "LON_ETF":    -100,   # 4x scoring — already at target usually
    "LON_FLY":    -100,   # high edge, go max
    "LHR_INDEX":  -100,   # sell to max
    "TIDE_SWING": -100,   # sell to max
    "WX_SUM":      +80,   # buy a bit more
    "WX_SPOT":     +18,   # stay neutral (market near fair)
}


class Blaster(BaseBot):
    def on_orderbook(self, ob): pass
    def on_trades(self, t): pass


def run():
    print(f"\n{'='*60}")
    print("  ALL-IN REPOSITIONING — MAX AGGRESSION")
    print(f"{'='*60}\n")

    bot = Blaster(EXCHANGE_URL, USERNAME, PASSWORD)

    # Step 1: Cancel ALL resting orders
    print("[1] Cancelling all resting orders...")
    bot.cancel_all_orders()
    time.sleep(3)

    # Step 2: Get positions
    print("[2] Fetching positions...")
    pos = bot.get_positions()
    pnl = bot.get_pnl()
    print(f"    Starting PnL: {pnl.get('totalProfit', '?')}")
    print(f"    Positions: {pos}")

    # Step 3: Compute deltas and fetch orderbooks
    print("\n[3] Computing order plan...")
    orders_to_send = []
    products = list(TARGETS.keys())

    print(f"\n  {'Product':>12} | {'CurPos':>7} | {'Target':>7} | {'Delta':>7} | {'Price':>7} | Edge")
    print("  " + "-"*65)

    for sym in products:
        time.sleep(0.4)
        cur = pos.get(sym, 0)
        tgt = TARGETS[sym]
        delta = tgt - cur

        if delta == 0:
            print(f"  {sym:>12} | {cur:>7} | {tgt:>7} | {0:>+7} | {'---':>7} | ✓")
            continue

        ob = bot.get_orderbook(sym)
        bid = ob.buy_orders[0].price if ob.buy_orders else None
        ask = ob.sell_orders[0].price if ob.sell_orders else None
        mid = (bid + ask) / 2 if (bid and ask) else None

        if delta > 0 and ask is not None:
            # Need to BUY — send at ask (aggressive limit, fills immediately)
            orders_to_send.append((sym, Side.BUY, ask, delta))
            print(f"  {sym:>12} | {cur:>+7} | {tgt:>+7} | {delta:>+7} | {ask:>7} | BUY  {delta}x")
        elif delta < 0 and bid is not None:
            # Need to SELL — send at bid (aggressive limit, fills immediately)
            orders_to_send.append((sym, Side.SELL, bid, abs(delta)))
            print(f"  {sym:>12} | {cur:>+7} | {tgt:>+7} | {delta:>+7} | {bid:>7} | SELL {abs(delta)}x")
        else:
            print(f"  {sym:>12} | {cur:>+7} | {tgt:>+7} | {delta:>+7} | {'N/A':>7} | No book")

    # Step 4: Send all orders
    print(f"\n[4] Sending {len(orders_to_send)} orders (1.2s apart for rate limit)...")
    for i, (sym, side, price, vol) in enumerate(orders_to_send):
        action = "BUY " if side == Side.BUY else "SELL"
        print(f"  [{i+1}/{len(orders_to_send)}] {action} {vol:>3}x {sym:>12} @ {price}")
        bot.send_order(OrderRequest(product=sym, price=price, side=side, volume=vol))
        time.sleep(1.2)

    # Step 5: Report
    time.sleep(3)
    print("\n[5] Final positions:")
    final = bot.get_positions()
    for sym in products:
        cur = final.get(sym, 0)
        tgt = TARGETS.get(sym, 0)
        marker = "✓" if cur == tgt else f"→ still need {tgt - cur:+d}"
        print(f"  {sym:>12}: {cur:>+4}  (target {tgt:>+4})  {marker}")

    final_pnl = bot.get_pnl()
    print(f"\n  PnL: {final_pnl.get('totalProfit', '?')}")
    print("\nDone. Restart the bot: python -m algothon.bot --live")


if __name__ == "__main__":
    run()
