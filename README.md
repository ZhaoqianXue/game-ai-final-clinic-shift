# Clinic Shift

[![Tests](https://github.com/ZhaoqianXue/game-ai-final-clinic-shift/actions/workflows/tests.yml/badge.svg)](https://github.com/ZhaoqianXue/game-ai-final-clinic-shift/actions/workflows/tests.yml)

Clinic Shift is a small care-coordination game made for the GAME 426/526 (Game AI) final project at the University of Arizona. The player runs a clinic floor for one 300-tick shift. Two AI staff members, Sam and Ana, walk between Registration, Consultation and Checkout and serve the patients. The player never moves them. The player can ask for help at a station, hold a staff member in place, or move a patient to the front of a queue, and the staff decide how to answer. Each staff member shows on screen where it is going and why.

![Clinic Shift during a burst: Ana walks to Registration after a help request while Sam keeps serving at Consultation and shows "Ana has it"](docs/screenshot.png)

The final design document is [docs/final-design-document.pdf](docs/final-design-document.pdf), and the draft it grew from is [docs/design.txt](docs/design.txt). What the implementation changed relative to the draft is listed in [docs/final-design-notes.md](docs/final-design-notes.md). A shot list for the demo video is in [docs/demo-script.md](docs/demo-script.md).

## Install

You need Python 3.9 or newer. The tests pass on Windows, macOS and Linux with Python 3.9 to 3.12 and pygame 2.6.1 (see Tests below).

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

The simulation, evaluation and tuning code use only the Python standard library. pygame is needed for the playable version and pytest for the tests.

## Play

```sh
python play.py
```

The default shift uses seed 1, burst arrivals, the full staff policy and 3 ticks per second. Options:

| Option | Meaning |
|---|---|
| `--seed N` | arrival seed |
| `--mode steady` or `--mode burst` | arrival pattern |
| `--policy NAME` | staff policy to watch: `full`, `noclaims`, `nocommit`, `full-draft` or `fifo` |
| `--speed N` | ticks per second |
| `--auto` | the scripted player from the evaluation issues help requests for you |
| `--paused` | start paused, press Space to begin |
| `--frames DIR` | run headless with the scripted player and save PNG frames (`--every K` sets the interval) |

### Controls

| Key | Action |
|---|---|
| 1, 2, 3 | select Registration, Consultation or Checkout |
| H | request help at the selected station for 20 ticks |
| Up, Down | pick a patient in the selected station's queue |
| P | move the picked patient to the front of that queue |
| S | hold Sam at its current station for 20 ticks, or release the hold |
| A | hold Ana, or release the hold |
| Space | pause or resume |
| + and - | change speed |
| R | restart the same seed |
| N | start a new random seed |
| F12 | save a screenshot to `screenshots/` |
| Esc | quit |

### Reading the screen

- Each staff member carries a tag: "to Consultation: queue 4", "helping: you asked", "serving P12 3/6", "short break", "holding at Checkout: you asked", "choosing next job" (it picks its next job on the next tick), "waiting: Ana has them" (the teammate has claimed every waiting patient) or "idle: no one waiting".
- A colored line runs from a walking staff member to its destination desk. A small flag on that desk means the staff member has posted a claim there.
- When a staff member drops or switches a plan, a yellow line under its tag names the reason for 10 ticks, for example "switched: help at Checkout" or "dropped Registration: Ana took it".
- When you ask for help and the other staff member takes it, the one that stays shows a green acknowledgment such as "Sam has it".
- Patients sit in the waiting area (the Registration queue) and on the benches beside Consultation and Checkout. Green means under 10 ticks of waiting at that station, amber under 25, red 25 or more. Grey patients have just left the previous station and can be served from the next tick.
- A red outline and a "HELP n" badge mark a station with an active help request, where n is the number of ticks left. A red ring around a staff member means it is on hold.
- The log under the map lists recent decisions in plain words.

## Run the evaluation

```sh
python evaluate.py
```

This runs the FIFO baseline, the full policy and the no-claims ablation on the 20 held-out seeds (1000 to 1019) in both steady and burst modes, with the same scripted player in every run. It also runs two supplementary checks: the full policy without the 5-tick commitment, and the full policy with the draft weights. It finishes in a few seconds and writes `results/runs.csv` (one row per run), `results/summary.csv` and `results/results.md`.

The utility weights were chosen with:

```sh
python tune.py
```

It tries 72 weight sets on the 100 training seeds (0 to 99) and writes `results/tuning.csv`. It takes a few minutes and never touches the held-out seeds.

## Tests

```sh
python -m pytest
```

The 34 tests cover arrival generation, service timing (3, 6 and 2 ticks), recovery, desk occupancy, claim expiry, commitment, help requests and acknowledgments, holds, prioritizing, the staff tags, the scripted player, determinism, the evaluation output and a headless render.

GitHub Actions runs them on every push on Windows, macOS and Linux with Python 3.9, 3.10, 3.11 and 3.12. All 34 pass in all 12 combinations. The Linux run for Python 3.9 uses Ubuntu 24.04, because the current Ubuntu image no longer offers 3.9. The Linux run for Python 3.11 also re-runs `python evaluate.py` and fails if `results/results.md` changes.

## Architecture

```
clinic_shift/
  config.py     design parameters, seeds and weights
  world.py      12x8 map, desks, queue areas, grid paths and distances
  arrivals.py   seeded steady and burst arrival schedules
  sim.py        simulation core: patients, queues, staff state machine, claims,
                player requests, intent tags and metrics
  policies.py   utility policy (full, no-claims, no-commitment) and FIFO baseline
  player.py     scripted player used by the evaluation
  render.py     pygame renderer, reads the simulation and never changes it
  game.py       keyboard game loop and headless frame export
  evaluate.py   held-out evaluation
  tune.py       weight search on training seeds
tests/          pytest suite
results/        evaluation and tuning output
```

The simulation core never imports pygame, so tests and evaluation run headless. Runs are deterministic. A given seed, mode and policy always produce the same result, and every policy sees the same arrival schedule for a seed.

Each tick, new patients join the Registration queue, expired claims and holds are removed, each staff member acts once (Sam, then Ana), staff acknowledge new help requests they are not taking, waiting patients gain one tick of waiting time, and help requests check whether a staff member has reached their station. Player requests are applied between ticks.

Each staff member runs a finite-state machine with the four states from the draft: Choosing, Traveling, Serving and Recovering. Recovering is a 2-tick pause after a Consultation. In Choosing, the utility policy scores every station that has a waiting patient no teammate has claimed:

```
score = w_wait * wait + w_help * help - w_travel * travel - w_dup * duplicate
```

- `wait` is the longest wait at that station divided by max(10, the longest wait at any station).
- `help` is 1 if a help request is active at that station.
- `travel` is the path distance to the nearest free desk divided by the longest path on the map (17 tiles).
- `duplicate` is 1 if the teammate holds a claim at that station.

The highest score wins. Before walking, the staff member posts a claim naming the station and the patient. A claim expires after the expected travel time plus 4 ticks. The staff member keeps its plan for 5 ticks unless a help request arrives. After that it re-scores every tick while walking and switches only when another station scores strictly higher. It drops a plan at once if the station runs out of unclaimed patients.

The no-claims ablation uses the same scoring and commitment but never posts or reads claims, so its duplicate term is always 0. The FIFO baseline keeps a shared ticket list: a free staff member walks to the patient who joined a queue earliest and is not yet assigned. It ignores help requests and distance and never changes plan while walking.

## Results

From `results/results.md` (mean ± standard deviation over 20 held-out seeds per mode). Weights for the utility policies are the tuned values 0.25 (wait), 1.5 (help), 1.5 (travel) and 1.0 (duplicate).

Steady arrivals, 31.9 patients per shift on average:

| Policy | Completed visits | Mean wait (ticks) | P95 wait (ticks) | Duplicate claims | Blocked move ticks | Walking ticks | Help answered | Help response delay (ticks) | Plan changes |
|---|---|---|---|---|---|---|---|---|---|
| FIFO baseline | 19.4 ± 2.4 | 61.5 ± 26.0 | 104.4 ± 45.1 | 0.0 ± 0.0 | 3.9 ± 2.4 | 239.0 ± 20.8 | 9.4 of 9.8 | 5.8 ± 1.9 | 0.0 ± 0.0 |
| Full policy | 24.3 ± 2.8 | 42.6 ± 20.7 | 77.2 ± 38.0 | 0.0 ± 0.0 | 1.9 ± 1.3 | 193.6 ± 21.8 | 6.2 of 6.2 | 3.6 ± 0.9 | 3.4 ± 2.3 |
| No-claims ablation | 23.0 ± 2.7 | 45.5 ± 21.6 | 80.3 ± 38.2 | 9.6 ± 4.8 | 2.6 ± 1.8 | 214.8 ± 17.9 | 8.8 of 8.8 | 3.6 ± 0.8 | 11.9 ± 4.4 |

Burst arrivals, 37.6 patients per shift on average:

| Policy | Completed visits | Mean wait (ticks) | P95 wait (ticks) | Duplicate claims | Blocked move ticks | Walking ticks | Help answered | Help response delay (ticks) | Plan changes |
|---|---|---|---|---|---|---|---|---|---|
| FIFO baseline | 17.7 ± 2.6 | 77.1 ± 25.1 | 134.3 ± 40.4 | 0.0 ± 0.0 | 3.0 ± 1.9 | 237.8 ± 20.6 | 9.9 of 10.7 | 6.7 ± 1.6 | 0.0 ± 0.0 |
| Full policy | 23.9 ± 2.3 | 58.9 ± 19.8 | 105.8 ± 31.3 | 0.0 ± 0.0 | 2.0 ± 1.4 | 188.8 ± 18.6 | 8.4 of 8.4 | 4.0 ± 0.5 | 3.7 ± 1.9 |
| No-claims ablation | 22.9 ± 2.1 | 61.5 ± 22.1 | 112.2 ± 37.0 | 7.4 ± 4.4 | 2.8 ± 1.6 | 206.0 ± 15.0 | 9.9 of 9.9 | 3.9 ± 0.6 | 9.9 ± 3.8 |

What the numbers show:

- The full policy had a lower mean wait than FIFO on all 20 seeds in both modes and completed more visits on 19 of 20 (one tie each mode). FIFO walks to the oldest ticket wherever it is, so its staff took 239.0 (steady) and 237.8 (burst) steps per shift on average, against 193.6 and 188.8 for the full policy.
- Without claims, the staff started 9.6 (steady) and 7.4 (burst) duplicate trips per shift and changed plans about three times as often. The waiting-time gain from claims is small and not consistent: the full policy had the lower mean wait on 15 of 20 steady seeds and 13 of 20 burst seeds.
- Removing the 5-tick commitment did not lower waiting time (43.4 against 42.6 steady, 59.9 against 58.9 burst) and raised plan changes from 3.4 to 9.6 (steady) and from 3.7 to 8.3 (burst).
- With the draft weights, the full policy's mean wait was 53.9 (steady) and 72.6 (burst). Tuning on training seeds brought it to 42.6 and 58.9.
- The clinic is busy by design. Even the best policy finishes only about 24 of the 32 to 38 patients who arrive in a shift, and mean waits run 40 to 60 ticks.
- Help request counts differ between policies because the scripted player reacts to the queues each policy produces. Compare response delays, not request counts.

The classmate playtest and the 1 to 5 rating planned in the draft have not been collected. In their place, Claude played two pilot shifts as the player and compared each reading of the screen with the internal state. That is an AI pilot, not evidence from human players. It found one misleading tag, which has since been fixed. See [docs/ai-pilot.md](docs/ai-pilot.md).

## Reflection

The design draft set one test above the others. A player watching the floor should be able to say why a staff member changed jobs, and if the player has to guess, the agents have failed even when the waiting times look good. No human player has taken that test yet. The classmate playtest was not run, so the intent tags, reason lines and acknowledgments are on screen but have not been tried by other players. The evaluation measures how the staff behave, not whether a person can read them. A pilot played by Claude showed what that gap can hide. The tag "idle: no one waiting" appeared next to waiting patients on 16 percent of staff-ticks, and no number in the evaluation flagged it. The tag is fixed now (docs/ai-pilot.md). With more time, the playtest would come before any further work on the policy.

The evaluation did answer the two coordination questions from the draft. Claims stop both staff from running to the same patient: the no-claims ablation started 9.6 duplicate trips per steady shift and the full policy none. Their effect on waiting time was small and uneven, though, with the full policy ahead on only 15 of 20 steady seeds and 13 of 20 burst seeds. What claims mostly buy is fewer wasted walks and about a third as many plan changes, which helps readability more than throughput. The draft also listed the 5-tick commitment as a possible cost to waiting time. It was not one. Mean wait was 42.6 ticks with it and 43.4 without in steady mode, and taking it away raised plan changes from 3.4 to 9.6 per shift. Here, stable behavior came almost free.

The draft's arrival rate was wrong, and arithmetic on paper would have caught it before any code ran. One patient every 6 ticks asks two staff for about 2.17 staff-ticks of work per tick when they can give at most 2, before anyone walks. Slowing arrivals to one every 10 ticks made the policy comparison meaningful. The clinic is still overloaded: the best policy finishes about 24 of the 32 to 38 patients who arrive in a shift. That keeps pressure on the player, but it also makes every policy's waiting times look long.

Weight tuning showed how a single objective can trade away the part of the agent the player touches. Tuned only for mean waiting time, the best weight set answered help requests more slowly, 4.26 ticks against 3.41 on the training seeds. The tuning rule therefore caps the travel weight at the help weight, so a help request can always outweigh a walk across the map, and accepts a slightly higher training wait (47.4 against 45.5 ticks). The chosen wait weight sits at the bottom of the grid that was searched, so a finer search could still move it.

Using an AI coding assistant put most of the weight on the design document. Wherever the draft left a detail open, such as how the wait term is normalized, when a walking staff member re-plans or what a hold does to a staff member in mid-walk, the implementation had to pick an answer. Those picks are listed in docs/final-design-notes.md. A more precise draft would have left fewer of them to the assistant, and reading that list was the quickest way to find where the design was still vague.

## AI-use disclosure

The code, tests, evaluation and tuning scripts, and the documentation in this repository (README.md, docs/final-design-notes.md and docs/demo-script.md) were written by Claude (Anthropic), used as a coding assistant, from the design document draft in docs/design.txt. Claude also made the implementation choices listed in docs/final-design-notes.md, ran the tuning and evaluation scripts, and copied their output into the documents without changes. The design document draft was itself drafted with Claude, as its own disclosure states. Claude also added the GitHub Actions workflow and played the AI pilot in docs/ai-pilot.md.

The output was checked in four ways. The 34 tests run on GitHub Actions on Windows, macOS and Linux with Python 3.9 to 3.12. The evaluation was re-run from a clean copy of the repository in a new Python environment and reproduced `results/results.md` exactly. Every number in the documents was compared with the files in `results/`. The pilot compared each reading of the screen with the saved internal state. Setting up the CI runs turned up one portability bug, now fixed: on Windows, `evaluate.py` wrote `results.md` in the system's default encoding, so a rerun there would not have matched the committed file.

What I learned from working this way is in the Reflection section above.
