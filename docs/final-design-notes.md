# Final design notes

These notes compare the implementation with the design document draft of December 7, 2026 (docs/design.txt). They list what changed, what was cut, how ambiguous points were read, and the evaluation numbers, so the draft can be turned into the final design document. All numbers come from `results/results.md`, `results/summary.csv` and `results/tuning_log.txt` as the scripts wrote them.

## Changes from the draft

1. **Arrival rate.** The draft set steady arrivals at one every 6 ticks. Each patient needs 3 + 6 + 2 = 11 staff-ticks of service plus a 2-tick recovery after Consultation, so that rate asks for 11/6 + 2/6 ≈ 2.17 staff-ticks of work per tick from two staff members who can give at most 2, before any walking. In exploratory runs at that rate on 20 training seeds (not kept in results/), every policy finished only about a quarter to a third of the arriving patients. The implementation uses one arrival every 10 ticks on average (a Bernoulli draw per tick). Burst mode still triples the rate for one 30-tick window.
2. **Map layout.** The map is still 12 by 8 with walls, a waiting area and three stations. Each station has two desks, so both staff can serve at the same station at once, which the draft's "a badly overloaded station can still pull both staff" requires. Consultation and Checkout patients sit on benches next to their desks. An interior wall splits the floor and leaves a two-tile opening. Desk-to-desk path lengths are 4 (Registration to Consultation), 4 (Consultation to Checkout) and 6 (Checkout to Registration), and the longest path on the map is 17 tiles. A first layout with stations 7 to 8 tiles apart was dropped after exploratory runs on 10 training seeds showed the full policy spending about 43 percent of staff-ticks walking.
3. **Utility weights.** The draft weights (wait 1.0, help 1.5, travel 0.6, duplicate 2.0) were tuned on the 100 training seeds, as the draft planned. `tune.py` tried 72 combinations (wait 0.25, 0.5, 1.0 or 2.0, travel 0.3, 0.6, 1.2, 1.5, 2.0 or 3.0, duplicate 0.5, 1.0 or 2.0) and kept the help weight at 1.5, because the scripted player is only a stand-in for a person and tuning it would remove the response to requests. The objective was mean waiting time over both modes. The chosen set also had to keep the travel weight at or below the help weight, so that a help request can always outweigh the walk across the map. The result is wait 0.25, help 1.5, travel 1.5, duplicate 1.0, with a training mean wait of 47.432 against 59.274 for the draft weights. Without the cap, the best set (wait 2.0, travel 3.0, duplicate 2.0) reached 45.458 but answered help requests more slowly (4.258 ticks against 3.41). The grid is coarse, and the chosen wait weight sits at its lowest value.
4. **Patients do not walk.** A patient moves to the next queue the moment a service ends and can be served from the next tick. Only staff move on the grid.
5. **Claims and the duplicate penalty.** A claim names a station and a patient and lives for the expected travel time plus 4 ticks, as drafted. With claims on, a station where every waiting patient is already claimed by the teammate is not scored at all. A station where the teammate holds a claim but other patients still wait gets the duplicate penalty. So the same patient is a hard ban and the same station is a soft penalty. A claim is released when its owner starts serving.
6. **Hold.** The draft said a hold lasts "until the request ends". Holds last 20 ticks, like help requests, and pressing the key again releases them. A held staff member works only at its station. If it was walking, it holds at its destination.
7. **Prioritize.** The player selects a station, picks a patient with Up and Down, and presses P to move that patient to the front.
8. **Readability cues.** The abandonment reason is drawn as a second line under the intent tag for 10 ticks instead of replacing the tag, so the player sees both the new plan and why the old one ended. Acknowledgments also last 10 ticks. Besides "Sam has it", a staff member that cannot take a request says "busy: after this patient", "holding: you asked" or "no one waiting at Checkout". A claim is shown as a small flag on the claimed desk.

## Readings chosen where the draft was open

