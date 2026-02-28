"""
cmi_stub.py — Stub implementation of the CMI exchange API.

Used when the real `cmi_api` package is not installed.
Drop the real package in (pip install cmi_api) and bot.py will automatically
use it instead of this file.

Provides: BaseBot, OrderRequest, Side, OrderBook, Order
"""

import threading
import time
import random
import logging
from enum import Enum
from dataclasses import dataclass, field
from typing import List, Optional, Dict

logger = logging.getLogger(__name__)


# ----------------------------------------------------------------------
# Types
# ----------------------------------------------------------------------

class Side(Enum):
    BUY = "BUY"
    SELL = "SELL"


@dataclass
class Order:
    """A single level in an order book."""
    price: int
    volume: int


@dataclass
class OrderBook:
    """Snapshot of one product's order book."""
    product: str
    buy_orders: List[Order] = field(default_factory=list)   # best bid first
    sell_orders: List[Order] = field(default_factory=list)   # best ask first

    def best_bid(self) -> Optional[int]:
        return self.buy_orders[0].price if self.buy_orders else None

    def best_ask(self) -> Optional[int]:
        return self.sell_orders[0].price if self.sell_orders else None

    def mid(self) -> Optional[float]:
        b, a = self.best_bid(), self.best_ask()
        if b is not None and a is not None:
            return (b + a) / 2.0
        return None


@dataclass
class OrderRequest:
    """An order to send to the exchange."""
    product: str
    price: int
    volume: int
    side: Side


# ----------------------------------------------------------------------
# BaseBot — stub that simulates exchange connection
# Replace with real cmi_api.BaseBot when available
# ----------------------------------------------------------------------

class BaseBot:
    """
    Stub BaseBot. Override on_orderbook() and on_trades() in your subclass.
    When the real cmi_api is available, just change the import.
    """

    def __init__(self, exchange_url: str, username: str, password: str):
        self.exchange_url = exchange_url
        self.username = username
        self.password = password
        self._running = False
        self._thread = None
        self._positions: Dict[str, int] = {}
        self._active_orders: List[dict] = []
        logger.info(f"Bot created for {exchange_url} as {username}")

    def start(self):
        """Start the bot (connect to exchange)."""
        self._running = True
        logger.info("Bot started — connecting to exchange...")
        print(f"[BOT] Connected to {self.exchange_url} as {self.username}")
        print("[BOT] Waiting for orderbook updates...")

    def stop(self):
        """Stop the bot."""
        self._running = False
        logger.info("Bot stopped.")
        print("[BOT] Stopped.")

    def send_order(self, order: OrderRequest) -> Optional[str]:
        """Send an order to the exchange. Returns order ID."""
        order_id = f"ORD-{random.randint(10000, 99999)}"
        logger.info(f"ORDER SENT: {order.side.value} {order.volume}x {order.product} @ {order.price} (id={order_id})")
        print(f"  → {order.side.value} {order.volume}x {order.product} @ {order.price}")
        return order_id

    def cancel_order(self, order_id: str):
        """Cancel an order by ID."""
        logger.info(f"ORDER CANCELLED: {order_id}")

    def cancel_all_orders(self, product: str = None):
        """Cancel all orders, optionally for a specific product."""
        if product:
            logger.info(f"CANCELLED ALL orders for {product}")
        else:
            logger.info("CANCELLED ALL orders")

    # Override these in your subclass:
    def on_orderbook(self, orderbook: OrderBook):
        """Called when an orderbook update is received."""
        pass

    def on_trades(self, trades: List[dict]):
        """Called when trades occur."""
        pass
