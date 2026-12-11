import math

import pytest

from clinic_shift import Simulation, ScriptedPlayer, config, run_shift
from clinic_shift.arrivals import ArrivalSchedule, make_schedule
from clinic_shift.policies import UtilityPolicy
from clinic_shift.sim import CHOOSING, RECOVERING, SERVING, TRAVELING, Patient
from clinic_shift.world import DESKS, MAX_DIST, distance

REG, CONS, CHECK = 0, 1, 2
FAR = (10, 4)  # a floor tile far from every desk


def make_sim(policy="full", staff_start=((3, 3), FAR), ticks=60, counts=None):
    counts = tuple(counts) if counts is not None else (0,) * ticks
    schedule = ArrivalSchedule(seed=0, mode="steady", counts=counts, burst_start=None)
    return Simulation(policy=policy, schedule=schedule, staff_start=staff_start,
                      shift_ticks=len(counts))


def add_patient(sim, st, enter_tick=0):
    p = Patient(pid=sim._next_pid, arrival_tick=enter_tick, stage=st,
                queue_enter_tick=enter_tick)
    sim._next_pid += 1
    sim.patients.append(p)
    sim.queues[st].append(p)
    return p


# ---------------------------------------------------------------- arrivals

def test_schedule_is_deterministic_per_seed():
    assert make_schedule(7, "burst") == make_schedule(7, "burst")
    assert make_schedule(7, "steady").counts != make_schedule(8, "steady").counts


def test_steady_arrivals_are_a_subset_of_burst_arrivals():
    for seed in range(30):
        steady = make_schedule(seed, "steady")
        burst = make_schedule(seed, "burst")
        lo, hi = burst.burst_window
        assert config.BURST_START_MIN <= lo <= config.BURST_START_MAX
        for tick, (a, b) in enumerate(zip(steady.counts, burst.counts)):
            assert a <= b
            if not lo <= tick < hi:
                assert a == b


def test_burst_window_triples_the_rate():
    inside = outside = 0
    n_in = n_out = 0
    for seed in range(400):
        s = make_schedule(seed, "burst")
        lo, hi = s.burst_window
        for tick, c in enumerate(s.counts):
            if lo <= tick < hi:
                inside += c
                n_in += 1
            else:
                outside += c
                n_out += 1
    assert inside / n_in == pytest.approx(config.STEADY_RATE * 3, abs=0.02)
    assert outside / n_out == pytest.approx(config.STEADY_RATE, abs=0.01)


# ---------------------------------------------------------- service timing

def test_registration_takes_three_ticks():
    sim = make_sim(staff_start=(DESKS[REG][0], FAR), counts=[1] + [0] * 20)
    for _ in range(2):
        sim.step()
    assert sim.staff[0].state == SERVING
    assert sim.queues[CONS] == []
    sim.step()  # third unit of service
    assert len(sim.queues[CONS]) == 1
    p = sim.queues[CONS][0]
    assert p.stage == CONS and p.queue_enter_tick == 3 and p.total_wait == 0
    assert sim.staff[0].state != RECOVERING  # short service, no pause


def test_consultation_takes_six_ticks_then_two_tick_recovery():
    sim = make_sim(staff_start=(DESKS[CONS][0], FAR))
    sim.toggle_hold(1)  # keep the far staff member out of the way
    add_patient(sim, CONS)
    for _ in range(5):
        sim.step()
    assert sim.staff[0].state == SERVING and sim.queues[CHECK] == []
    sim.step()
    assert len(sim.queues[CHECK]) == 1
    assert sim.staff[0].state == RECOVERING
    sim.step()
    assert sim.staff[0].state == RECOVERING
    sim.step()
    assert sim.staff[0].state == CHOOSING


def test_checkout_takes_two_ticks_and_completes_the_visit():
    sim = make_sim(staff_start=(DESKS[CHECK][0], FAR))
    p = add_patient(sim, CHECK)
    sim.step()
    assert sim.completed == []
    sim.step()
    assert sim.completed == [p] and p.done_tick == 1


