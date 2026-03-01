"""
ETF Arbitrage Strategy

Two arb legs:
1. LON_ETF vs components (TIDE_SPOT + WX_SPOT + LHR_COUNT)
   If ETF deviates from sum of component mids, trade the spread.

2. LON_FLY vs LON_ETF theoretical
   LON_FLY = 2*max(0,6200-S) + max(0,S-6200) - 2*max(0,S-6600) + 3*max(0,S-7000)
   If FLY market deviates from theoretical(ETF mid), arb with delta hedge.

Rate-limited: component arb every 30s, FLY arb every 60s.
"""

import logging
import time
from typing import Dict, Optional

try:
    from bot_template import OrderBook, OrderRequest, Side
except ImportError:
    from algothon.cmi_stub import OrderBook, OrderRequest, Side

logger = logging.getLogger(__name__)

COMPONENTS = ["TIDE_SPOT", "WX_SPOT", "LHR_COUNT"]
ETF = "LON_ETF"
FLY = "LON_FLY"

_ARB_COOLDOWN = 30.0      # seconds between component arb attempts
_FLY_ARB_COOLDOWN = 60.0  # seconds between FLY arb attempts
_FLY_ARB_THRESHOLD = 200  # minimum FLY mispricing vs theoretical to trigger arb


def _lon_fly_theoretical(etf_price: float) -> float:
    """LON_FLY settlement value given LON_ETF settlement price S."""
    s = etf_price
    return (
        2 * max(0.0, 6200 - s)
        + max(0.0, s - 6200)
        - 2 * max(0.0, s - 6600)
        + 3 * max(0.0, s - 7000)
    )


def _lon_fly_delta(etf_price: float) -> int:
    """Delta of LON_FLY w.r.t. LON_ETF (piecewise linear)."""
    if etf_price < 6200:
        return -1   # -2P(6200) + 1C(6200): -(-2) + 1 = -1 delta
    elif etf_price < 6600:
        return 1    # in-the-money C(6200) only: delta = 1
    elif etf_price < 7000:
        return -1   # 1C(6200) - 2C(6600): delta = 1 - 2 = -1
    else:
        return 2    # 1C(6200) - 2C(6600) + 3C(7000): delta = 1 - 2 + 3 = 2


