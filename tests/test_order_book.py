"""Tests for the order book, grouped by the step you're on.

Run one step at a time, for example:  pytest -k step1 -v
Run everything:                        pytest -v
"""
import pytest

from engine.order import Side, Trade
from engine.order_book import OrderBook

BUY, SELL = Side.BUY, Side.SELL


# ---------- Step 1: best_bid / best_ask ----------

def test_step1_empty_book_has_no_best_prices():
    book = OrderBook()
    assert book.best_bid() is None
    assert book.best_ask() is None


def test_step1_best_bid_is_highest_and_best_ask_is_lowest():
    book = OrderBook()
    book.add_limit_order(1, BUY, 99, 5)
    book.add_limit_order(2, BUY, 100, 5)
    book.add_limit_order(3, SELL, 103, 5)
    book.add_limit_order(4, SELL, 102, 5)
    assert book.best_bid() == 100
    assert book.best_ask() == 102


# ---------- Step 2: resting orders that don't cross ----------

def test_step2_non_crossing_orders_rest_and_make_no_trades():
    book = OrderBook()
    assert book.add_limit_order(1, BUY, 100, 10) == []
    assert book.add_limit_order(2, SELL, 101, 10) == []
    assert book.best_bid() == 100
    assert book.best_ask() == 101


def test_step2_same_price_orders_queue_in_arrival_order():
    book = OrderBook()
    book.add_limit_order(1, BUY, 100, 5)
    book.add_limit_order(2, BUY, 100, 7)
    assert [o.order_id for o in book.bids[100]] == [1, 2]


def test_step2_duplicate_order_id_is_rejected():
    book = OrderBook()
    book.add_limit_order(1, BUY, 100, 5)
    with pytest.raises(ValueError):
        book.add_limit_order(1, SELL, 105, 5)


@pytest.mark.parametrize("price,qty", [(100, 0), (100, -3), (0, 5)])
def test_step2_bad_price_or_qty_is_rejected(price, qty):
    with pytest.raises(ValueError):
        OrderBook().add_limit_order(1, BUY, price, qty)


# ---------- Step 3: cancel ----------

def test_step3_cancel_removes_order():
    book = OrderBook()
    book.add_limit_order(1, BUY, 100, 5)
    assert book.cancel(1) is True
    assert book.best_bid() is None
    assert 1 not in book.orders


def test_step3_cancel_unknown_order_returns_false():
    assert OrderBook().cancel(42) is False


def test_step3_cancel_keeps_other_orders_at_same_price():
    book = OrderBook()
    book.add_limit_order(1, SELL, 101, 5)
    book.add_limit_order(2, SELL, 101, 5)
    book.cancel(1)
    assert [o.order_id for o in book.asks[101]] == [2]


def test_step3_empty_price_level_is_removed():
    book = OrderBook()
    book.add_limit_order(1, SELL, 101, 5)
    book.add_limit_order(2, SELL, 102, 5)
    book.cancel(1)
    assert 101 not in book.asks
    assert book.best_ask() == 102


# ---------- Step 4: matching ----------

def test_step4_exact_cross_fills_both_orders():
    book = OrderBook()
    book.add_limit_order(1, SELL, 101, 10)
    trades = book.add_limit_order(2, BUY, 101, 10)
    assert trades == [Trade(buy_order_id=2, sell_order_id=1, price=101, qty=10)]
    assert book.best_bid() is None and book.best_ask() is None
    assert book.orders == {}


def test_step4_trade_happens_at_resting_price():
    book = OrderBook()
    book.add_limit_order(1, SELL, 101, 10)
    trades = book.add_limit_order(2, BUY, 105, 10)  # willing to pay more
    assert trades[0].price == 101


def test_step4_partial_fill_leaves_rest_of_resting_order():
    book = OrderBook()
    book.add_limit_order(1, SELL, 101, 10)
    trades = book.add_limit_order(2, BUY, 101, 4)
    assert trades == [Trade(2, 1, 101, 4)]
    assert book.orders[1].qty == 6
    assert book.best_ask() == 101


def test_step4_unfilled_part_of_incoming_limit_order_rests():
    book = OrderBook()
    book.add_limit_order(1, SELL, 101, 3)
    trades = book.add_limit_order(2, BUY, 101, 10)
    assert trades == [Trade(2, 1, 101, 3)]
    assert book.best_bid() == 101
    assert book.orders[2].qty == 7
    assert book.best_ask() is None


def test_step4_sweeps_multiple_price_levels_best_first():
    book = OrderBook()
    book.add_limit_order(1, SELL, 103, 5)
    book.add_limit_order(2, SELL, 101, 5)
    book.add_limit_order(3, SELL, 102, 5)
    trades = book.add_limit_order(4, BUY, 102, 8)
    assert trades == [Trade(4, 2, 101, 5), Trade(4, 3, 102, 3)]
    assert book.best_ask() == 102
    assert book.orders[3].qty == 2


def test_step4_price_time_priority_question_1():
    """Question 1 from the lesson: asks at 101, 102, 101 then buy 2."""
    book = OrderBook()
    book.add_limit_order(1, SELL, 101, 1)  # A
    book.add_limit_order(2, SELL, 102, 1)  # B
    book.add_limit_order(3, SELL, 101, 1)  # C
    trades = book.add_market_order(4, BUY, 2)
    assert [t.sell_order_id for t in trades] == [1, 3]


def test_step4_sell_side_matches_against_bids():
    book = OrderBook()
    book.add_limit_order(1, BUY, 99, 5)
    book.add_limit_order(2, BUY, 100, 5)
    trades = book.add_limit_order(3, SELL, 99, 7)
    assert trades == [Trade(2, 3, 100, 5), Trade(1, 3, 99, 2)]
    assert book.orders[1].qty == 3


def test_step4_limit_order_does_not_trade_through_its_price():
    book = OrderBook()
    book.add_limit_order(1, SELL, 105, 5)
    assert book.add_limit_order(2, BUY, 104, 5) == []
    assert book.best_bid() == 104 and book.best_ask() == 105


def test_step4_cancel_after_fill_returns_false():
    book = OrderBook()
    book.add_limit_order(1, SELL, 101, 5)
    book.add_limit_order(2, BUY, 101, 5)
    assert book.cancel(1) is False


# ---------- Step 5: market orders ----------

def test_step5_market_order_on_empty_book_trades_nothing():
    book = OrderBook()
    assert book.add_market_order(1, BUY, 10) == []
    assert book.best_bid() is None


def test_step5_market_order_leftover_is_dropped_not_rested():
    book = OrderBook()
    book.add_limit_order(1, SELL, 101, 3)
    trades = book.add_market_order(2, BUY, 10)
    assert trades == [Trade(2, 1, 101, 3)]
    assert book.best_bid() is None
    assert 2 not in book.orders
