"""
Market Making Strategy (Avellaneda-Stoikov inventory-aware)

Quotes WX_SUM and LHR_INDEX — cumulative products where bid/ask
spread capture is most reliable and our fair-value edge is clear.

A-S reservation price:  r = fair - q * γ * σ² * T
A-S half-spread:        δ = max(min_spread, γ * σ² * T / 2)

where:
  q = current inventory (signed)
  γ = risk aversion coefficient
  σ = proxy volatility (≈ spread width)
  T = fraction of session remaining (1.0 at start, 0.0 at settlement)
"""

import logging
import time
from datetime import datetime, timezone
from typing import Dict

try:
    from bot_template import OrderBook, OrderRequest, Side
except ImportError:
    from algothon.cmi_stub import OrderBook, OrderRequest, Side

logger = logging.getLogger(__name__)

SETTLEMENT_UTC = datetime(2026, 3, 1, 12, 0, 0, tzinfo=timezone.utc)
SESSION_START_UTC = datetime(2026, 2, 28, 12, 0, 0, tzinfo=timezone.utc)

# Products to market-make (cumulative with well-defined fair values)
MM_PRODUCTS = ["WX_SUM", "LHR_INDEX"]

# A-S parameters
GAMMA = 0.04          # inventory risk aversion
QUOTE_VOL = 5         # units per side
MAX_POS = 80          # stop quoting one side beyond this absolute position
MIN_HALF_SPREAD = 20  # minimum half-spread (ticks)
REQUOTE_COOLDOWN = 12.0  # seconds between requotes (conservative for rate budget)


class MarketMakerStrategy:
    def __init__(self, bot, fair_value_engine):
        self.bot = bot
        self.fv = fair_value_engine
        self.positions: Dict[str, int] = {}
        self._last_bid: Dict[str, int] = {}
        self._last_ask: Dict[str, int] = {}
        self._last_requote: Dict[str, float] = {}

    def _time_remaining(self) -> float:
        """Fraction of session remaining (1.0 at start, 0.0 at settlement)."""
        now = datetime.now(timezone.utc)
        total_s = (SETTLEMENT_UTC - SESSION_START_UTC).total_seconds()
        remaining_s = max(0.01, (SETTLEMENT_UTC - now).total_seconds())
        return min(1.0, remaining_s / total_s)

    def on_orderbook(self, orderbook: OrderBook):
        product = orderbook.product
        if product not in MM_PRODUCTS:
            return

        fair = self.fv.values.get(product)
        if fair is None or fair <= 0:
            return

        now = time.monotonic()
        if now - self._last_requote.get(product, 0.0) < REQUOTE_COOLDOWN:
            return

        pos = self.positions.get(product, 0)
        T = self._time_remaining()
        base_spread = self.fv.get_spread(product)

        # A-S: skew reservation price toward unwinding inventory
        sigma = float(base_spread)
        reservation = int(fair - pos * GAMMA * sigma * T)

        # A-S: half-spread widens with time and volatility
        half_spread = max(MIN_HALF_SPREAD, int(GAMMA * sigma * sigma * T / 2))

        bid = reservation - half_spread
        ask = reservation + half_spread
        if bid >= ask:
            ask = bid + 1

        # Skip if quotes unchanged (preserve queue priority)
        if bid == self._last_bid.get(product) and ask == self._last_ask.get(product):
            return

        self._requote(product, bid, ask, pos, fair)
        self._last_bid[product] = bid
        self._last_ask[product] = ask
        self._last_requote[product] = now

        logger.debug(
            "[MM] %s: fair=%.0f T=%.2f pos=%d reservation=%d bid=%d ask=%d",
            product, fair, T, pos, reservation, bid, ask,
        )

    def _requote(self, product: str, bid: int, ask: int, pos: int, fair: float):
        """Cancel stale quotes and place fair-aware one-sided or two-sided quotes.

        We only quote on the side that earns positive expected value:
          - Only BID when bid < fair (buying below fair = good)
          - Only ASK when ask > fair (selling above fair = good)
        This prevents the A-S inventory skew from pushing us to trade at worse
        prices than our fair value estimate.
        """
        self.bot.cancel_all_orders(product)
        can_buy = pos < MAX_POS and bid < fair      # only buy BELOW fair
        can_sell = pos > -MAX_POS and ask > fair    # only sell ABOVE fair
        if can_buy and bid > 0:
            self.bot.send_order(
                OrderRequest(product=product, price=bid, volume=QUOTE_VOL, side=Side.BUY)
            )
        if can_sell:
            self.bot.send_order(
                OrderRequest(product=product, price=ask, volume=QUOTE_VOL, side=Side.SELL)
            )

    def on_trade(self, product: str, side: str, price: float, volume: int):
        """Track position after fills and force immediate requote."""
        if product not in self.positions:
            self.positions[product] = 0
        if side == "BUY":
            self.positions[product] += volume
        else:
            self.positions[product] -= volume
        # Force requote on next tick
        self._last_requote[product] = 0.0
        logger.info(
            "[MM] %s fill %s %d @ %.0f → pos=%d",
            product, side, volume, price, self.positions[product],
        )

    def sync_positions(self, exchange_positions: Dict[str, int]):
        """Overwrite local position tracking with exchange truth."""
        for product, pos in exchange_positions.items():
            self.positions[product] = pos

    def status(self):
        """Print MM status."""
        T = self._time_remaining()
        for product in MM_PRODUCTS:
            pos = self.positions.get(product, 0)
            fair = self.fv.values.get(product)
            if fair is not None:
                sigma = float(self.fv.get_spread(product))
                reservation = int(fair - pos * GAMMA * sigma * T)
                half_spread = max(MIN_HALF_SPREAD, int(GAMMA * sigma * sigma * T / 2))
                print(
                    f"  [MM] {product}: pos={pos}  fair={fair:.0f}  "
                    f"T={T:.2f}  reservation={reservation}  "
                    f"bid={reservation-half_spread}  ask={reservation+half_spread}"
                )
            else:
                print(f"  [MM] {product}: pos={pos}  fair=---")
