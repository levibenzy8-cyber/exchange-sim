"""Turn a P&L path into the numbers a trading desk cares about."""
import numpy as np


def sharpe(pnl: list[float]) -> float:
    """Per-run Sharpe: mean P&L change per tick / its std dev, scaled by sqrt(ticks).

    Equivalent to (total expected P&L) / (std dev of total P&L) if ticks were
    independent. Higher = more profit per unit of risk.
    """
    x = np.diff(np.concatenate([[0.0], np.asarray(pnl, dtype=float)]))
    sd = x.std(ddof=1)
    if sd == 0:
        return 0.0
    return float(x.mean() / sd * np.sqrt(len(x)))


def max_drawdown(pnl: list[float]) -> float:
    """Largest drop from a running peak, in cents (a positive number)."""
    p = np.concatenate([[0.0], np.asarray(pnl, dtype=float)])
    peak = np.maximum.accumulate(p)
    return float((peak - p).max())


def summarize(pnl: list[float], inventory: list[int]) -> dict:
    inv = np.asarray(inventory)
    return {
        "final_pnl": float(pnl[-1]),
        "sharpe": sharpe(pnl),
        "max_drawdown": max_drawdown(pnl),
        "mean_abs_inventory": float(np.abs(inv).mean()),
        "max_abs_inventory": int(np.abs(inv).max()),
    }
