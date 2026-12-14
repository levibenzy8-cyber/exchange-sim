"""The hidden "true price" of the asset.

Nobody in the market sees it directly. It moves as a random walk: every tick
it takes a random step drawn from a normal distribution with mean 0 and
standard deviation `sigma` (in cents). Informed traders see the new value as
soon as it moves; everyone else only sees it one tick later (see simulation.py).
"""
import numpy as np


class FairValue:
    def __init__(self, start: float, sigma: float, rng: np.random.Generator):
        self.value = float(start)
        self.sigma = sigma
        self.rng = rng

    def step(self) -> float:
        self.value += self.rng.normal(0.0, self.sigma)
        return self.value
