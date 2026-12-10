"""Staff decision policies.

A policy only answers "which station should this staff member work next?".
The finite-state machine, claims bookkeeping, movement and service live in
sim.py, so all policies share the same rules of the world.

Policies:
  full      utility scoring + claims + 5-tick commitment (the design)
  noclaims  same utility scoring and commitment, but no claim messages
  nocommit  utility scoring + claims, commitment 0 (supplementary check)
  full-draft  the full policy with the draft weights (supplementary check)
  fifo      baseline: take the oldest unassigned ticket in the clinic
"""

from dataclasses import dataclass, field

from . import config
from .world import MAX_DIST


@dataclass
class Decision:
    station: int
    score: float
    reason: str  # "help", "queue", "ticket" or "hold"
    pid: int = None  # patient the agent expects to serve
    desk: tuple = None
    dist: int = 0
    terms: dict = field(default_factory=dict)


class UtilityPolicy:
    """Weighted-sum utility over stations with work (design section
    "Staff agent architecture")."""

    reevaluates = True
    responds_to_help = True

    def __init__(self, name="full", weights=None, use_claims=True,
                 commit_ticks=config.COMMIT_TICKS):
        self.name = name
        self.weights = weights or config.DRAFT_WEIGHTS
        self.uses_claims = use_claims
        self.commit_ticks = commit_ticks

    def score(self, terms):
        w = self.weights
        return (w.wait * terms["wait"] + w.help * terms["help"]
                - w.travel * terms["travel"] - w.duplicate * terms["dup"])

    def candidates(self, sim, staff, allowed=None):
        tick = sim.tick
        longest = {}
        for st in range(len(config.STATIONS)):
            waiting = sim.waiting(st)
            longest[st] = max((tick - p.queue_enter_tick for p in waiting), default=0)
        norm = max(config.WAIT_NORM_FLOOR, max(longest.values()))

        out = []
        for st in range(len(config.STATIONS)):
            if allowed is not None and st not in allowed:
                continue
            waiting = sim.waiting(st)
            claimed = sim.teammate_claimed_pids(staff, st) if self.uses_claims else set()
            free = [p for p in waiting if p.pid not in claimed]
            if not free:
                continue
            desk, dist = sim.nearest_desk(staff, st)
            if desk is None:
                continue
            terms = {
                "wait": longest[st] / norm,
                "help": 1.0 if sim.help_active(st) else 0.0,
                "travel": dist / MAX_DIST,
                "dup": 1.0 if claimed else 0.0,
            }
            out.append(Decision(
                station=st,
                score=self.score(terms),
                reason="help" if terms["help"] > 0 else "queue",
                pid=free[0].pid,
                desk=desk,
                dist=dist,
                terms=terms,
            ))
        return out

    def choose(self, sim, staff, allowed=None):
        cands = self.candidates(sim, staff, allowed)
        if not cands:
            return None
        # Highest score wins. Ties go to the earlier station in the visit
        # order, which keeps runs deterministic.
        return max(cands, key=lambda d: (round(d.score, 9), -d.station))


class FifoPolicy:
    """Baseline: a shared ticket list served strictly in arrival order.

    A free staff member takes the oldest waiting patient (the one that joined
    its current queue earliest) that is not already assigned to a teammate.
    It ignores help requests and travel distance and never changes plan while
    walking. Ticket assignment reuses the claim board, so the baseline cannot
    produce duplicate claims.
    """

    name = "fifo"
    uses_claims = True
    reevaluates = False
    responds_to_help = False
    commit_ticks = 0

    def candidates(self, sim, staff, allowed=None):
        out = []
        for st in range(len(config.STATIONS)):
            if allowed is not None and st not in allowed:
                continue
            claimed = sim.teammate_claimed_pids(staff, st)
            free = [p for p in sim.waiting(st) if p.pid not in claimed]
            if not free:
                continue
            desk, dist = sim.nearest_desk(staff, st)
            if desk is None:
                continue
            head = free[0]
            out.append(Decision(
                station=st,
                score=float(sim.tick - head.queue_enter_tick),
                reason="ticket",
                pid=head.pid,
                desk=desk,
                dist=dist,
                terms={"ticket_tick": head.queue_enter_tick},
            ))
        return out

    def choose(self, sim, staff, allowed=None):
        cands = self.candidates(sim, staff, allowed)
        if not cands:
            return None
        # Oldest ticket first, ties to the earlier station.
        return min(cands, key=lambda d: (d.terms["ticket_tick"], d.station))


POLICY_NAMES = ("fifo", "full", "noclaims", "nocommit", "full-draft")


def make_policy(name, weights=None):
    """Build a policy by name. Utility policies use the tuned weights unless
    weights are given. "full-draft" keeps the draft weights for comparison."""
    w = weights or config.TUNED_WEIGHTS
    if name == "full":
        return UtilityPolicy("full", w, use_claims=True)
    if name == "noclaims":
        return UtilityPolicy("noclaims", w, use_claims=False)
    if name == "nocommit":
        return UtilityPolicy("nocommit", w, use_claims=True, commit_ticks=0)
    if name == "full-draft":
        return UtilityPolicy("full-draft", config.DRAFT_WEIGHTS, use_claims=True)
    if name == "fifo":
        return FifoPolicy()
    raise ValueError(f"unknown policy {name!r}, expected one of {POLICY_NAMES}")
