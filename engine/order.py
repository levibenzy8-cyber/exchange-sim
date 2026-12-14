"""The two basic records the exchange works with: an Order and a Trade.

Prices are whole numbers of ticks (cents), never floats. 0.1 + 0.2 != 0.3 in
floating point, and an exchange can't afford "almost equal" prices.
"""
from dataclasses import dataclass
from enum import Enum


class Side(Enum):
    BUY = "buy"
    SELL = "sell"


@dataclass
class Order:
    order_id: int
    side: Side
    price: int       # in cents, e.g. 10150 means $101.50
    qty: int         # shares still waiting to trade (shrinks on partial fills)
    timestamp: int   # arrival order: smaller = earlier = higher time priority


@dataclass(frozen=True)
class Trade:
    buy_order_id: int
    sell_order_id: int
    price: int       # always the RESTING order's price
    qty: int