def test_one_staff_serves_one_patient_at_a_time():
    sim = make_sim(staff_start=(DESKS[REG][0], DESKS[CHECK][0]))
    sim.toggle_hold(1)
    a, b = add_patient(sim, REG), add_patient(sim, REG)
    for _ in range(3):
        sim.step()
        assert sum(1 for s in sim.staff if s.state == SERVING) <= 1
    assert a.stage == CONS and b.stage == REG
    for _ in range(3):
        sim.step()
    assert b.stage == CONS


def test_two_staff_at_one_station_serve_in_parallel():
    sim = make_sim(staff_start=DESKS[REG])
    a, b = add_patient(sim, REG), add_patient(sim, REG)
    for _ in range(3):
        sim.step()
    assert a.stage == CONS and b.stage == CONS


def test_patients_are_conserved_over_a_shift():
    sim = Simulation(seed=11, mode="burst", policy="full")
    sim.run(ScriptedPlayer())
    queued = sum(len(q) for q in sim.queues)
    serving = sum(1 for s in sim.staff if s.state == SERVING)
    assert len(sim.patients) == len(sim.completed) + queued + serving
    assert all(p.stage == 3 for p in sim.completed)


# ------------------------------------------------------------ coordination

def test_claims_prevent_two_staff_chasing_one_patient():
    sim = make_sim("full", staff_start=((6, 3), (9, 3)))
    add_patient(sim, CONS)
    sim.step()
    heading = sim.heading_to(CONS)
    assert len(heading) == 1
    assert sim.stats["duplicates"] == 0
    assert set(sim.claims) == {heading[0].sid}


def test_without_claims_both_staff_chase_one_patient():
    sim = make_sim("noclaims", staff_start=((6, 3), (9, 3)))
    add_patient(sim, CONS)
    sim.step()
    assert len(sim.heading_to(CONS)) == 2
    assert sim.stats["duplicates"] == 1
    assert sim.claims == {}


def test_claim_expires_after_travel_time_plus_four(monkeypatch):
    sim = make_sim("full", staff_start=((3, 6), FAR))
    sim.toggle_hold(1)
    p = add_patient(sim, CHECK)
    monkeypatch.setattr(sim, "_move", lambda s: None)  # Sam is stuck
    sim.step()
    claim = sim.claims[0]
    d = distance((3, 6), claim_desk := sim.staff[0].plan.desk)
    assert claim.pid == p.pid and claim_desk in DESKS[CHECK]
    assert claim.expires_tick == 0 + d + config.CLAIM_SLACK_TICKS
    while sim.tick < claim.expires_tick:
        sim.step()
        if sim.tick < claim.expires_tick:
            assert 0 in sim.claims
    sim.step()
    assert 0 not in sim.claims
    assert sim.stats["claims_expired"] == 1


def test_commitment_delays_a_switch_for_five_ticks():
    # Draft weights: the long wait at Registration outweighs the walk back.
    sim = make_sim("full-draft", staff_start=((4, 2), DESKS[CONS][0]))
    sim.toggle_hold(1)  # Ana stays at Consultation
    add_patient(sim, CHECK)
    sim.step()  # tick 0: Sam commits to Checkout
    assert sim.staff[0].plan.station == CHECK
    assert sim.staff[0].commit_until == config.COMMIT_TICKS
    add_patient(sim, REG, enter_tick=-50)  # a long-waiting patient right next to Sam
    while sim.tick < config.COMMIT_TICKS:
        sim.step()
        assert sim.staff[0].plan.station == CHECK
    sim.step()  # tick 5: commitment over, Sam re-scores and switches
    assert sim.staff[0].plan.station == REG
    assert sim.reason_line(sim.staff[0]).startswith("switched:")
    assert sim.stats["switches"] == 1


