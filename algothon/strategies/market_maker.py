"""
Market Making Strategy

Quote bid/ask around computed fair values from live data sources.
"""

import logging
from typing import Dict

from algothon.cmi_stub import OrderBook, OrderRequest, Side

logger = logging.getLogger(__name__)


class MarketMakerStrategy:
    def __init__(self, bot, fair_value_engine):
        self.bot = bot
        self.fv = fair_value_engine
        self.positions: Dict[str, int] = {}
        self.max_position = 80
        self.active_orders: Dict[str, list] = {}
        self.products = [
            "TIDE_SPOT",
            "WX_SPOT",
            "LHR_COUNT",
            "LON_ETF",
            "TIDE_SWING",
            "WX_SUM",
            "LHR_INDEX",
            "LON_FLY",
        ]

    def on_orderbook(self, orderbook: OrderBook):
        """React to orderbook update — requote if needed."""
        product = orderbook.product
        if product not in self.products:
            return

        fair = self.fv.values.get(product)
        if fair is None:
            return

        self._requote(product, fair, orderbook)

    def _requote(self, product, fair_value, orderbook):
        """Cancel old quotes and place new ones around fair value."""
        self.bot.cancel_all_orders(product)

        pos = self.positions.get(product, 0)
        spread = self.fv.get_spread(product)
        skew = int(pos * 2)

        bid_price = int(fair_value - spread - skew)
        ask_price = int(fair_value + spread - skew)

        if bid_price >= ask_price:
            ask_price = bid_price + 1

        if pos < self.max_position:
            self.bot.send_order(
                OrderRequest(
                    product=product,
                    price=bid_price,
                    volume=1,
                    side=Side.BUY,
                )
            )

        if pos > -self.max_position:
            self.bot.send_order(
                OrderRequest(
                    product=product,
                    price=ask_price,
                    volume=1,
                    side=Side.SELL,
                )
            )

    def on_trade(self, product, side, price, volume):
        """Track position after fills."""
        if product not in self.positions:
            self.positions[product] = 0

        if side == "BUY":
            self.positions[product] += volume
        else:
            self.positions[product] -= volume

        logger.info("[MM] %s position: %s", product, self.positions[product])

    def status(self):
        """Print current positions."""
        print(f"  [MARKET MAKER] Positions: {self.positions}")
        for product in self.products:
            fair = self.fv.values.get(product)
            if fair is not None:
                spread = self.fv.get_spread(product)
                pos = self.positions.get(product, 0)
                print(
                    f"    {product:>12}: fair={fair:>8.0f}  spread=±{spread}  pos={pos}"
                )
