"""Runs the market tick by tick.

One tick, in order:
  1. public_price = the fair value as of LAST tick (everyone can see this)
  2. old noise limit orders expire; the background dealer refreshes its wide quotes
  3. the market maker (if any) updates its bid/ask around public_price
  4. maybe a noise trader posts a new limit order
  5. the fair value moves (only informed traders see the new value)
  6. one taker arrives: informed with probability `informed_share`, else noise
  7. record mid, spread, fair value and the market maker's position and P&L

Step 5 before step 6 is the whole game: informed traders act on news the
market maker hasn't seen yet, so they pick off stale quotes.
"""
from dataclasses import dataclass, field

import numpy as np

from engine.order import Side, Trade
from engine.order_book import OrderBook
from sim.fair_value import FairValue
from sim.traders import InformedTrader, NoiseTrader, OrderIntent


@dataclass
class SimConfig:
    n_ticks: int = 1000
    start_price: float = 10_000      # cents ($100.00)
    sigma: float = 2.0               # fair value std dev per tick, in cents
    informed_share: float = 0.10     # chance each taker is informed
    noise_limit_prob: float = 0.5    # chance per tick a noise limit order arrives
    noise_order_ttl: int = 20        # noise limit orders are cancelled after this many ticks
    background_width: int = 10       # background dealer quotes public price +/- this
    background_qty: int = 1_000
    seed: int = 0


@dataclass
class SimResult:
    fair: list[float] = field(default_factory=list)
    mid: list[float] = field(default_factory=list)
    spread: list[int] = field(default_factory=list)
    mm_pnl: list[float] = field(default_factory=list)
    mm_inventory: list[int] = field(default_factory=list)
    mm_fills: int = 0
    informed_trades: int = 0
    noise_trades: int = 0
    trades: list[Trade] = field(default_factory=list)


class Simulation:
    def __init__(self, config: SimConfig, market_maker=None):
        self.cfg = config
        self.rng = np.random.default_rng(config.seed)
        self.book = OrderBook()
        self.fair = FairValue(config.start_price, config.sigma, self.rng)
        self.noise = NoiseTrader(self.rng)
        self.informed = InformedTrader()
        self.mm = market_maker
        self._next_id = 0
        self.mm_order_ids: dict[Side, int | None] = {Side.BUY: None, Side.SELL: None}
        self.background_ids: list[int] = []
        self.noise_orders: list[tuple[int, int]] = []   # (order_id, tick posted)

    # ---------------------------------------------------------------- #
    def run(self) -> SimResult:
        res = SimResult()
        for t in range(self.cfg.n_ticks):
            self.tick(t, res)
        return res

    def tick(self, t: int, res: SimResult) -> None:
        public_price = self.fair.value

        self._expire_noise_orders(t)
        self._refresh_background(public_price)
        if self.mm is not None:
            self._update_mm_quotes(t, public_price, res)

        if self.rng.random() < self.cfg.noise_limit_prob:
            intent = self.noise.limit_order(public_price)
            oid = self._submit(intent, res)
            if oid in self.book.orders:
                self.noise_orders.append((oid, t))

        true_value = self.fair.step()

        if self.rng.random() < self.cfg.informed_share:
            intent = self.informed.decide(true_value, self.book.best_bid(), self.book.best_ask())
            if intent is not None:
                self._submit(intent, res)
                res.informed_trades += 1
        else:
            self._submit(self.noise.market_order(), res)
            res.noise_trades += 1

        bid, ask = self.book.best_bid(), self.book.best_ask()
        res.fair.append(true_value)
        res.mid.append((bid + ask) / 2)
        res.spread.append(ask - bid)
        if self.mm is not None:
            res.mm_pnl.append(self.mm.pnl(true_value))
            res.mm_inventory.append(self.mm.inventory)

    # ---------------------------------------------------------------- #
    def _new_id(self) -> int:
        self._next_id += 1
        return self._next_id

    def _submit(self, intent: OrderIntent, res: SimResult) -> int:
        oid = self._new_id()
        if intent.price is None:
            trades = self.book.add_market_order(oid, intent.side, intent.qty)
        else:
            trades = self.book.add_limit_order(oid, intent.side, intent.price, intent.qty)
        self._record_trades(trades, res)
        return oid

    def _record_trades(self, trades: list[Trade], res: SimResult) -> None:
        res.trades.extend(trades)
        if self.mm is None:
            return
        for tr in trades:
            if tr.buy_order_id == self.mm_order_ids[Side.BUY]:
                self.mm.on_fill(Side.BUY, tr.price, tr.qty)
                res.mm_fills += 1
            if tr.sell_order_id == self.mm_order_ids[Side.SELL]:
                self.mm.on_fill(Side.SELL, tr.price, tr.qty)
                res.mm_fills += 1

    def _expire_noise_orders(self, t: int) -> None:
        keep = []
        for oid, posted in self.noise_orders:
            if t - posted >= self.cfg.noise_order_ttl:
                self.book.cancel(oid)
            elif oid in self.book.orders:
                keep.append((oid, posted))
        self.noise_orders = keep

    def _refresh_background(self, public_price: float) -> None:
        """A big, slow dealer far from the price, so the book is never empty."""
        for oid in self.background_ids:
            self.book.cancel(oid)
        center = round(public_price)
        w, q = self.cfg.background_width, self.cfg.background_qty
        bid_id, ask_id = self._new_id(), self._new_id()
        self.book.add_limit_order(bid_id, Side.BUY, center - w, q)
        self.book.add_limit_order(ask_id, Side.SELL, center + w, q)
        self.background_ids = [bid_id, ask_id]

    def _update_mm_quotes(self, t: int, public_price: float, res: SimResult) -> None:
        """Ask the bot for new quotes. If a quote's price didn't change, leave the
        existing order alone so it keeps its place in line (time priority)."""
        bid, ask = self.mm.quotes(t, public_price, self.cfg.n_ticks)
        for side, price in ((Side.BUY, bid), (Side.SELL, ask)):
            old_id = self.mm_order_ids[side]
            old = self.book.orders.get(old_id) if old_id is not None else None
            if old is not None and price == old.price and old.qty == self.mm.size:
                continue
            if old is not None:
                self.book.cancel(old_id)
            self.mm_order_ids[side] = None
            if price is not None:
                oid = self._new_id()
                self.mm_order_ids[side] = oid
                trades = self.book.add_limit_order(oid, side, price, self.mm.size)
                self._record_trades(trades, res)
