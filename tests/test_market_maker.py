import math

import pytest

from analysis.metrics import max_drawdown, sharpe
from engine.order import Side
from sim.market_maker import AvellanedaStoikovMM, FixedSpreadMM, InventorySkewMM
from sim.simulation import SimConfig, Simulation


def test_fill_accounting_and_mark_to_market():
    mm = FixedSpreadMM()
    mm.on_fill(Side.BUY, 9_998, 1)
    mm.on_fill(Side.SELL, 10_002, 1)
    assert mm.inventory == 0
    assert mm.pnl(10_000) == 4          # earned the 4-cent spread
    mm.on_fill(Side.BUY, 9_998, 1)
    assert mm.pnl(9_990) == 4 - 8       # long 1 share that dropped 8 cents


def test_fixed_spread_is_symmetric():
    assert FixedSpreadMM(half_spread=2).quotes(0, 10_000, 1000) == (9_998, 10_002)


def test_skew_quotes_lower_when_long_and_higher_when_short():
    mm = InventorySkewMM(half_spread=2, skew=1)
    mm.inventory = 3
    assert mm.quotes(0, 10_000, 1000) == (9_995, 9_999)
    mm.inventory = -3
    assert mm.quotes(0, 10_000, 1000) == (10_001, 10_005)


def test_position_limit_stops_quoting_the_wrong_side():
    mm = FixedSpreadMM(max_position=5)
    mm.inventory = 5
    bid, ask = mm.quotes(0, 10_000, 1000)
    assert bid is None and ask is not None
    mm.inventory = -5
    bid, ask = mm.quotes(0, 10_000, 1000)
    assert bid is not None and ask is None


def test_avellaneda_stoikov_reservation_price_and_spread():
    mm = AvellanedaStoikovMM(gamma=0.001, kappa=1.0, sigma=2.0)
    mm.inventory = 2
    # r = p - q*gamma*sigma^2*(T-t) = 10000 - 2*0.001*4*500 = 9996
    assert mm.reservation_price(500, 10_000, 1000) == pytest.approx(9_996)
    expected = 0.001 * 4 * 500 + (2 / 0.001) * math.log(1 + 0.001 / 1.0)
    assert mm.optimal_spread(500, 1000) == pytest.approx(expected)
    # inventory penalty and spread both shrink as the end approaches
    assert mm.optimal_spread(900, 1000) < mm.optimal_spread(100, 1000)
    assert mm.reservation_price(999, 10_000, 1000) > mm.reservation_price(0, 10_000, 1000)


def test_metrics():
    assert max_drawdown([5, 10, 4, 8, 2, 12]) == 8
    assert sharpe([1, 2, 3, 4]) == 0.0           # zero volatility -> defined as 0
    assert sharpe([1, 3, 4, 7]) > 0


@pytest.mark.parametrize("cls", [FixedSpreadMM, InventorySkewMM, AvellanedaStoikovMM])
def test_bot_runs_in_simulation_within_limits(cls):
    mm = cls(max_position=10)
    res = Simulation(SimConfig(n_ticks=1_500, informed_share=0.1, seed=3), market_maker=mm).run()
    assert res.mm_fills > 50
    assert max(abs(q) for q in res.mm_inventory) <= 10
    assert len(res.mm_pnl) == 1_500


def test_market_maker_makes_money_with_no_informed_traders():
    totals = []
    for seed in range(20):
        mm = FixedSpreadMM()
        res = Simulation(SimConfig(n_ticks=1_000, informed_share=0.0, seed=seed), market_maker=mm).run()
        totals.append(res.mm_pnl[-1])
    assert sum(totals) / len(totals) > 0
