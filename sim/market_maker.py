"""Market-making bots: they post a bid and an ask every tick and try to earn
the spread while not getting stuck with a big position.

All three share the same bookkeeping (cash, inventory, P&L, position limit).
They only differ in WHERE they put their quotes:

FixedSpreadMM        bid = p - h,             ask = p + h
InventorySkewMM      center = p - k*q,        bid/ask = center -/+ h
AvellanedaStoikovMM  r = p - q*gamma*sigma^2*(T-t)              (reservation price)
                     spread = gamma*sigma^2*(T-t) + (2/gamma)*ln(1 + gamma/kappa)
                     bid/ask = r -/+ spread/2

p = public price, q = inventory (+ long, - short), t = current tick, T = last tick.
"""
import math

from engine.order import Side


class MarketMaker:
    def __init__(self, size: int = 1, max_position: int = 20):
        self.size = size
        self.max_position = max_position
        self.inventory = 0
        self.cash = 0.0

    # --- bookkeeping ---------------------------------------------------
    def on_fill(self, side: Side, price: int, qty: int) -> None:
        if side == Side.BUY:
            self.inventory += qty
            self.cash -= price * qty
        else:
            self.inventory -= qty
            self.cash += price * qty

    def pnl(self, mark_price: float) -> float:
        """Mark-to-market P&L in cents: cash plus what the inventory is worth now."""
        return self.cash + self.inventory * mark_price

    # --- quoting -------------------------------------------------------
    def raw_quotes(self, t: int, price: float, n_ticks: int) -> tuple[float, float]:
        raise NotImplementedError

    def quotes(self, t: int, price: float, n_ticks: int) -> tuple[int | None, int | None]:
        """Integer bid/ask, with position limits applied. None = don't quote that side."""
        raw_bid, raw_ask = self.raw_quotes(t, price, n_ticks)
        bid, ask = math.floor(raw_bid), math.ceil(raw_ask)
        if ask <= bid:                      # never cross yourself
            ask = bid + 1
        if self.inventory + self.size > self.max_position:
            bid = None                      # too long: stop buying
        if self.inventory - self.size < -self.max_position:
            ask = None                      # too short: stop selling
        return bid, ask


class FixedSpreadMM(MarketMaker):
    name = "fixed"

    def __init__(self, half_spread: float = 2.0, **kw):
        super().__init__(**kw)
        self.half_spread = half_spread

    def raw_quotes(self, t, price, n_ticks):
        return price - self.half_spread, price + self.half_spread


class InventorySkewMM(MarketMaker):
    name = "skew"

    def __init__(self, half_spread: float = 2.0, skew: float = 0.5, **kw):
        super().__init__(**kw)
        self.half_spread = half_spread
        self.skew = skew

    def raw_quotes(self, t, price, n_ticks):
        center = price - self.skew * self.inventory   # long -> quote lower to sell it off
        return center - self.half_spread, center + self.half_spread


class AvellanedaStoikovMM(MarketMaker):
    name = "avellaneda_stoikov"

    def __init__(self, gamma: float = 0.00025, kappa: float = 0.57, sigma: float = 2.0, **kw):
        super().__init__(**kw)
        self.gamma = gamma    # risk aversion: higher = hates inventory more
        self.kappa = kappa    # how fast fill chance drops as you quote further away
        self.sigma = sigma    # volatility per tick (cents)

    def reservation_price(self, t, price, n_ticks):
        time_left = n_ticks - t
        return price - self.inventory * self.gamma * self.sigma ** 2 * time_left

    def optimal_spread(self, t, n_ticks):
        time_left = n_ticks - t
        g = self.gamma
        return g * self.sigma ** 2 * time_left + (2 / g) * math.log(1 + g / self.kappa)

    def raw_quotes(self, t, price, n_ticks):
        r = self.reservation_price(t, price, n_ticks)
        half = self.optimal_spread(t, n_ticks) / 2
        return r - half, r + half
