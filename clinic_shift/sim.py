"""Deterministic clinic simulation.

This module holds the rules of the world: patients and queues, the staff
finite-state machine (Choosing, Traveling, Serving, Recovering), the claim
board, player requests and the metrics. It never imports pygame, so it runs
headless for tests and evaluation.

Tick order (one call to Simulation.step):
  1. new patients arrive and join the Registration queue
  2. expired claims and holds are removed
  3. each staff member acts once, in a fixed order (Sam, then Ana)
  4. staff that saw a new help request they will not take acknowledge it
  5. every patient still waiting in a queue gains one tick of waiting time
  6. help requests check whether a staff member has reached the station
Player requests (help, hold, prioritize) are applied between ticks.
"""

from dataclasses import dataclass, field

from . import config
from .arrivals import make_schedule
from .policies import Decision, make_policy
from .world import DESKS, NEIGHBORS, STAFF_START, distance, find_path, is_walkable

CHOOSING = "Choosing"
TRAVELING = "Traveling"
SERVING = "Serving"
RECOVERING = "Recovering"

N_STATIONS = len(config.STATIONS)


@dataclass
class Patient:
    pid: int
    arrival_tick: int
    stage: int = 0  # index of the station the patient is queued at or served by
    queue_enter_tick: int = 0  # first tick the patient can be served at this stage
    total_wait: int = 0  # ticks spent waiting in any queue
    done_tick: int = None


@dataclass
class Claim:
    sid: int
    station: int
    pid: int
    posted_tick: int
    expires_tick: int  # the claim is gone at the start of this tick


@dataclass
class HelpRequest:
    station: int
    issued_tick: int
    until_tick: int  # active while issued_tick <= tick < until_tick
    delay: int = None  # ticks until a staff member stood at the station


@dataclass
class Staff:
    sid: int
    name: str
    pos: tuple
    state: str = CHOOSING
    plan: Decision = None
    path: list = field(default_factory=list)
    commit_until: int = 0
    must_reconsider: bool = False
    patient: Patient = None
    service_station: int = None
    service_left: int = 0
    recover_left: int = 0
    hold_station: int = None
    hold_until: int = -1
    blocked_streak: int = 0
    reason_text: str = ""
    reason_until: int = -1
    ack_text: str = ""
    ack_until: int = -1
    ack_station: int = None


def percentile(values, q):
    """Linear-interpolation percentile (same rule as numpy's default)."""
    if not values:
        return 0.0
    data = sorted(values)
    if len(data) == 1:
        return float(data[0])
    pos = (len(data) - 1) * q / 100.0
    lo = int(pos)
    hi = min(lo + 1, len(data) - 1)
    frac = pos - lo
    return data[lo] + (data[hi] - data[lo]) * frac