def test_help_request_breaks_commitment_immediately():
    sim = make_sim("full", staff_start=((4, 2), DESKS[CONS][0]))
    sim.toggle_hold(1)
    add_patient(sim, CHECK)
    sim.step()
    assert sim.staff[0].plan.station == CHECK
    add_patient(sim, REG, enter_tick=1)
    sim.request_help(REG)
    sim.step()  # tick 1, still inside the commitment window
    assert sim.staff[0].plan.station == REG
    assert sim.reason_line(sim.staff[0]) == "switched: help at Registration"
    assert sim.intent_tag(sim.staff[0]) == "helping: you asked"


def test_fifo_ignores_help_requests():
    sim = make_sim("fifo", staff_start=((4, 2), DESKS[CONS][0]))
    sim.toggle_hold(1)
    add_patient(sim, CHECK)
    sim.step()
    add_patient(sim, REG, enter_tick=1)
    sim.request_help(REG)
    sim.step()
    assert sim.staff[0].plan.station == CHECK


def test_fifo_takes_the_oldest_ticket():
    sim = make_sim("fifo", staff_start=((6, 3), FAR))
    sim.toggle_hold(1)
    add_patient(sim, CHECK, enter_tick=0)
    add_patient(sim, CONS, enter_tick=-5)  # older ticket
    sim.step()
    assert sim.staff[0].plan.station == CONS


# ------------------------------------------------------------ player tools

def test_help_response_delay_counts_ticks_until_arrival():
    sim = make_sim("full", staff_start=((3, 6), FAR))
    sim.toggle_hold(1)
    add_patient(sim, CHECK)
    sim.request_help(CHECK)
    d = min(distance((3, 6), desk) for desk in DESKS[CHECK])
    for _ in range(d + 1):
        sim.step()
    req = sim.help_requests[0]
    assert req.delay == d


def test_help_request_already_covered_has_zero_delay_and_lasts_20_ticks():
    sim = make_sim("full", staff_start=(DESKS[REG][0], FAR))
    assert sim.request_help(REG)
    assert sim.help_requests[0].delay == 0
    assert not sim.request_help(REG)  # already active
    for _ in range(config.HELP_TICKS - 1):
        sim.step()
    assert sim.help_active(REG)
    sim.step()
    assert not sim.help_active(REG)


def test_teammate_acknowledges_a_help_request_it_will_not_take():
    sim = make_sim("full", staff_start=((6, 3), (9, 4)))
    add_patient(sim, CONS)
    sim.request_help(CONS)
    sim.step()
    takers = sim.heading_to(CONS)
    assert len(takers) == 1
    other = sim.staff[1 - takers[0].sid]
    assert sim.ack_line(other) == f"{takers[0].name} has it"


def test_hold_keeps_staff_at_its_station():
    sim = make_sim("full", staff_start=(DESKS[REG][0], FAR))
    assert sim.toggle_hold(0)
    add_patient(sim, CONS)
    add_patient(sim, CHECK)
    for _ in range(config.HOLD_TICKS):
        sim.step()
        assert sim.staff[0].pos == DESKS[REG][0]
        if sim.tick == 10:
            assert sim.intent_tag(sim.staff[0]) == "holding at Registration: you asked"
    assert not sim.is_held(sim.staff[0])
    add_patient(sim, CHECK, enter_tick=sim.tick)
    for _ in range(2):
        sim.step()
    assert sim.staff[0].pos != DESKS[REG][0]


def test_choosing_tag_says_idle_only_when_no_one_can_be_served():
    sim = make_sim()
    add_patient(sim, CONS, enter_tick=5)  # queued, but not servable before tick 5
    sim.step()
    for s in sim.staff:
        assert s.state == CHOOSING
        assert sim.intent_tag(s) == "idle: no one waiting"


def test_choosing_tag_names_the_teammate_holding_every_claim():
    sim = make_sim("full", staff_start=((6, 3), (9, 3)))
    add_patient(sim, CONS)
    sim.step()
    taker = sim.heading_to(CONS)[0]
    other = sim.staff[1 - taker.sid]
    assert other.state == CHOOSING
    assert sim.intent_tag(other) == f"waiting: {taker.name} has them"


