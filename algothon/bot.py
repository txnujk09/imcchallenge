"""
bot.py — Main trading bot for IMC Algothon IMCity Challenge.

Combines all strategies:
  1. ETF Arbitrage (highest priority — Group A = 4x points)
  2. Market Making with data edge
  3. Directional trading on LON_FLY and cumulative markets

Usage:
  python -m algothon.bot              # Dry-run (no orders sent)
  python -m algothon.bot --live       # Connect to exchange and trade
"""

import sys
import time
import threading
import logging
from datetime import datetime

# Try real bot_template first, fall back to stub
try:
    from bot_template import BaseBot, OrderRequest, Side, OrderBook, Trade, Order, OrderResponse, Product
    USING_REAL_API = True
    print("[BOT] Using real bot_template package")
except ImportError:
    from algothon.cmi_stub import BaseBot, OrderRequest, Side, OrderBook, Trade, Order, OrderResponse, Product
    USING_REAL_API = False
    print("[BOT] bot_template not found — using stub (place bot_template.py in project root to trade live)")

from algothon.config import EXCHANGE_URL, PASSWORD, POLL_INTERVAL, USERNAME
from algothon.fair_values import FairValueEngine
from algothon.strategies.directional import DirectionalStrategy
from algothon.strategies.etf_arb import ETFArbStrategy
from algothon.strategies.market_maker import MarketMakerStrategy

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


