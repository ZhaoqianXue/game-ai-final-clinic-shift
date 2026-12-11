# AI pilot playthrough

The classmate playtest planned in the design draft was not run. In its place, Claude (Anthropic), the AI assistant that built the game, played two pilot shifts as the player on December 10, 2026. This is a pilot by an AI model reading screenshots. It is not evidence from human players, and its rating is not a player rating.

## Method

- Shift A: seed 501, steady arrivals. Shift B: seed 502, burst arrivals. Both with the full policy.
- At each checkpoint the game was stopped and the rendered screen saved as an image. The pilot read only that image, wrote down what each staff member was doing and why, and chose its commands. The internal state (each staff member's state, plan and tag, the queues and the metrics) was saved to a separate file and compared with the reading afterwards.
- Commands were applied at the tick they were chosen, the same as a key press between ticks.
- Shift A had 8 checkpoints and shift B had 13, so there were 42 staff readings (21 checkpoints, two staff each).
- After tick 175 in shift B the pilot once printed the hidden state at ticks 200, 215 and 230 to choose checkpoints. To keep the reads screen-only it then switched to a fixed 30-tick grid and did not use those values for any decision.

## Results

| | Shift A (steady) | Shift B (burst) |
|---|---|---|
| Commands | 2 help requests | 3 help requests, 1 hold |
| Staff readings explained from the screen | 12 of 16 | 20 of 26 |
| Completed visits | 26 of 29 | 25 of 35 |
| Mean wait | 27.9 | 38.3 |
| Help requests answered | 2 of 2, mean delay 2.5 | 3 of 3, mean delay 4.0 |
| Duplicate claims | 0 | 0 |

All 10 readings that could not be explained had the same cause. The tag said "idle: no one waiting" while patients waited, several times at that staff member's own desk. At tick 115 of shift B both staff showed it at once while 8 patients waited at Consultation.

![Before the fix: both staff say "idle: no one waiting" while 8 patients wait at Consultation](pilot/b-t115-before-fix.png)

Other observations:

- Every command got a response that could be read on screen: the "helping: you asked" tag and its line, the green "busy: after this patient" note, a "switched: help at Checkout" reason, and "hold ended" in the log.
- One problem came from the pilot's own commands. In shift B, a help request and a hold at Consultation kept both staff there for about 20 ticks while Checkout grew to 8 waiting. The red patient markers and the queue panel made the backlog visible.
- Moving a patient to the front never helped. Every queue the pilot inspected was already in order of total wait.
- When the two staff stand side by side their tags overlap. The side panel still shows both.

![Four ticks after a help request: Ana walks to the flagged desk, Sam says he is busy after this patient](pilot/b-t064-help.png)

On the planned 1 to 5 question (how clearly did the staff adapt and show their intentions), the pilot gave 3 before the fix.

## The fix

On the 40 held-out evaluation runs (seeds 1000 to 1019, both modes, full policy) the idle tag appeared on 5353 of 24,000 staff-ticks, and on 3864 of them a patient who could be served was waiting. Most of these (3218) were the tick after a service or a short break ends. The state machine returns to Choosing at the end of that tick and picks the next job on the following one, and the tag treated every Choosing tick as idle. Another 554 were ticks when the teammate had claimed every waiting patient.

The tag now says "choosing next job" when a patient is waiting (3310 staff-ticks), "waiting: Sam has them" or "waiting: Ana has them" when the teammate has claimed every waiting patient (554), and "idle: no one waiting" only when nobody can be served (1489). Only the displayed text changed. The evaluation still reproduces results/results.md byte for byte.

With the new text, all 10 moments the pilot could not explain read "choosing next job", and in each one the staff member started a job on the next tick. The pilot did not replay the shifts after the fix, so there is no second rating.

![After the fix: the same moment reads "choosing next job"](pilot/b-t115-after-fix.png)