def test_choosing_tag_right_after_service_with_patients_waiting():
    sim = make_sim(staff_start=(DESKS[CHECK][0], DESKS[REG][0]))
    sim.toggle_hold(1)  # Ana stays at Registration
    add_patient(sim, CHECK)
    b = add_patient(sim, CHECK)
    sim.step()
    sim.step()  # Sam finishes the first checkout and chooses on the next tick
    assert sim.staff[0].state == CHOOSING
    assert sim.intent_tag(sim.staff[0]) == "choosing next job"
    sim.step()
    assert sim.staff[0].patient is b


def test_prioritize_moves_patient_to_front():
    sim = make_sim()
    a, b, c = (add_patient(sim, CONS) for _ in range(3))
    assert sim.prioritize(CONS, c.pid)
    assert [p.pid for p in sim.queues[CONS]] == [c.pid, a.pid, b.pid]
    assert not sim.prioritize(CONS, c.pid)  # already at the front


def test_scripted_player_requests_help_at_longest_unstaffed_queue():
    sim = make_sim(staff_start=(DESKS[REG][0], FAR))
    for _ in range(5):
        add_patient(sim, REG)  # staffed, so ignored
    for _ in range(3):
        add_patient(sim, CHECK)
    assert ScriptedPlayer().act(sim) == CHECK
    assert ScriptedPlayer().act(sim) is None  # one request at a time


# ---------------------------------------------------------- utility scoring

def test_utility_is_the_weighted_sum_from_the_design():
    terms = {"wait": 0.5, "help": 1.0, "travel": 0.25, "dup": 1.0}
    draft = UtilityPolicy()
    assert draft.score(terms) == pytest.approx(1.0 * 0.5 + 1.5 - 0.6 * 0.25 - 2.0)
    tuned = UtilityPolicy(weights=config.TUNED_WEIGHTS)
    assert tuned.score(terms) == pytest.approx(0.25 * 0.5 + 1.5 - 1.5 * 0.25 - 1.0)


def test_travel_term_prefers_the_nearer_station():
    sim = make_sim("full", staff_start=((6, 3), FAR))
    sim.toggle_hold(1)
    add_patient(sim, CONS)
    add_patient(sim, CHECK)
    cands = {d.station: d for d in sim.policy.candidates(sim, sim.staff[0])}
    assert cands[CONS].terms["travel"] == pytest.approx(cands[CONS].dist / MAX_DIST)
    near = min(cands.values(), key=lambda d: d.dist)
    assert sim.policy.choose(sim, sim.staff[0]).station == near.station


# ---------------------------------------------------------- whole shifts

def _same_metrics(a, b):
    assert a.keys() == b.keys()
    for k in a:
        if isinstance(a[k], float) and math.isnan(a[k]):
            assert math.isnan(b[k]), k
        else:
            assert a[k] == b[k], k


def test_runs_are_deterministic():
    _same_metrics(run_shift(3, "burst", "full"), run_shift(3, "burst", "full"))
    _same_metrics(run_shift(4, "steady", "noclaims"), run_shift(4, "steady", "noclaims"))
    a = Simulation(seed=3, mode="burst", policy="fifo").schedule
    b = Simulation(seed=3, mode="burst", policy="noclaims").schedule
    assert a == b


@pytest.mark.parametrize("policy", ["fifo", "full", "noclaims", "nocommit"])
def test_no_staff_member_stays_stuck(policy):
    for seed in range(15):
        for mode in ("steady", "burst"):
            sim = Simulation(seed=seed, mode=mode, policy=policy)
            player = ScriptedPlayer()
            still = [0, 0]
            while not sim.done:
                player.act(sim)
                before = [s.pos for s in sim.staff]
                sim.step()
                for i, s in enumerate(sim.staff):
                    if s.state == TRAVELING and s.pos == before[i] and s.pos != s.plan.desk:
                        still[i] += 1
                        assert still[i] < 6, f"{s.name} stuck on seed {seed} {mode}"
                    else:
                        still[i] = 0
            assert sim.metrics()["completed"] > 0
