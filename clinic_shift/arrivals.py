"""Seeded patient arrival generator.

The schedule is drawn once per (seed, mode) before the shift starts, so every
policy sees exactly the same patients on the same seed. The burst start and
the per-tick random draws come from the same stream in both modes, so the
steady arrivals of a seed are a subset of its burst arrivals.
"""

import random
from dataclasses import dataclass

from . import config

MODES = ("steady", "burst")


@dataclass(frozen=True)
class ArrivalSchedule:
    seed: int
    mode: str
    counts: tuple  # number of arrivals at each tick (0 or 1)
    burst_start: int  # None in steady mode

    @property
    def burst_window(self):
        if self.burst_start is None:
            return None
        return (self.burst_start, self.burst_start + config.BURST_LENGTH)

    @property
    def total(self):
        return sum(self.counts)


def arrival_rate(tick, burst_start):
    rate = config.STEADY_RATE
    if burst_start is not None and burst_start <= tick < burst_start + config.BURST_LENGTH:
        rate *= config.BURST_MULTIPLIER
    return rate


def make_schedule(seed, mode="steady", shift_ticks=config.SHIFT_TICKS):
    if mode not in MODES:
        raise ValueError(f"unknown arrival mode {mode!r}, expected one of {MODES}")
    rng = random.Random(seed)
    start = rng.randint(config.BURST_START_MIN, config.BURST_START_MAX)
    burst_start = start if mode == "burst" else None
    counts = []
    for tick in range(shift_ticks):
        draw = rng.random()
        counts.append(1 if draw < arrival_rate(tick, burst_start) else 0)
    return ArrivalSchedule(seed=seed, mode=mode, counts=tuple(counts), burst_start=burst_start)
