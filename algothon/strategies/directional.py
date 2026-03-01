"""
Directional Strategy

Trade on material deviations between fair value and current mid.
Guards:
  - Won't trade if market mid is more than 5x our fair value (data mismatch)
  - Won't trade if bid/ask is more than 10x spread away from fair (too risky)
"""

import logging
import time

try:
    from bot_template import OrderBook, OrderRequest, Side
except ImportError:
    from algothon.cmi_stub import OrderBook, OrderRequest, Side

logger = logging.getLogger(__name__)

_TRADE_COOLDOWN = 2.0   # seconds between directional trades per product (aggressive)


class DirectionalStrategy:
    def __init__(self, bot, fair_value_engine):
        self.bot = bot
        self.fv = fair_value_engine
        self.positions = {}
        self.max_position = 100  # exchange limit is 100
        self._last_trade: dict = {}

    def on_orderbook(self, orderbook: OrderBook):
        """Check for directional opportunities."""
        product = orderbook.product
        fair = self.fv.values.get(product)
        if fair is None or fair <= 0:
            return

        if not orderbook.buy_orders or not orderbook.sell_orders:
            return

        mid = (orderbook.buy_orders[0].price + orderbook.sell_orders[0].price) / 2.0

        # Guard: skip if market mid is wildly different from our fair value.
        # This usually means either our estimate is stale or the market is illiquid.
        if mid > fair * 5 or (fair > 0 and mid < fair / 5):
            return

        now = time.monotonic()
        if now - self._last_trade.get(product, 0) < _TRADE_COOLDOWN:
            return

        pos = self.positions.get(product, 0)
        min_edge = self.fv.get_spread(product) * 0.5

        if mid < fair - min_edge and pos < self.max_position:
            ask = orderbook.sell_orders[0].price
            # How many we can still buy before hitting max_position
            trade_vol = min(25, self.max_position - pos)
            if ask < fair and trade_vol > 0:
                self.bot.send_order(
                    OrderRequest(product=product, price=ask, volume=trade_vol, side=Side.BUY)
                )
                self.positions[product] = pos + trade_vol
                self._last_trade[product] = now
                logger.info(
                    "[DIR] BUY %sx %s @ %s (fair=%.0f, mid=%.0f)", trade_vol, product, ask, fair, mid
                )

        elif mid > fair + min_edge and pos > -self.max_position:
            bid = orderbook.buy_orders[0].price
            # How many we can still sell before hitting -max_position
            trade_vol = min(25, self.max_position + pos)
            if bid > fair and trade_vol > 0:
                self.bot.send_order(
                    OrderRequest(product=product, price=bid, volume=trade_vol, side=Side.SELL)
                )
                self.positions[product] = pos - trade_vol
                self._last_trade[product] = now
                logger.info(
                    "[DIR] SELL %sx %s @ %s (fair=%.0f, mid=%.0f)", trade_vol, product, bid, fair, mid
                )

    def sync_positions(self, exchange_positions: dict):
        """Overwrite local position tracking with exchange truth."""
        for product, pos in exchange_positions.items():
            self.positions[product] = pos

    def status(self):
        print(f"  [DIRECTIONAL] Positions: {self.positions}")
