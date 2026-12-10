"""Scripted player used by the evaluation.

Fixed rule, applied before every tick: if no help request is active, find the
stations with no staff member standing at them and at least THRESHOLD
patients waiting, and request help at the one with the longest queue (ties go
to the earlier station). The same rule runs for every policy.
"""

from . import config

THRESHOLD = 3


class ScriptedPlayer:
    def __init__(self, threshold=THRESHOLD):
        self.threshold = threshold

    def act(self, sim):
        if sim.done or sim.active_help():
            return None
        best = None
        for st in range(len(config.STATIONS)):
            if sim.staff_at_station(st):
                continue
            n = len(sim.waiting(st))
            if n >= self.threshold and (best is None or n > best[1]):
                best = (st, n)
        if best is None:
            return None
        sim.request_help(best[0])
        return best[0]
