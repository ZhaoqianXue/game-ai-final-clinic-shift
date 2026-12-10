"""Coarse weight search for the full policy, on training seeds only.

The help weight stays at the draft value (1.5) because the scripted player is
only a stand-in for a human, and tuning it away would remove the agents'
response to requests. The objective is the mean waiting time averaged over
steady and burst modes. The chosen weights must also keep the travel weight at
or below the help weight, so that a help request can outweigh the travel cost
of crossing the whole map. Held-out seeds are never touched here.

Usage: python tune.py [--seeds N]
"""

import argparse
import csv
import itertools
import os
from statistics import mean

from . import config
from .arrivals import MODES
from .player import ScriptedPlayer
from .policies import UtilityPolicy
from .sim import Simulation

WAIT_GRID = (0.25, 0.5, 1.0, 2.0)
TRAVEL_GRID = (0.3, 0.6, 1.2, 1.5, 2.0, 3.0)
HELP_WEIGHT = 1.5
DUP_GRID = (0.5, 1.0, 2.0)


def score_weights(weights, seeds):
    waits, done, delays = [], [], []
    for mode in MODES:
        for seed in seeds:
            sim = Simulation(seed, mode, UtilityPolicy("full", weights, use_claims=True))
            m = sim.run(ScriptedPlayer())
            waits.append(m["mean_wait"])
            done.append(m["completed"])
            if m["mean_help_delay"] == m["mean_help_delay"]:
                delays.append(m["mean_help_delay"])
    return mean(waits), mean(done), mean(delays) if delays else float("nan")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seeds", type=int, default=len(config.TRAINING_SEEDS),
                        help="number of training seeds to use (default: all 100)")
    parser.add_argument("--out", default=os.path.join("results", "tuning.csv"))
    args = parser.parse_args(argv)
    seeds = config.TRAINING_SEEDS[: args.seeds]

    rows = []
    for w_wait, w_travel, w_dup in itertools.product(WAIT_GRID, TRAVEL_GRID, DUP_GRID):
        weights = config.Weights(wait=w_wait, help=HELP_WEIGHT, travel=w_travel, duplicate=w_dup)
        mean_wait, completed, delay = score_weights(weights, seeds)
        rows.append({"wait": w_wait, "help": HELP_WEIGHT, "travel": w_travel,
                     "duplicate": w_dup, "mean_wait": round(mean_wait, 3),
                     "completed": round(completed, 3), "help_delay": round(delay, 3),
                     "eligible": w_travel <= HELP_WEIGHT})
        print(f"wait={w_wait} travel={w_travel} dup={w_dup}: mean wait {mean_wait:.2f}, "
              f"completed {completed:.2f}, help delay {delay:.2f}", flush=True)
    rows.sort(key=lambda r: (r["mean_wait"], -r["completed"]))

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    draft = next(r for r in rows if (r["wait"], r["travel"], r["duplicate"]) == (1.0, 0.6, 2.0))
    best_any = rows[0]
    best = next(r for r in rows if r["eligible"])
    for label, r in (("draft weights", draft), ("best overall", best_any),
                     ("best with travel <= help (chosen)", best)):
        print(f"{label}: wait={r['wait']} help={r['help']} travel={r['travel']} "
              f"duplicate={r['duplicate']} -> mean wait {r['mean_wait']}, "
              f"completed {r['completed']}, help delay {r['help_delay']}")
    print(f"({len(seeds)} training seeds x {len(MODES)} modes per weight set)")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