class Simulation:
    def __init__(self, seed=0, mode="steady", policy="full", weights=None,
                 schedule=None, staff_start=STAFF_START,
                 shift_ticks=config.SHIFT_TICKS):
        self.seed = seed
        self.mode = mode
        self.policy = make_policy(policy, weights) if isinstance(policy, str) else policy
        self.shift_ticks = shift_ticks
        self.schedule = schedule if schedule is not None else make_schedule(seed, mode, shift_ticks)
        self.tick = 0
        self.queues = [[] for _ in range(N_STATIONS)]
        self.patients = []
        self.completed = []
        self.staff = [Staff(i, config.STAFF_NAMES[i], tuple(pos))
                      for i, pos in enumerate(staff_start)]
        self.claims = {}
        self.help_requests = []
        self.events = []
        self.stats = {
            "plans": 0,
            "moves": 0,
            "duplicates": 0,
            "blocked_ticks": 0,
            "switches": 0,
            "drops": 0,
            "claims_posted": 0,
            "claims_expired": 0,
        }
        self._fresh_help = []
        self._next_pid = 1

    # ------------------------------------------------------------------
    # Queries used by policies, the scripted player and the renderer.

    @property
    def done(self):
        return self.tick >= self.shift_ticks

    def waiting(self, st):
        """Patients at station st that can be served this tick, in queue order."""
        return [p for p in self.queues[st] if p.queue_enter_tick <= self.tick]

    def current_wait(self, p):
        return max(0, self.tick - p.queue_enter_tick)

    def teammate_claimed_pids(self, staff, st):
        return {c.pid for sid, c in self.claims.items()
                if sid != staff.sid and c.station == st}

    def active_help(self):
        return [r for r in self.help_requests if r.issued_tick <= self.tick < r.until_tick]

    def help_active(self, st):
        return any(r.station == st for r in self.active_help())

    def is_held(self, staff):
        return staff.hold_station is not None and self.tick < staff.hold_until

    def occupant(self, pos, exclude=None):
        for o in self.staff:
            if o is not exclude and o.pos == pos:
                return o
        return None

    def station_at(self, pos):
        for st, desks in enumerate(DESKS):
            if pos in desks:
                return st
        return None

    def staff_at_station(self, st):
        return [s for s in self.staff if s.pos in DESKS[st]]

    def heading_to(self, st):
        return [s for s in self.staff
                if s.state == TRAVELING and s.plan is not None and s.plan.station == st]

    def nearest_desk(self, staff, st):
        best = None
        for desk in DESKS[st]:
            if self.occupant(desk, exclude=staff) is not None:
                continue
            d = distance(staff.pos, desk)
            if best is None or d < best[1]:
                best = (desk, d)
        return best if best is not None else (None, None)

    def nearest_station(self, pos):
        return min(range(N_STATIONS),
                   key=lambda st: (min(distance(pos, d) for d in DESKS[st]), st))

    # ------------------------------------------------------------------
    # Player requests. They take effect from the current (upcoming) tick.

    def request_help(self, st):
        """Mark station st as needing attention for HELP_TICKS ticks."""
        if self.done or self.help_active(st):
            return False
        req = HelpRequest(st, self.tick, self.tick + config.HELP_TICKS)
        if self.staff_at_station(st):
            req.delay = 0
        self.help_requests.append(req)
        self._log(f"You: help at {config.STATIONS[st]}")
        if self.policy.responds_to_help:
            for s in self.staff:
                s.must_reconsider = True
            self._fresh_help.append(req)
        return True

    def prioritize(self, st, pid):
        """Move one waiting patient to the front of station st's queue."""
        queue = self.queues[st]
        for i, p in enumerate(queue):
            if p.pid == pid:
                if i == 0:
                    return False
                queue.insert(0, queue.pop(i))
                self._log(f"You: P{pid} to front of {config.STATIONS[st]}")
                return True
        return False

    def toggle_hold(self, sid):
        """Ask a staff member to stay at its current station, or release it."""
        s = self.staff[sid]
        if self.is_held(s):
            s.hold_station = None
            s.hold_until = -1
            self._log(f"You: {s.name} released")
            return False
        if s.state == SERVING:
            st = s.service_station
        elif self.station_at(s.pos) is not None:
            st = self.station_at(s.pos)
        elif s.state == TRAVELING and s.plan is not None:
            st = s.plan.station
        else:
            st = self.nearest_station(s.pos)
        s.hold_station = st
        s.hold_until = self.tick + config.HOLD_TICKS
        s.must_reconsider = True
        self._log(f"You: {s.name} hold at {config.STATIONS[st]}")
        return True

    # ------------------------------------------------------------------
    # Simulation step.

    def step(self):
        if self.done:
            return
        t = self.tick
        for _ in range(self.schedule.counts[t]):
            p = Patient(self._next_pid, t, 0, t)
            self._next_pid += 1
            self.patients.append(p)
            self.queues[0].append(p)

        for sid, c in list(self.claims.items()):
            if c.expires_tick <= t:
                del self.claims[sid]
                self.stats["claims_expired"] += 1
                self._log(f"{self.staff[sid].name}: claim on {config.STATIONS[c.station]} expired")
        for s in self.staff:
            if s.hold_station is not None and s.hold_until <= t:
                s.hold_station = None
                self._log(f"{s.name}: hold ended")

        for s in self.staff:
            self._act(s)

        self._acknowledge()

        for queue in self.queues:
            for p in queue:
                if p.queue_enter_tick <= t:
                    p.total_wait += 1

        for r in self.help_requests:
            if r.delay is None and r.issued_tick <= t < r.until_tick and self.staff_at_station(r.station):
                r.delay = t - r.issued_tick + 1

        self.tick += 1

    def run(self, player=None):
        while not self.done:
            if player is not None:
                player.act(self)
            self.step()
        return self.metrics()

    # ------------------------------------------------------------------
    # Staff finite-state machine.

    def _act(self, s):
        if s.state == RECOVERING:
            s.recover_left -= 1
            if s.recover_left <= 0:
                s.state = CHOOSING
            return
        if s.state == SERVING:
            self._serve(s)
            return

        held = self.is_held(s)
        allowed = {s.hold_station} if held else None

        if s.state == TRAVELING:
            self._review_plan(s, allowed)

        if s.state == CHOOSING:
            decision = self.policy.choose(self, s, allowed)
            if decision is None and held and s.pos not in DESKS[s.hold_station]:
                desk, dist = self.nearest_desk(s, s.hold_station)
                if desk is not None:
                    decision = Decision(s.hold_station, 0.0, "hold", None, desk, dist)
            if decision is None:
                s.must_reconsider = False
                return
            self._start_plan(s, decision)

        if s.state == TRAVELING:
            if s.pos == s.plan.desk:
                if self._try_start_service(s):
                    self._serve(s)
            else:
                self._move(s)

    def _review_plan(self, s, allowed):
        """Keep, drop or switch the current plan of a traveling staff member."""
        plan = s.plan
        if plan.reason == "hold":
            if allowed is None:
                self._clear_plan(s)
            return
        cands = self.policy.candidates(self, s, allowed)
        current = next((c for c in cands if c.station == plan.station), None)
        name = config.STATIONS[plan.station]
        if current is None:
            if allowed is not None and plan.station not in allowed:
                text = "stopped: you asked me to hold"
            else:
                others = [o for o in self.staff if o is not s and (
                    (o.state == SERVING and o.service_station == plan.station)
                    or o in self.heading_to(plan.station))]
                if others:
                    text = f"dropped {name}: {others[0].name} took it"
                else:
                    text = f"dropped {name}: no one waiting"
            self._abandon(s, text, "drops")
            return
        reconsider = s.must_reconsider or (
            self.policy.reevaluates and self.tick >= s.commit_until)
        s.must_reconsider = False
        if not reconsider:
            return
        best = self.policy.choose(self, s, allowed)
        if best is None or best.station == plan.station or best.score <= current.score + 1e-9:
            return
        self._abandon(s, self._switch_reason(s, current, best), "switches")
        self._start_plan(s, best)

    def _switch_reason(self, s, current, best):
        new = config.STATIONS[best.station]
        if best.terms.get("help", 0) > current.terms.get("help", 0):
            return f"switched: help at {new}"
        w = getattr(self.policy, "weights", config.DRAFT_WEIGHTS)
        gains = {
            "wait": w.wait * (best.terms.get("wait", 0) - current.terms.get("wait", 0)),
            "travel": w.travel * (current.terms.get("travel", 0) - best.terms.get("travel", 0)),
            "dup": w.duplicate * (current.terms.get("dup", 0) - best.terms.get("dup", 0)),
        }
        top = max(gains, key=lambda k: (gains[k], k))
        if top == "dup":
            mate = self.staff[1 - s.sid].name if len(self.staff) == 2 else "teammate"
            return f"switched: {mate} has {config.STATIONS[current.station]}"
        if top == "travel":
            return f"switched: {new} is closer"
        return f"switched: {new} waits longer"

    def _clear_plan(self, s):
        self.claims.pop(s.sid, None)
        s.plan = None
        s.path = []
        s.state = CHOOSING

    def _abandon(self, s, text, kind):
        self.stats[kind] += 1
        s.reason_text = text
        s.reason_until = self.tick + config.REASON_TICKS
        self._log(f"{s.name}: {text}")
        self._clear_plan(s)

    def _start_plan(self, s, d):
        t = self.tick
        s.plan = d
        s.state = TRAVELING
        s.path = find_path(s.pos, d.desk) or []
        s.commit_until = t + self.policy.commit_ticks
        s.must_reconsider = False
        s.blocked_streak = 0
        self.stats["plans"] += 1
        if d.station == s.ack_station:
            s.ack_until = -1  # it is going there after all, so drop "X has it"
        if d.reason != "hold":
            heading = len([o for o in self.heading_to(d.station) if o.plan.reason != "hold"])
            if heading > len(self.waiting(d.station)):
                self.stats["duplicates"] += 1
            if self.policy.uses_claims and d.pid is not None:
                self.claims[s.sid] = Claim(s.sid, d.station, d.pid, t,
                                           t + d.dist + config.CLAIM_SLACK_TICKS)
                self.stats["claims_posted"] += 1
        self._log(f"{s.name}: {self.intent_tag(s)}")

    def _try_start_service(self, s):
        st = s.plan.station
        claimed = self.teammate_claimed_pids(s, st) if self.policy.uses_claims else set()
        for p in self.waiting(st):
            if p.pid in claimed:
                continue
            self.queues[st].remove(p)
            s.patient = p
            s.service_station = st
            s.service_left = config.SERVICE_TICKS[st]
            s.state = SERVING
            self.claims.pop(s.sid, None)
            s.plan = None
            s.path = []
            return True
        if s.plan.reason == "hold":
            self._clear_plan(s)
        else:
            self._abandon(s, f"dropped {config.STATIONS[st]}: no one waiting", "drops")
        return False

    def _serve(self, s):
        s.service_left -= 1
        if s.service_left > 0:
            return
        p = s.patient
        st = s.service_station
        p.stage += 1
        if p.stage >= N_STATIONS:
            p.done_tick = self.tick
            self.completed.append(p)
        else:
            p.queue_enter_tick = self.tick + 1
            self.queues[p.stage].append(p)
        s.patient = None
        s.service_station = None
        if config.SERVICE_TICKS[st] >= config.LONG_SERVICE_TICKS:
            s.state = RECOVERING
            s.recover_left = config.RECOVER_TICKS
        else:
            s.state = CHOOSING

    def _move(self, s):
        start = s.pos
        self._step_toward(s)
        if s.pos != start:
            self.stats["moves"] += 1

    def _step_toward(self, s):
        if not s.path:
            s.path = find_path(s.pos, s.plan.desk) or []
            if not s.path:
                return
        nxt = s.path[0]
        other = self.occupant(nxt, exclude=s)
        if other is None:
            s.pos = s.path.pop(0)
            s.blocked_streak = 0
            return

        # The desk we wanted is taken: use the station's other desk.
        if nxt == s.plan.desk:
            desk, _ = self.nearest_desk(s, s.plan.station)
            if desk is not None and desk != nxt:
                s.plan.desk = desk
                s.path = find_path(s.pos, desk, blocked={other.pos}) or find_path(s.pos, desk) or []
                if s.path and self.occupant(s.path[0], exclude=s) is None:
                    s.pos = s.path.pop(0)
                    s.blocked_streak = 0
                    return

        # Head-on in a corridor: the lower-numbered staff member waits, the
        # other one walks around. Otherwise walk around the blocker if we can.
        head_on = other.state == TRAVELING and other.path and other.path[0] == s.pos
        if not (head_on and s.sid < other.sid):
            detour = find_path(s.pos, s.plan.desk, blocked={other.pos})
            if detour and self.occupant(detour[0], exclude=s) is None:
                s.path = detour
                s.pos = s.path.pop(0)
                s.blocked_streak = 0
                return

        self.stats["blocked_ticks"] += 1
        s.blocked_streak += 1
        if s.blocked_streak >= 3:
            for dx, dy in NEIGHBORS:
                side = (s.pos[0] + dx, s.pos[1] + dy)
                if is_walkable(side) and self.occupant(side, exclude=s) is None:
                    s.pos = side
                    s.path = find_path(s.pos, s.plan.desk) or []
                    s.blocked_streak = 0
                    return

    def _acknowledge(self):
        if not self._fresh_help:
            return
        t = self.tick
        for req in self._fresh_help:
            st = req.station
            covering = [o for o in self.staff
                        if o.pos in DESKS[st] or o in self.heading_to(st)]
            for s in self.staff:
                if s in covering:
                    continue
                if covering:
                    text = f"{covering[0].name} has it"
                elif s.state in (SERVING, RECOVERING):
                    text = "busy: after this patient"
                elif self.is_held(s):
                    text = "holding: you asked"
                elif not self.waiting(st):
                    text = f"no one waiting at {config.STATIONS[st]}"
                else:
                    continue
                s.ack_text = text
                s.ack_until = t + config.ACK_TICKS
                s.ack_station = st
                self._log(f"{s.name}: {text}")
        self._fresh_help = []

    # ------------------------------------------------------------------
    # Readable intent.

    def intent_tag(self, s):
        if s.state == SERVING:
            total = config.SERVICE_TICKS[s.service_station]
            done = total - s.service_left
            return f"serving P{s.patient.pid} {done}/{total}"
        if s.state == RECOVERING:
            return "short break"
        if s.state == TRAVELING and s.plan is not None:
            st = s.plan.station
            name = config.STATIONS[st]
            if s.plan.reason == "hold":
                return f"holding at {name}: you asked"
            if s.plan.reason == "help" and self.help_active(st):
                return "helping: you asked"
            if s.plan.reason == "ticket":
                return f"to {name}: ticket P{s.plan.pid}"
            return f"to {name}: queue {len(self.waiting(st))}"
        if self.is_held(s):
            return f"holding at {config.STATIONS[s.hold_station]}: you asked"
        # Choosing: the staff member picks its next job when it next acts.
        servable = [(st, p.pid) for st in range(N_STATIONS) for p in self.waiting(st)]
        if not servable:
            return "idle: no one waiting"
        if all(pid in self.teammate_claimed_pids(s, st) for st, pid in servable):
            mate = next(self.staff[sid] for sid in self.claims if sid != s.sid)
            return f"waiting: {mate.name} has them"
        return "choosing next job"

    def reason_line(self, s):
        return s.reason_text if self.tick < s.reason_until else ""

    def ack_line(self, s):
        return s.ack_text if self.tick < s.ack_until else ""

    def _log(self, text):
        self.events.append((self.tick, text))

    # ------------------------------------------------------------------
    # Metrics.

    def metrics(self):
        waits = [p.total_wait for p in self.patients]
        delays = [r.delay for r in self.help_requests if r.delay is not None]
        unanswered = [r for r in self.help_requests
                      if r.delay is None and r.until_tick <= self.tick]
        return {
            "arrivals": len(self.patients),
            "completed": len(self.completed),
            "mean_wait": sum(waits) / len(waits) if waits else 0.0,
            "p95_wait": percentile(waits, 95),
            "duplicate_claims": self.stats["duplicates"],
            "blocked_ticks": self.stats["blocked_ticks"],
            "walk_ticks": self.stats["moves"],
            "help_requests": len(self.help_requests),
            "help_answered": len(delays),
            "help_unanswered": len(unanswered),
            "mean_help_delay": sum(delays) / len(delays) if delays else float("nan"),
            "plan_changes": self.stats["switches"] + self.stats["drops"],
            "switches": self.stats["switches"],
            "drops": self.stats["drops"],
            "claims_expired": self.stats["claims_expired"],
        }
