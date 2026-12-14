# exchange-sim

A stock exchange simulator built from scratch in Python: a price-time-priority matching engine, a simulated market of noise and informed traders, and three market-making bots, used to answer one research question.

**Question:** How much does inventory-aware quoting improve a market maker's risk-adjusted returns as the share of *informed* traders in the market rises?

**Answer (in this simulation):** a lot, and more as informed trading rises. Inventory-aware bots had about **2× the Sharpe of a fixed-spread bot with no informed traders, and about 3.6× at 30% informed** (5.91 vs 1.66), and **6× smaller max drawdown at 30% informed**. Details and caveats below.

![Sharpe vs informed share](results/sharpe_vs_informed.png)

---

## How it works

```
 Noise traders ─┐                         ┌─► trades, best bid/ask
 Informed      ─┼─ orders ─► Matching ────┤
 traders        │            engine       └─► fills ─► Market-making bot
 Market maker  ─┘  (price-time priority)               (cash, inventory, P&L)
        ▲                                                   │
        └──────────────── new quotes every tick ◄──────────┘
```

| Part | File | What it does |
|---|---|---|
| Order book | `engine/order_book.py` | Limit and market orders, cancel, best bid/ask, price-time priority matching |
| Fair value | `sim/fair_value.py` | Hidden true price, Gaussian random walk (σ = 2¢ per tick) |
| Traders | `sim/traders.py` | Noise traders (random), informed traders (see the price move one tick early) |
| Simulation | `sim/simulation.py` | Runs the market tick by tick, routes fills to the bot |
| Bots | `sim/market_maker.py` | Fixed spread, inventory skew, Avellaneda–Stoikov |
| Metrics | `analysis/metrics.py` | Sharpe, max drawdown, inventory |
| Experiment | `analysis/experiments.py` | 3 bots × 6 informed shares × 100 seeds = 1,800 simulations |

**Key design choices**
- **Prices are integer cents**, never floats, so two equal prices are always exactly equal.
- **Order book = dict of price → deque.** The deque keeps time priority (oldest at the front, O(1) to pop). A dict from order id → order makes cancel lookups O(1).
- **Adverse selection is modeled as latency.** Bots quote around the fair value from *last* tick; informed traders see *this* tick's move and pick off stale quotes.
- **Queue position matters.** If a bot's quote price doesn't change, its order stays in place and keeps its spot in line.
- **Fair comparison.** All three bots use the same average spread (4¢) and similar average inventory penalty, and all see the same seeds (same price paths and order flow).

## The three strategies

| Bot | Quotes (p = public price, q = inventory) |
|---|---|
| Fixed spread | bid = p − 2, ask = p + 2 |
| Inventory skew | center = p − 0.5·q, bid/ask = center ∓ 2 |
| Avellaneda–Stoikov (2008) | reservation price r = p − q·γ·σ²·(T−t); spread = γσ²(T−t) + (2/γ)·ln(1 + γ/κ) |

All bots stop buying at +20 shares and stop selling at −20.

## Results (100 seeds per cell, ± is the 95% confidence interval)

| Informed share | Fixed Sharpe | Skew Sharpe | A–S Sharpe | Fixed drawdown | Skew drawdown |
|---|---|---|---|---|---|
| 0% | 2.39 ± 0.18 | 4.69 ± 0.20 | 4.26 ± 0.18 | 515¢ | 197¢ |
| 10% | 2.03 ± 0.18 | 5.27 ± 0.21 | 4.51 ± 0.24 | 499¢ | 153¢ |
| 30% | 1.66 ± 0.20 | 5.91 ± 0.20 | 4.85 ± 0.22 | 559¢ | 90¢ |
| 50% | 1.22 ± 0.20 | 5.35 ± 0.19 | 4.44 ± 0.23 | 601¢ | 68¢ |

Full table: `results/summary.csv`. More charts: `results/pnl_vs_informed.png`, `results/drawdown_vs_informed.png`, `results/sample_run.png`.

**What I found**
1. **Hypothesis 1 held:** inventory-aware quoting beats fixed spread on Sharpe and drawdown, and the gap grows with informed share (+2.3 Sharpe at 0% → +4.2 at 30%).
2. **Total profit is about the same for all three** (within ~5%). The win is almost entirely *lower risk*: skewing quotes keeps inventory small (2–5 shares vs ~10), so random price moves hurt less.
3. **Hypothesis 2 did not hold here:** no strategy lost money even at 50% informed. With a 4¢ spread and 2¢ moves, informed traders only profit on big moves, so noise-trader spread income still covers the losses. A bigger σ or a narrower spread should flip this; that's the next experiment.
4. **Plain inventory skew slightly beat Avellaneda–Stoikov.** A–S's inventory penalty fades to zero as the session ends (the T−t term), so it carries more inventory late in each run.

## Limitations
- One taker per tick, all orders size 1, one asset.
- Informed traders see exactly one tick ahead; real information is noisier.
- Bots know σ exactly; real ones have to estimate it.
- Python engine: fine for 1,800 runs (~40 s), too slow for real exchange volumes (a C++ rewrite is next).

## Run it
```
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest -v                               # 40 tests
python demo.py                          # watch the order book match orders
python -m analysis.experiments --quick  # 10 seeds, a few seconds
python -m analysis.experiments          # full run, ~40 s
```

## Background
- **Glosten & Milgrom (1985):** spreads exist because some traders know more than the market maker.
- **Kyle (1985):** how informed traders hide inside noise-trader flow.
- **Avellaneda & Stoikov (2008):** optimal quotes for a market maker who is penalized for holding inventory.

## Roadmap
- [x] Level 1: matching engine + tests
- [x] Level 2: market simulator
- [x] Level 3: market-making bots + experiment
- [ ] Level 4: C++ matching engine + benchmark (orders/sec)
- [ ] Level 5: live web dashboard
