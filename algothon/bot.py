"""
bot.py — Main trading bot for IMC Algothon IMCity Challenge.

Combines all strategies:
  1. ETF Arbitrage (highest priority — Group A = 4x points)
  2. Market Making with data edge
  3. Directional trading on LON_FLY and cumulative markets

Usage:
  python bot.py              # Run with real exchange
  python bot.py --dry-run    # Print what it would do without trading
"""

import sys
import time
import threading
import logging
from datetime import datetime

# Try real API first, fall back to stub
try:
    from cmi_api import BaseBot, OrderRequest, Side, OrderBook
    print("[BOT] Using real cmi_api package")
except ImportError:
    from algothon.cmi_stub import BaseBot, OrderRequest, Side, OrderBook
    print("[BOT] Using stub cmi_api (replace with real package)")

from algothon.config import EXCHANGE_URL, USERNAME, PASSWORD, POLL_INTERVAL
from fair_values import FairValueEngine
from strategies.etf_arb import ETFArbStrategy
from strategies.market_maker import MarketMakerStrategy
from strategies.directional import DirectionalStrategy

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

    def send_order(self, order: OrderRequest):
        """Override to add dry-run mode and logging."""
        if self.dry_run:
            print(
                f"  [DRY RUN] Would {order.side.value} {order.volume}x "
                f"{order.product} @ {order.price}"
            )
            return None
        logger.info(
            "ORDER: %s %sx %s @ %s",
            order.side.value,
            order.volume,
            order.product,
            order.price,
        )
        return super().send_order(order)

    def on_orderbook(self, orderbook: OrderBook):
        """Route orderbook updates to all strategies."""
        try:
            self.etf_arb.on_orderbook(orderbook)
            self.market_maker.on_orderbook(orderbook)
            self.directional.on_orderbook(orderbook)
        except Exception as exc:
            logger.error("Error processing orderbook for %s: %s", orderbook.product, exc)

    def on_trades(self, trades: list):
        """Log trades and update positions."""
        for trade in trades:
            product = trade.get("product", "?")
            price = trade.get("price", 0)
            volume = trade.get("volume", 0)
            side = trade.get("side", "?")
            logger.info("TRADE: %s %sx %s @ %s", side, volume, product, price)
            self.market_maker.on_trade(product, side, price, volume)

    def start_data_feeds(self):
        """Start background thread to periodically update fair values."""
        self._running_data = True
        self._data_thread = threading.Thread(target=self._data_loop, daemon=True)
        self._data_thread.start()

    def _data_loop(self):
        """Periodically fetch live data and update fair values."""
        while self._running_data:
            try:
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
            except Exception as exc:
                logger.error("Data feed error: %s", exc)

            time.sleep(POLL_INTERVAL)

    def stop_data_feeds(self):
        self._running_data = False


def main():
    dry_run = "--dry-run" in sys.argv

    if dry_run:
        print("\n" + "=" * 50)
        print("DRY RUN MODE — no orders will be sent")
        print("=" * 50 + "\n")

    print(f"Connecting to {EXCHANGE_URL} as {USERNAME}...")

    bot = AlgothonBot(EXCHANGE_URL, USERNAME, PASSWORD, dry_run=dry_run)

    try:
        bot.start_data_feeds()
        time.sleep(3)
        bot.start()

        print("\n[BOT] Running. Press Ctrl+C to stop.\n")
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[BOT] Shutting down...")
    finally:
        bot.stop_data_feeds()
        bot.stop()
        print("[BOT] Done.")


if __name__ == "__main__":
    main()