class AlgothonBot(BaseBot):
    """Main bot that routes orderbook updates to all strategies."""

    def __init__(self, exchange_url, username, password, dry_run=False):
        super().__init__(exchange_url, username, password)
        self.dry_run = dry_run

        self.fv_engine = FairValueEngine()
        self.etf_arb = ETFArbStrategy(self, threshold=15)
        self.market_maker = MarketMakerStrategy(self, self.fv_engine)
        self.directional = DirectionalStrategy(self, self.fv_engine)

        self._data_thread = None
        self._running_data = False

        # Global rate limiter: max 1 request per second across all API calls
        self._rate_lock = threading.Lock()
        self._last_request_t: float = 0.0
        self._min_req_interval = 1.1  # slightly over 1s to stay safely under limit

    def sync_positions(self):
        """Pull current positions from the exchange and update all strategies."""
        if self.dry_run:
            return
        try:
            positions = self.get_positions()
            self.market_maker.sync_positions(positions)
            self.directional.sync_positions(positions)
            self.etf_arb.sync_positions(positions)
            logger.info("Positions synced from exchange: %s", positions)
        except Exception as exc:
            logger.warning("Could not sync positions: %s", exc)

    def _rate_limit(self):
        """Block until it's safe to send the next API request."""
        with self._rate_lock:
            now = time.monotonic()
            wait = self._min_req_interval - (now - self._last_request_t)
            if wait > 0:
                time.sleep(wait)
            self._last_request_t = time.monotonic()

    def send_order(self, order: OrderRequest):
        """Override to add dry-run mode, rate limiting, and logging."""
        if self.dry_run:
            print(
                f"  [DRY RUN] Would {order.side.value} {order.volume}x "
                f"{order.product} @ {order.price}"
            )
            return None
        self._rate_limit()
        logger.info(
            "ORDER: %s %sx %s @ %s",
            order.side.value,
            order.volume,
            order.product,
            order.price,
        )
        return super().send_order(order)

    def cancel_all_orders(self, product=None):
        """Cancel all orders, optionally filtered to a single product."""
        if self.dry_run:
            return
        if product:
            # Fetch only orders for this product, then cancel each (rate-limited)
            self._rate_limit()
            orders = self.get_orders(product=product)
            for o in orders:
                self._rate_limit()
                self.cancel_order(o["id"])
        else:
            self._rate_limit()
            super().cancel_all_orders()

    def on_orderbook(self, orderbook: OrderBook):
        """Route orderbook updates to all strategies."""
        try:
            self.etf_arb.on_orderbook(orderbook)
            self.market_maker.on_orderbook(orderbook)  # A-S MM for WX_SUM + LHR_INDEX
            self.directional.on_orderbook(orderbook)
        except Exception as exc:
            logger.error("Error processing orderbook for %s: %s", orderbook.product, exc)

    def on_trades(self, trade: Trade):
        """Log fills and update positions."""
        try:
            product = trade.product
            price = trade.price
            volume = trade.volume
            # Determine side from buyer/seller field (bot_template Trade)
            side = "BUY" if getattr(trade, "buyer", None) == self.username else "SELL"
            logger.info("TRADE: %s %sx %s @ %s", side, volume, product, price)
            self.market_maker.on_trade(product, side, price, volume)
        except Exception as exc:
            logger.error("Error processing trade: %s", exc)

    def start_data_feeds(self):
        """Start background thread to periodically update fair values."""
        self._running_data = True
        self._data_thread = threading.Thread(target=self._data_loop, daemon=True)
        self._data_thread.start()

    def _poll_orderbooks(self):
        """Fetch current orderbooks and trigger strategies — fallback when SSE is quiet."""
        if self.dry_run:
            return
        products = [
            "TIDE_SPOT", "TIDE_SWING", "WX_SPOT", "WX_SUM",
            "LHR_COUNT", "LHR_INDEX", "LON_ETF", "LON_FLY",
        ]
        for product in products:
            try:
                self._rate_limit()
                ob = self.get_orderbook(product)
                self.on_orderbook(ob)
            except Exception as exc:
                logger.warning("Poll orderbook failed for %s: %s", product, exc)

    def _data_loop(self):
        """Periodically fetch live data, update fair values, and poll orderbooks."""
        while self._running_data:
            try:
                # Re-sync positions from exchange every cycle to keep tracking accurate
                if not self.dry_run:
                    self.sync_positions()

                logger.info("Updating fair values from live data...")
                vals = self.fv_engine.update_all()

                print(f"\n{'=' * 50}")
                print(f"FAIR VALUES @ {datetime.now().strftime('%H:%M:%S')}")
                print(f"{'=' * 50}")
                for product in [
                    "TIDE_SPOT",
                    "TIDE_SWING",
                    "WX_SPOT",
                    "WX_SUM",
                    "LHR_COUNT",
                    "LHR_INDEX",
                    "LON_ETF",
                    "LON_FLY",
                ]:
                    value = vals.get(product)
                    if value is not None:
                        print(f"  {product:>12}: {value:>8.0f}")
                    else:
                        print(f"  {product:>12}: ---")

                print()
                self.etf_arb.status()
                self.market_maker.status()
                self.directional.status()
                print()

                # Active polling: trigger strategies even when SSE is quiet
                self._poll_orderbooks()

            except Exception as exc:
                logger.error("Data feed error: %s", exc)

            time.sleep(POLL_INTERVAL)

    def stop_data_feeds(self):
        self._running_data = False


def main():
    live_mode = "--live" in sys.argv
    explicit_dry_run = "--dry-run" in sys.argv
    if live_mode and explicit_dry_run:
        raise SystemExit("Choose either --live or --dry-run, not both.")

    dry_run = not live_mode

    if live_mode and not USING_REAL_API:
        raise SystemExit(
            "Live trading requires bot_template.py.\n"
            "Place bot_template.py in the project root (next to the algothon/ folder) and retry."
        )

    if dry_run:
        print("\n" + "=" * 50)
        print("DRY RUN MODE — no orders will be sent")
        print("Run with --live to connect to the exchange.")
        print("=" * 50 + "\n")

    print(f"Connecting to {EXCHANGE_URL} as {USERNAME}...")

    bot = AlgothonBot(EXCHANGE_URL, USERNAME, PASSWORD, dry_run=dry_run)

    try:
        bot.start_data_feeds()
        time.sleep(3)
        if live_mode:
            bot.sync_positions()
            bot.start()

        print("\n[BOT] Running. Press Ctrl+C to stop.\n")
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[BOT] Shutting down...")
    finally:
        bot.stop_data_feeds()
        if live_mode:
            bot.stop()
        print("[BOT] Done.")


if __name__ == "__main__":
    main()
