"""The traders who send orders into the exchange.

NoiseTrader     trades for reasons unrelated to price (hedging, rebalancing,
                needing cash). Random side. On average neither wins nor loses
                against fair value, so market makers earn the spread from them.
InformedTrader  knows the true price before the market does. Only trades when
                the best quote is wrong by more than `edge` cents, so every
                trade it makes is profitable for it and a loss for whoever is
                on the other side. This is ADVERSE SELECTION (Glosten-Milgrom).
"""
from dataclasses import dataclass

import numpy as np

from engine.order import Side


@dataclass
class OrderIntent:
    """What a trader wants to do. The simulation turns it into a real order."""
    side: Side
    qty: int
    price: int | None = None   # None = market order


class NoiseTrader:
    def __init__(self, rng: np.random.Generator, min_offset: int = 2, max_offset: int = 8):
        self.rng = rng
        self.min_offset = min_offset
        self.max_offset = max_offset

    def market_order(self) -> OrderIntent:
        side = Side.BUY if self.rng.random() < 0.5 else Side.SELL
        return OrderIntent(side, qty=1)

    def limit_order(self, public_price: float) -> OrderIntent:
        """A resting order a few cents away from the public price."""
        side = Side.BUY if self.rng.random() < 0.5 else Side.SELL
        offset = int(self.rng.integers(self.min_offset, self.max_offset + 1))
        center = round(public_price)
        price = center - offset if side == Side.BUY else center + offset
        return OrderIntent(side, qty=1, price=max(price, 1))


class InformedTrader:
    def __init__(self, edge: float = 0.0):
        self.edge = edge

    def decide(self, true_value: float, best_bid: int | None, best_ask: int | None) -> OrderIntent | None:
        if best_ask is not None and true_value - best_ask > self.edge:
            return OrderIntent(Side.BUY, qty=1)    # ask is too cheap: buy it
        if best_bid is not None and best_bid - true_value > self.edge:
            return OrderIntent(Side.SELL, qty=1)   # bid is too rich: sell to it
        return None
