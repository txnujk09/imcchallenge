"""
ETF Arbitrage Strategy

LON_ETF = TIDE_SPOT + WX_SPOT + LHR_COUNT at settlement.
If the ETF deviates from the sum of components, trade the spread.
"""

import logging
from typing import Dict, Optional

from algothon.cmi_stub import OrderBook, OrderRequest, Side

logger = logging.getLogger(__name__)

COMPONENTS = ["TIDE_SPOT", "WX_SPOT", "LHR_COUNT"]
ETF = "LON_ETF"


class ETFArbStrategy:
    def __init__(self, bot, threshold=15):
        self.bot = bot
        self.threshold = threshold
        self.books: Dict[str, OrderBook] = {}
        self.positions: Dict[str, int] = {product: 0 for product in COMPONENTS + [ETF]}
        self.max_position = 50

    def on_orderbook(self, orderbook: OrderBook):
        """Feed orderbook updates here."""
        self.books[orderbook.product] = orderbook
        if orderbook.product in COMPONENTS + [ETF]:
            self._check_arb()

    def _mid(self, product) -> Optional[float]:
        book = self.books.get(product)
        if book is None:
            return None
        return book.mid()

    def _best_bid(self, product) -> Optional[int]:
        book = self.books.get(product)
        if book and book.buy_orders:
            return book.buy_orders[0].price
        return None

    def _best_ask(self, product) -> Optional[int]:
        book = self.books.get(product)
        if book and book.sell_orders:
            return book.sell_orders[0].price
        return None

    def _check_arb(self):
        """Check if ETF is mispriced vs components."""
        if not all(product in self.books for product in COMPONENTS + [ETF]):
            return

        component_mids = [self._mid(product) for product in COMPONENTS]
        etf_mid = self._mid(ETF)
        if any(value is None for value in component_mids + [etf_mid]):
            return

        implied_etf = sum(component_mids)
        mispricing = etf_mid - implied_etf

        if abs(mispricing) < self.threshold:
            return
        if abs(self.positions[ETF]) >= self.max_position:
            return

        if mispricing > self.threshold:
            logger.info(
                "ARB: ETF overpriced by %.0f — selling ETF, buying components",
                mispricing,
            )
            self._sell_etf_buy_components()
        elif mispricing < -self.threshold:
            logger.info(
                "ARB: ETF underpriced by %.0f — buying ETF, selling components",
                abs(mispricing),
            )
            self._buy_etf_sell_components()

    def _sell_etf_buy_components(self):
        """Sell ETF, buy each component."""
        etf_bid = self._best_bid(ETF)
        if etf_bid is None:
            return

        self.bot.send_order(
            OrderRequest(product=ETF, price=etf_bid, volume=1, side=Side.SELL)
        )
        self.positions[ETF] -= 1

        for component in COMPONENTS:
            ask = self._best_ask(component)
            if ask is not None:
                self.bot.send_order(
                    OrderRequest(
                        product=component,
                        price=ask,
                        volume=1,
                        side=Side.BUY,
                    )
                )
                self.positions[component] += 1

    def _buy_etf_sell_components(self):
        """Buy ETF, sell each component."""
        etf_ask = self._best_ask(ETF)
        if etf_ask is None:
            return

        self.bot.send_order(
            OrderRequest(product=ETF, price=etf_ask, volume=1, side=Side.BUY)
        )
        self.positions[ETF] += 1

        for component in COMPONENTS:
            bid = self._best_bid(component)
            if bid is not None:
                self.bot.send_order(
                    OrderRequest(
                        product=component,
                        price=bid,
                        volume=1,
                        side=Side.SELL,
                    )
                )
                self.positions[component] -= 1

    def status(self):
        """Print current arb status."""
        component_mids = [self._mid(product) for product in COMPONENTS]
        etf_mid = self._mid(ETF)
        if all(value is not None for value in component_mids + [etf_mid]):
            implied = sum(component_mids)
            print(
                "  [ETF ARB] "
                f"ETF={etf_mid:.0f}  implied={implied:.0f}  "
                f"mispricing={etf_mid - implied:+.0f}  positions={self.positions}"
            )
        else:
            print("  [ETF ARB] Waiting for orderbooks...")
