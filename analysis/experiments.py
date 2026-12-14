"""The research experiment: does inventory-aware quoting help more as the
share of informed traders rises?

    python -m analysis.experiments            full run (3 x 6 x 100 = 1,800 sims)
    python -m analysis.experiments --quick    10 seeds, for a fast check

Every strategy sees the SAME seeds, so the same fair-value path and the same
order flow (common random numbers). Differences come from the strategy, not luck.

Writes results/results.csv, results/summary.csv and three charts in results/.
"""
import csv
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from analysis.metrics import summarize
from sim.market_maker import AvellanedaStoikovMM, FixedSpreadMM, InventorySkewMM
from sim.simulation import SimConfig, Simulation

STRATEGIES = {
    "fixed": FixedSpreadMM,
    "skew": InventorySkewMM,
    "avellaneda_stoikov": AvellanedaStoikovMM,
}
INFORMED_SHARES = [0.0, 0.05, 0.10, 0.20, 0.30, 0.50]
COLORS = {"fixed": "#d1495b", "skew": "#00798c", "avellaneda_stoikov": "#edae49"}
OUT = Path("results")


def run_one(name: str, share: float, seed: int, n_ticks: int = 1000):
    mm = STRATEGIES[name]()
    res = Simulation(SimConfig(n_ticks=n_ticks, informed_share=share, seed=seed), market_maker=mm).run()
    row = {"strategy": name, "informed_share": share, "seed": seed, "fills": res.mm_fills}
    row.update(summarize(res.mm_pnl, res.mm_inventory))
    return row, res


def mean_ci(values):
    """Mean and 95% confidence interval half-width (normal approximation)."""
    v = np.asarray(values, dtype=float)
    return v.mean(), 1.96 * v.std(ddof=1) / np.sqrt(len(v))


def main():
    n_seeds = 10 if "--quick" in sys.argv else 100
    OUT.mkdir(exist_ok=True)

    rows = []
    for share in INFORMED_SHARES:
        for name in STRATEGIES:
            for seed in range(n_seeds):
                rows.append(run_one(name, share, seed)[0])
        print(f"informed share {share:.0%} done")

    with open(OUT / "results.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)

    metrics = ["sharpe", "final_pnl", "max_drawdown", "mean_abs_inventory"]
    summary = []
    for share in INFORMED_SHARES:
        for name in STRATEGIES:
            sub = [r for r in rows if r["strategy"] == name and r["informed_share"] == share]
            s = {"strategy": name, "informed_share": share, "n": len(sub)}
            for m in metrics:
                mean, ci = mean_ci([r[m] for r in sub])
                s[m], s[m + "_ci95"] = round(mean, 3), round(ci, 3)
            summary.append(s)
    with open(OUT / "summary.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=summary[0].keys())
        w.writeheader()
        w.writerows(summary)

    # Chart 1 and 2: Sharpe and P&L vs informed share, with 95% CIs
    for metric, label, fname in [("sharpe", "Sharpe ratio (per run)", "sharpe_vs_informed.png"),
                                 ("final_pnl", "Final P&L (cents)", "pnl_vs_informed.png"),
                                 ("max_drawdown", "Max drawdown (cents)", "drawdown_vs_informed.png")]:
        fig, ax = plt.subplots(figsize=(7, 4.5))
        for name in STRATEGIES:
            sub = [s for s in summary if s["strategy"] == name]
            x = [100 * s["informed_share"] for s in sub]
            ax.errorbar(x, [s[metric] for s in sub], yerr=[s[metric + "_ci95"] for s in sub],
                        label=name, color=COLORS[name], marker="o", capsize=4, linewidth=2)
        ax.set_xlabel("Informed traders (% of takers)")
        ax.set_ylabel(label)
        ax.set_title(f"{label} vs informed share ({n_seeds} seeds, 95% CI)")
        ax.grid(alpha=0.3)
        ax.legend()
        fig.tight_layout()
        fig.savefig(OUT / fname, dpi=150)
        plt.close(fig)

    # Chart 3: one sample run, P&L and inventory over time
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(8, 6), sharex=True)
    for name in STRATEGIES:
        _, res = run_one(name, 0.2, seed=0)
        a1.plot(res.mm_pnl, label=name, color=COLORS[name])
        a2.plot(res.mm_inventory, label=name, color=COLORS[name], alpha=0.8)
    a1.set_ylabel("P&L (cents)")
    a1.set_title("Sample run, 20% informed traders, seed 0")
    a1.legend()
    a2.set_ylabel("Inventory (shares)")
    a2.set_xlabel("Tick")
    for a in (a1, a2):
        a.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(OUT / "sample_run.png", dpi=150)
    plt.close(fig)

    print("\nstrategy             informed  Sharpe (±95%)     P&L        drawdown  |inv|")
    for s in summary:
        print(f"{s['strategy']:<20} {s['informed_share']:>6.0%}   "
              f"{s['sharpe']:6.2f} ±{s['sharpe_ci95']:<5.2f}  {s['final_pnl']:9.0f}  "
              f"{s['max_drawdown']:8.0f}  {s['mean_abs_inventory']:5.1f}")


if __name__ == "__main__":
    main()