- **Recovering** follows only the longest service, Consultation (6 ticks).
- **Wait term.** The longest current wait at a station divided by max(10, the longest wait at any station), so it stays between 0 and 1 and always favors the most delayed station.
- **Travel term.** Path distance to the nearest free desk of the station divided by 17, the longest path on the map.
- **Re-planning.** After the 5-tick commitment, a walking staff member re-scores every tick and switches only when another station scores strictly higher. A plan is dropped at once when its station runs out of unclaimed patients, even inside the commitment window.
- **Help requests** stay active for the full 20 ticks even after someone arrives. A request at a station with nobody waiting does not pull staff, since only stations with waiting patients are scored.
- **Burst window.** The start tick is drawn from the seed, uniformly between 60 and 210. The steady arrivals of a seed are a subset of its burst arrivals, so the two modes differ only in the burst.
- **FIFO baseline.** A shared ticket list. A free staff member walks to the patient who joined a queue earliest and is not assigned to the teammate. It ignores help requests and distance and never changes plan while walking. Because tickets are assigned, it cannot produce duplicate claims.
- **Scripted player.** Before every tick, if no help request is active, it requests help at the station with the longest queue among stations that have no staff member standing at them and at least 3 waiting patients. The same rule runs for every policy.
- **Order and collisions.** Sam acts before Ana each tick, and ties go to the earlier station. A staff member whose next tile is taken walks around the teammate if a detour exists. In a head-on meeting, Sam waits and Ana detours. After 3 blocked ticks, a staff member side-steps.
- **Seeds.** Training seeds are 0 to 99. Held-out seeds are 1000 to 1019.

## Cut or not done

- **Course platform integration.** The game ships as a standalone Python package, the fallback the draft named.
- **Player-experience rating.** The classmate playtest, the 1 to 5 question and the notes on moments of confusion have not been run as of December 9. If they are not collected before submission, the final design document should say so. Update, December 10: the classmate playtest was still not run. An AI pilot played by Claude ran in its place and found one misleading tag, which was then fixed. See [ai-pilot.md](ai-pilot.md).
- Nothing on the draft's cut list was cut. The keyboard version, the renderer tags, burst mode and the no-claims ablation are all in.

## Evaluation results

Setup: 20 held-out seeds (1000 to 1019), steady and burst modes, 300-tick shifts, the same scripted player for every policy. Values are mean ± standard deviation over the 20 runs of each mode. The utility policies use the tuned weights unless marked.

Steady arrivals (31.9 patients per shift on average):

| Policy | Completed visits | Mean wait | P95 wait | Duplicate claims | Blocked move ticks | Walking ticks | Help answered | Help response delay | Plan changes |
|---|---|---|---|---|---|---|---|---|---|
| FIFO baseline | 19.4 ± 2.4 | 61.5 ± 26.0 | 104.4 ± 45.1 | 0.0 ± 0.0 | 3.9 ± 2.4 | 239.0 ± 20.8 | 9.4 of 9.8 | 5.8 ± 1.9 | 0.0 ± 0.0 |
| Full policy | 24.3 ± 2.8 | 42.6 ± 20.7 | 77.2 ± 38.0 | 0.0 ± 0.0 | 1.9 ± 1.3 | 193.6 ± 21.8 | 6.2 of 6.2 | 3.6 ± 0.9 | 3.4 ± 2.3 |
| No-claims ablation | 23.0 ± 2.7 | 45.5 ± 21.6 | 80.3 ± 38.2 | 9.6 ± 4.8 | 2.6 ± 1.8 | 214.8 ± 17.9 | 8.8 of 8.8 | 3.6 ± 0.8 | 11.9 ± 4.4 |
| No commitment | 23.6 ± 2.9 | 43.4 ± 20.2 | 79.1 ± 35.4 | 0.0 ± 0.0 | 2.6 ± 2.2 | 194.2 ± 22.1 | 7.5 of 7.7 | 3.8 ± 1.2 | 9.6 ± 3.7 |
| Full policy, draft weights | 20.9 ± 2.6 | 53.9 ± 26.4 | 92.1 ± 45.0 | 0.0 ± 0.0 | 3.1 ± 2.2 | 225.4 ± 27.7 | 8.4 of 8.6 | 3.5 ± 1.0 | 6.9 ± 4.7 |

Burst arrivals (37.6 patients per shift on average):

