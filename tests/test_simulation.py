import numpy as np

from engine.order import Side
from sim.fair_value import FairValue
from sim.simulation import SimConfig, Simulation
from sim.traders import InformedTrader, NoiseTrader


def test_fair_value_is_reproducible_with_same_seed():
    a = FairValue(100, 2.0, np.random.default_rng(7))
    b = FairValue(100, 2.0, np.random.default_rng(7))
    assert [a.step() for _ in range(50)] == [b.step() for _ in range(50)]


def test_fair_value_step_size_matches_sigma():
    fv = FairValue(0, 3.0, np.random.default_rng(1))
    prev, steps = 0.0, []
    for _ in range(20_000):
        v = fv.step()
        steps.append(v - prev)
        prev = v
    assert abs(np.std(steps) - 3.0) < 0.1
    assert abs(np.mean(steps)) < 0.1


def test_informed_trader_only_trades_when_quote_is_wrong():
    it = InformedTrader()
    assert it.decide(10_005, 9_998, 10_002).side == Side.BUY     # ask too cheap
    assert it.decide(9_990, 9_998, 10_002).side == Side.SELL     # bid too rich
    assert it.decide(10_000, 9_998, 10_002) is None              # fairly priced


def test_noise_limit_orders_are_away_from_public_price():
    nt = NoiseTrader(np.random.default_rng(3), min_offset=2, max_offset=8)
    for _ in range(500):
        o = nt.limit_order(10_000)
        dist = 10_000 - o.price if o.side == Side.BUY else o.price - 10_000
        assert 2 <= dist <= 8


def test_book_is_never_crossed_and_never_empty():
    res = Simulation(SimConfig(n_ticks=2_000, informed_share=0.2, seed=5)).run()
    assert all(s > 0 for s in res.spread)


def test_market_price_tracks_fair_value():
    res = Simulation(SimConfig(n_ticks=3_000, seed=11)).run()
    gap = np.abs(np.array(res.mid) - np.array(res.fair))
    assert gap.mean() < 5          # within a few cents on average
    moved = abs(res.fair[-1] - res.fair[0])
    assert moved > 5               # and the price actually moved


def test_more_informed_share_means_more_informed_trades():
    lo = Simulation(SimConfig(n_ticks=2_000, informed_share=0.05, seed=2)).run()
    hi = Simulation(SimConfig(n_ticks=2_000, informed_share=0.30, seed=2)).run()
    assert hi.informed_trades > lo.informed_trades