class ETFArbStrategy:
    def __init__(self, bot, threshold=15):
        self.bot = bot
        self.threshold = threshold
        self.books: Dict[str, OrderBook] = {}
        self.positions: Dict[str, int] = {p: 0 for p in COMPONENTS + [ETF, FLY]}
        self.max_position = 50
        self._last_arb: float = 0.0
        self._last_fly_arb: float = 0.0

    def on_orderbook(self, orderbook: OrderBook):
        """Feed orderbook updates and check both arb legs."""
        self.books[orderbook.product] = orderbook
        if orderbook.product in COMPONENTS + [ETF]:
            self._check_arb()
        if orderbook.product in [ETF, FLY]:
            self._check_fly_arb()

    # ------------------------------------------------------------------
    # Leg 1: ETF vs components
    # ------------------------------------------------------------------

    def _mid(self, product) -> Optional[float]:
        book = self.books.get(product)
        if book and book.buy_orders and book.sell_orders:
            return (book.buy_orders[0].price + book.sell_orders[0].price) / 2.0
        return None

    def _best_bid(self, product) -> Optional[float]:
        book = self.books.get(product)
        if book and book.buy_orders:
            return book.buy_orders[0].price
        return None

    def _best_ask(self, product) -> Optional[float]:
        book = self.books.get(product)
        if book and book.sell_orders:
            return book.sell_orders[0].price
        return None

    def _check_arb(self):
        """Check if ETF is mispriced vs sum of component mids."""
        now = time.monotonic()
        if now - self._last_arb < _ARB_COOLDOWN:
            return

        if not all(p in self.books for p in COMPONENTS + [ETF]):
            return

        component_mids = [self._mid(p) for p in COMPONENTS]
        etf_mid = self._mid(ETF)
        if any(v is None for v in component_mids + [etf_mid]):
            return

        implied_etf = sum(component_mids)
        mispricing = etf_mid - implied_etf

        if abs(mispricing) < self.threshold:
            return
        if abs(self.positions[ETF]) >= self.max_position:
            return

        if mispricing > self.threshold:
            # ETF overpriced: sell ETF at bid, buy components at ask
            etf_bid = self._best_bid(ETF)
            comp_asks = [self._best_ask(c) for c in COMPONENTS]
            if etf_bid is None or any(a is None for a in comp_asks):
                return
            realised = etf_bid - sum(comp_asks)
            if realised < self.threshold:
                return
            logger.info(
                "ARB: ETF overpriced by %.0f (realised %.0f) — sell ETF, buy components",
                mispricing, realised,
            )
            self._sell_etf_buy_components()
            self._last_arb = now

        elif mispricing < -self.threshold:
            # ETF underpriced: buy ETF at ask, sell components at bid
            etf_ask = self._best_ask(ETF)
            comp_bids = [self._best_bid(c) for c in COMPONENTS]
            if etf_ask is None or any(b is None for b in comp_bids):
                return
            realised = sum(comp_bids) - etf_ask
            if realised < self.threshold:
                return
            logger.info(
                "ARB: ETF underpriced by %.0f (realised %.0f) — buy ETF, sell components",
                abs(mispricing), realised,
            )
            self._buy_etf_sell_components()
            self._last_arb = now

    def _sell_etf_buy_components(self):
        etf_bid = self._best_bid(ETF)
        if etf_bid is None:
            return
        self.bot.send_order(OrderRequest(product=ETF, price=etf_bid, volume=1, side=Side.SELL))
        self.positions[ETF] -= 1
        for component in COMPONENTS:
            ask = self._best_ask(component)
            if ask is not None:
                self.bot.send_order(OrderRequest(product=component, price=ask, volume=1, side=Side.BUY))
                self.positions[component] += 1

    def _buy_etf_sell_components(self):
        etf_ask = self._best_ask(ETF)
        if etf_ask is None:
            return
        self.bot.send_order(OrderRequest(product=ETF, price=etf_ask, volume=1, side=Side.BUY))
        self.positions[ETF] += 1
        for component in COMPONENTS:
            bid = self._best_bid(component)
            if bid is not None:
                self.bot.send_order(OrderRequest(product=component, price=bid, volume=1, side=Side.SELL))
                self.positions[component] -= 1

    # ------------------------------------------------------------------
    # Leg 2: LON_FLY vs LON_ETF theoretical
    # ------------------------------------------------------------------

    def _check_fly_arb(self):
        """Arb LON_FLY against its theoretical value from LON_ETF mid.

        Only fires when FLY is OVERPRICED vs theoretical (consistent with our
        directional view that both ETF and FLY are above fair). We skip the
        'buy FLY' leg because our fundamental fair for LON_ETF is below the
        current market, so theoretical FLY from market ETF mid is inflated.
        """
        now = time.monotonic()
        if now - self._last_fly_arb < _FLY_ARB_COOLDOWN:
            return

        etf_mid = self._mid(ETF)
        fly_mid = self._mid(FLY)
        if etf_mid is None or fly_mid is None:
            return

        theoretical = _lon_fly_theoretical(etf_mid)
        delta = _lon_fly_delta(etf_mid)
        mispricing = fly_mid - theoretical

        # Only arb in direction: FLY overpriced vs theoretical(ETF)
        # (skip buy-FLY leg — ETF market overpriced inflates theoretical)
        if mispricing <= _FLY_ARB_THRESHOLD:
            return

        fly_pos = self.positions.get(FLY, 0)
        etf_pos = self.positions.get(ETF, 0)

        fly_bid = self._best_bid(FLY)
        if fly_bid is None:
            return
        realised = fly_bid - theoretical
        if realised < _FLY_ARB_THRESHOLD:
            return
        if fly_pos <= -self.max_position:
            return

        logger.info(
            "FLY ARB: overpriced %.0f (theoretical=%.0f, market=%.0f) — sell FLY @ %.0f",
            mispricing, theoretical, fly_mid, fly_bid,
        )
        self.bot.send_order(
            OrderRequest(product=FLY, price=fly_bid, volume=1, side=Side.SELL)
        )
        self.positions[FLY] = fly_pos - 1
        # Delta hedge: buy delta units of ETF (reduce short if delta > 0)
        if delta > 0 and etf_pos + delta <= self.max_position:
            etf_ask = self._best_ask(ETF)
            if etf_ask is not None:
                self.bot.send_order(
                    OrderRequest(product=ETF, price=etf_ask, volume=delta, side=Side.BUY)
                )
                self.positions[ETF] = etf_pos + delta
        self._last_fly_arb = now

    # ------------------------------------------------------------------
    # Utilities
    # ------------------------------------------------------------------

    def sync_positions(self, exchange_positions: Dict[str, int]):
        """Overwrite local position tracking with exchange truth."""
        for product, pos in exchange_positions.items():
            if product in self.positions:
                self.positions[product] = pos

    def status(self):
        """Print current arb status."""
        component_mids = [self._mid(p) for p in COMPONENTS]
        etf_mid = self._mid(ETF)
        fly_mid = self._mid(FLY)

        if all(v is not None for v in component_mids + [etf_mid]):
            implied = sum(component_mids)
            print(
                f"  [ETF ARB] ETF={etf_mid:.0f}  implied={implied:.0f}  "
                f"mispricing={etf_mid - implied:+.0f}  positions={self.positions}"
            )
        else:
            print("  [ETF ARB] Waiting for orderbooks...")

        if etf_mid is not None and fly_mid is not None:
            theoretical = _lon_fly_theoretical(etf_mid)
            delta = _lon_fly_delta(etf_mid)
            print(
                f"  [FLY ARB] FLY={fly_mid:.0f}  theoretical={theoretical:.0f}  "
                f"mispricing={fly_mid - theoretical:+.0f}  delta={delta}  "
                f"fly_pos={self.positions.get(FLY, 0)}"
            )
