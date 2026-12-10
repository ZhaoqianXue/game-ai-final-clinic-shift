"""Clinic Shift: readable teamwork in a care coordination game."""

from .sim import Simulation
from .player import ScriptedPlayer


def run_shift(seed, mode="steady", policy="full", weights=None, scripted_player=True):
    """Run one full shift headless and return its metrics dictionary."""
    sim = Simulation(seed=seed, mode=mode, policy=policy, weights=weights)
    return sim.run(ScriptedPlayer() if scripted_player else None)


__all__ = ["Simulation", "ScriptedPlayer", "run_shift"]