| Policy | Completed visits | Mean wait | P95 wait | Duplicate claims | Blocked move ticks | Walking ticks | Help answered | Help response delay | Plan changes |
|---|---|---|---|---|---|---|---|---|---|
| FIFO baseline | 17.7 ± 2.6 | 77.1 ± 25.1 | 134.3 ± 40.4 | 0.0 ± 0.0 | 3.0 ± 1.9 | 237.8 ± 20.6 | 9.9 of 10.7 | 6.7 ± 1.6 | 0.0 ± 0.0 |
| Full policy | 23.9 ± 2.3 | 58.9 ± 19.8 | 105.8 ± 31.3 | 0.0 ± 0.0 | 2.0 ± 1.4 | 188.8 ± 18.6 | 8.4 of 8.4 | 4.0 ± 0.5 | 3.7 ± 1.9 |
| No-claims ablation | 22.9 ± 2.1 | 61.5 ± 22.1 | 112.2 ± 37.0 | 7.4 ± 4.4 | 2.8 ± 1.6 | 206.0 ± 15.0 | 9.9 of 9.9 | 3.9 ± 0.6 | 9.9 ± 3.8 |
| No commitment | 23.6 ± 3.2 | 59.9 ± 21.5 | 110.4 ± 35.7 | 0.0 ± 0.0 | 2.8 ± 1.8 | 182.4 ± 18.8 | 9.2 of 9.2 | 4.2 ± 0.8 | 8.3 ± 4.1 |
| Full policy, draft weights | 20.1 ± 3.1 | 72.6 ± 27.8 | 124.9 ± 42.8 | 0.0 ± 0.0 | 3.5 ± 2.0 | 230.9 ± 26.9 | 9.8 of 9.8 | 3.8 ± 0.8 | 8.3 ± 4.3 |

Paired by seed (better/same/worse for the first policy, out of 20):

| Comparison | Mode | Mean wait | Completed visits |
|---|---|---|---|
| Full policy vs FIFO baseline | steady | 20/0/0 | 19/1/0 |
| Full policy vs FIFO baseline | burst | 20/0/0 | 19/1/0 |
| Full policy vs No-claims ablation | steady | 15/0/5 | 12/5/3 |
| Full policy vs No-claims ablation | burst | 13/0/7 | 11/3/6 |

## What the results mean for the design questions

- **Do claims stop both staff running to the same patient?** Yes. The no-claims ablation started 9.6 (steady) and 7.4 (burst) duplicate trips per shift, the full policy none. Without claims, staff also changed plans about three times as often (11.9 against 3.4 steady, 9.9 against 3.7 burst), mostly by dropping a trip when the teammate got there first ("dropped Registration: Sam took it"). In `results/runs.csv`, drops average 8.1 of those changes in steady mode and 6.35 in burst mode. The waiting-time benefit is small and not consistent across seeds (better on 15 of 20 steady and 13 of 20 burst seeds). So the case for claims is mainly readability and wasted walking, not throughput.
- **Does the 5-tick commitment raise waiting time?** The draft promised to report this. On the held-out seeds it did not: mean wait was 42.6 with commitment against 43.4 without (steady) and 58.9 against 59.9 (burst). Without commitment, plan changes rose from 3.4 to 9.6 (steady) and from 3.7 to 8.3 (burst).
- **Utility policy against FIFO.** The full policy had a lower mean wait on all 20 seeds in both modes and answered help requests faster (3.6 against 5.8 ticks steady, 4.0 against 6.7 burst). FIFO walks more (239.0 against 193.6 steps per shift in steady mode) because it ignores distance.
- **Help request counts** differ between policies because the scripted player reacts to the queues each policy creates. Response delay is the comparable number.
- **Load.** The clinic stays overloaded at the tuned rate. The full policy finishes about 24 of the 31.9 (steady) or 37.6 (burst) patients who arrive, and mean waits run 40 to 60 ticks. That keeps pressure on the player, but absolute waiting times are long.

## Suggested edits for the final design document

- Replace the "Status of this draft" paragraph with a status line saying the game, tests and evaluation are built, and point to this repository.
- Environment: change the steady rate to one arrival every 10 ticks and give the capacity reason. Add the two desks per station and the patients-do-not-walk simplification.
- Staff agent architecture: report the tuned weights and the tuning rule (training seeds only, help weight fixed, travel weight capped at the help weight).
- Coordination: state the hard ban on an already-claimed patient and the soft penalty on a claimed station.
- Evaluation: replace the planned measurements with the tables above, and either add the playtest results or say the playtest was not run.
- AI-use disclosure: add that Claude (Anthropic) wrote the implementation, tests, evaluation scripts and these notes as a coding assistant.
