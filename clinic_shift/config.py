"""Design parameters for Clinic Shift.

Every value here comes from docs/design.txt unless the comment says otherwise.
"""

from dataclasses import dataclass

SHIFT_TICKS = 300

# Stations, in the order every patient visits them.
STATIONS = ("Registration", "Consultation", "Checkout")
SHORT_NAMES = ("Reg", "Consult", "Checkout")
SERVICE_TICKS = (3, 6, 2)

# Recovering: a 2-tick pause after a long service. "Long" is read as the
# longest service time (Consultation, 6 ticks).
LONG_SERVICE_TICKS = 6
RECOVER_TICKS = 2

# Arrivals. Steady mode is a Bernoulli draw per tick. The draft asked for one
# arrival every 6 ticks, which needs 11/6 staff-ticks of service plus 2/6 of
# recovery per tick, more than two staff can give even with no walking. The
# implementation uses one arrival every 10 ticks on average (see
# docs/final-design-notes.md). Burst mode triples the rate for one 30-tick
# window whose start is drawn from the seed.
STEADY_RATE = 1.0 / 10.0
BURST_MULTIPLIER = 3
BURST_LENGTH = 30
BURST_START_MIN = 60
BURST_START_MAX = 210

# Player requests.
HELP_TICKS = 20
HOLD_TICKS = 20  # "until the request ends": holds use the same 20-tick length

# Coordination.
CLAIM_SLACK_TICKS = 4  # claim lifetime = expected travel time + 4
COMMIT_TICKS = 5

# Readability cues.
REASON_TICKS = 10  # abandonment reason stays on the tag for 10 ticks
ACK_TICKS = 10  # acknowledgment of a help request someone else takes

# Wait term normalization floor (implementation choice): the wait term is a
# station's longest wait divided by max(WAIT_NORM_FLOOR, longest wait at any
# station), so it stays in [0, 1].
WAIT_NORM_FLOOR = 10

STAFF_NAMES = ("Sam", "Ana")

# Seeds. Training seeds are for development and tuning only. Held-out seeds
# are used only by the final evaluation.
TRAINING_SEEDS = tuple(range(0, 100))
HELD_OUT_SEEDS = tuple(range(1000, 1020))


@dataclass(frozen=True)
class Weights:
    """Utility weights from the design draft."""

    wait: float = 1.0
    help: float = 1.5
    travel: float = 0.6
    duplicate: float = 2.0


# Draft weights from the design document.
DRAFT_WEIGHTS = Weights()

# Weights chosen by tune.py on the 100 training seeds (see results/tuning.csv):
# lowest mean wait among weight sets whose travel weight does not exceed the
# help weight. The help weight was not tuned.
TUNED_WEIGHTS = Weights(wait=0.25, help=1.5, travel=1.5, duplicate=1.0)
