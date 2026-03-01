"""
cmi_stub.py — Stub matching the bot_template API from the IMC challenge.

Used when the real bot_template.py is not present.
Drop bot_template.py in the project root and bot.py will use it automatically.

Provides: BaseBot, OrderBook, Order, OrderRequest, OrderResponse, Trade, Side, Product
"""

import logging
import random
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional, Dict

logger = logging.getLogger(__name__)


# ----------------------------------------------------------------------
# Types  (mirror bot_template exactly)
# ----------------------------------------------------------------------

class Side(Enum):
    BUY = "BUY"
    SELL = "SELL"


@dataclass
class Order:
    """A single level in an order book."""
    price: int
    volume: int
    own_volume: int = 0


@dataclass
class OrderBook:
    """Snapshot of one product's order book."""
    product: str
    tick_size: int = 1
    buy_orders: List[Order] = field(default_factory=list)   # best bid first
    sell_orders: List[Order] = field(default_factory=list)  # best ask first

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
    side: Side
    volume: int


@dataclass
class OrderResponse:
    """Response from a sent order."""
    id: str
    product: str
    price: int
    side: Side
    volume: int
    filled: int = 0


@dataclass
class Trade:
    """A trade fill (callback from the exchange)."""
    product: str
    price: int
    volume: int
    buyer: str = ""
    seller: str = ""


@dataclass
class Product:
    """Exchange product metadata."""
    symbol: str
    tickSize: int = 1
    startingPrice: int = 0
    contractSize: int = 1


# ----------------------------------------------------------------------
# BaseBot — stub that mirrors the bot_template.BaseBot interface
# ----------------------------------------------------------------------

class BaseBot:
    """
    Stub BaseBot. Override on_orderbook() and on_trades() in your subclass.
    Replace with real bot_template when available.
    """

    def __init__(self, exchange_url: str, username: str, password: str):
        self.exchange_url = exchange_url
        self.username = username
        self.password = password
        self._running = False
        self._positions: Dict[str, int] = {}
        logger.info("Bot created for %s as %s", exchange_url, username)

    def start(self):
        """Start the SSE stream / connect to exchange."""
        self._running = True
        logger.info("Bot started (stub) — not actually connected to exchange")
        print(f"[BOT][STUB] Would connect to {self.exchange_url} as {self.username}")

    def stop(self):
        """Stop the bot."""
        self._running = False
        logger.info("Bot stopped.")

    def get_products(self) -> List[Product]:
        """Return available products (stub returns hardcoded list)."""
        symbols = [
            "TIDE_SPOT", "TIDE_SWING", "WX_SPOT", "WX_SUM",
            "LHR_COUNT", "LHR_INDEX", "LON_ETF", "LON_FLY",
        ]
        return [Product(symbol=s, tickSize=1, startingPrice=0, contractSize=1) for s in symbols]

    def get_orderbook(self, symbol: str) -> OrderBook:
        """Return an empty orderbook (stub)."""
        return OrderBook(product=symbol)

    def get_orders(self) -> List[dict]:
        """Return active orders (stub returns empty list)."""
        return []

    def get_positions(self) -> Dict[str, int]:
        """Return current positions."""
        return dict(self._positions)

    def send_order(self, order: OrderRequest) -> Optional[OrderResponse]:
        """Send an order to the exchange. Returns an OrderResponse."""
        order_id = f"ORD-{random.randint(10000, 99999)}"
        logger.info(
            "ORDER SENT (stub): %s %sx %s @ %s (id=%s)",
            order.side.value, order.volume, order.product, order.price, order_id,
        )
        return OrderResponse(
            id=order_id,
            product=order.product,
            price=order.price,
            side=order.side,
            volume=order.volume,
            filled=0,
        )

    def send_orders(self, orders: List[OrderRequest]) -> List[Optional[OrderResponse]]:
        """Send multiple orders in one call."""
        return [self.send_order(o) for o in orders]

    def cancel_order(self, order_id: str):
        """Cancel an order by ID."""
        logger.info("ORDER CANCELLED (stub): %s", order_id)

    def cancel_all_orders(self):
        """Cancel all resting orders."""
        logger.info("CANCELLED ALL orders (stub)")

    # Override these in your subclass:
    def on_orderbook(self, orderbook: OrderBook):
        """Called when an orderbook update is received."""
        pass

    def on_trades(self, _trade: Trade):
        """Called when you trade (one Trade object per fill)."""
        pass
