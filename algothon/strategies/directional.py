"""
Directional Strategy

Trade on material deviations between fair value and current mid.
"""

import logging

from algothon.cmi_stub import OrderBook, OrderRequest, Side

logger = logging.getLogger(__name__)


class DirectionalStrategy:
    def __init__(self, bot, fair_value_engine):
        self.bot = bot
        self.fv = fair_value_engine
        self.positions = {}
        self.max_position = 50

    def on_orderbook(self, orderbook: OrderBook):
        """Check for directional opportunities."""
        product = orderbook.product
        fair = self.fv.values.get(product)
        if fair is None:
            return

        mid = orderbook.mid()
        if mid is None:
            return

        pos = self.positions.get(product, 0)
        min_edge = self.fv.get_spread(product) * 0.5

        if mid < fair - min_edge and pos < self.max_position:
            ask = orderbook.sell_orders[0].price if orderbook.sell_orders else None
            if ask is not None and ask < fair:
                self.bot.send_order(
                    OrderRequest(
                        product=product,
                        price=ask,
                        volume=1,
                        side=Side.BUY,
                    )
                )
                self.positions[product] = pos + 1
                logger.info(
                    "[DIR] BUY %s @ %s (fair=%.0f, mid=%.0f)",
                    product,
                    ask,
                    fair,
                    mid,
                )
        elif mid > fair + min_edge and pos > -self.max_position:
            bid = orderbook.buy_orders[0].price if orderbook.buy_orders else None
            if bid is not None and bid > fair:
                self.bot.send_order(
                    OrderRequest(
                        product=product,
                        price=bid,
                        volume=1,
                        side=Side.SELL,
                    )
                )
                self.positions[product] = pos - 1
                logger.info(
                    "[DIR] SELL %s @ %s (fair=%.0f, mid=%.0f)",
                    product,
                    bid,
                    fair,
                    mid,
                )

    def status(self):
        print(f"  [DIRECTIONAL] Positions: {self.positions}")
