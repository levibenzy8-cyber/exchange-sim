"""A limit order book with price-time priority.

How the book is stored (see DESIGN.md for why):
    self.bids   dict: price -> deque of resting BUY orders at that price (oldest first)
    self.asks   dict: price -> deque of resting SELL orders at that price (oldest first)
    self.orders dict: order_id -> Order, for every order currently resting in the book

Big-O (L = number of price levels on a side, k = orders at one price):
    add (no cross)   O(L)  because best price is found with max()/min()
    match one fill   O(L)
    cancel           O(k)  deque.remove scans that one price level
    best_bid/ask     O(L)
"""
from collections import deque

from engine.order import Order, Side, Trade


class OrderBook:
    def __init__(self):
        self.bids: dict[int, deque[Order]] = {}
        self.asks: dict[int, deque[Order]] = {}
        self.orders: dict[int, Order] = {}
        self._clock = 0  # goes up by 1 for every new order -> its timestamp

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def add_limit_order(self, order_id: int, side: Side, price: int, qty: int) -> list[Trade]:
        """Trade as much as possible at `price` or better, then rest the leftover."""
        if price <= 0:
            raise ValueError("price must be positive")
        order = self._new_order(order_id, side, price, qty)
        trades = self._match(order, limit_price=price)
        if order.qty > 0:          # something left over -> it waits in the book
            self._rest(order)
        return trades

    def add_market_order(self, order_id: int, side: Side, qty: int) -> list[Trade]:
        """Trade immediately at any price. Whatever can't fill is dropped."""
        order = self._new_order(order_id, side, price=0, qty=qty)
        return self._match(order, limit_price=None)

    def best_bid(self) -> int | None:
        """Highest price any buyer is waiting at, or None if there are no bids."""
        return max(self.bids) if self.bids else None

    def best_ask(self) -> int | None:
        """Lowest price any seller is waiting at, or None if there are no asks."""
        return min(self.asks) if self.asks else None

    def cancel(self, order_id: int) -> bool:
        """Remove a resting order. True if removed, False if it wasn't in the book
        (unknown id, or it already fully traded)."""
        order = self.orders.pop(order_id, None)
        if order is None:
            return False
        side_book = self._side_book(order.side)
        level = side_book[order.price]
        level.remove(order)
        if not level:                       # never leave an empty price level,
            del side_book[order.price]      # or best_bid/best_ask would lie
        return True

    # ------------------------------------------------------------------ #
    # Internals
    # ------------------------------------------------------------------ #
    def _new_order(self, order_id: int, side: Side, price: int, qty: int) -> Order:
        if qty <= 0:
            raise ValueError("qty must be positive")
        if order_id in self.orders:
            raise ValueError(f"order id {order_id} is already in the book")
        self._clock += 1
        return Order(order_id, side, price, qty, timestamp=self._clock)

    def _side_book(self, side: Side) -> dict[int, deque[Order]]:
        return self.bids if side == Side.BUY else self.asks

    def _rest(self, order: Order) -> None:
        """Put `order` at the BACK of the line for its price (it's the newest)."""
        self._side_book(order.side).setdefault(order.price, deque()).append(order)
        self.orders[order.order_id] = order

    def _match(self, incoming: Order, limit_price: int | None) -> list[Trade]:
        """Trade `incoming` against the OTHER side of the book.

        limit_price = worst price `incoming` accepts (None = market order, any price).
        """
        trades: list[Trade] = []
        is_buy = incoming.side == Side.BUY
        other = self.asks if is_buy else self.bids   # a buyer trades with sellers

        while incoming.qty > 0 and other:
            # 1. PRICE priority: best price on the other side
            best_price = min(other) if is_buy else max(other)

            # 2. Stop if that price is worse than the incoming order allows
            if limit_price is not None:
                too_expensive = is_buy and best_price > limit_price
                too_cheap = (not is_buy) and best_price < limit_price
                if too_expensive or too_cheap:
                    break

            # 3. TIME priority: oldest order at that price is at the front
            level = other[best_price]
            resting = level[0]

            # 4. Trade the smaller of the two sizes, at the RESTING price
            qty = min(resting.qty, incoming.qty)
            buyer, seller = (incoming, resting) if is_buy else (resting, incoming)
            trades.append(Trade(buyer.order_id, seller.order_id, best_price, qty))
            resting.qty -= qty
            incoming.qty -= qty

            # 5. Clean up anything that is now fully filled
            if resting.qty == 0:
                level.popleft()
                del self.orders[resting.order_id]
                if not level:
                    del other[best_price]

        return trades
