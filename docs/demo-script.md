# Demo video shot list (about 2:45)

Record the game window and a terminal. Every command runs from the repository root with the virtual environment active (`source .venv/bin/activate`). The game window is 1238 by 688 pixels. The lines under "Say" are short on purpose. Read them as written or in your own words.

## Before recording

- Run `python -m pytest` and `python evaluate.py` once, so both outputs are fresh and fast to show.
- Open `results/results.md` (or the Results section of README.md) in an editor or browser tab for shot 6.
- Practice shot 3 once. The burst on seed 1 starts at tick 94, and the waiting area fills during ticks 94 to 124.

## Shot 1. Title and premise (0:00 to 0:15)

Show: run `python play.py --paused`. The window opens at tick 0.

Say:
- "This is Clinic Shift, my final project for Game AI."
- "I play the clinic coordinator. Two AI staff members, Sam and Ana, do all the walking and serving."
- "I can't move them. I can only ask."

## Shot 2. Reading the floor (0:15 to 0:45)

Show: press Space. Let the shift run at speed 3 for about 10 seconds. Point the cursor at the waiting area, a bench, Sam's tag, Sam's destination line and the flag on the desk.

Say:
- "Patients go through Registration, Consultation and Checkout."
- "Their color shows how long they have waited."
- "Each staff member picks a station with a utility score. It weighs the longest wait, my help requests, walking distance, and whether the teammate already claimed it."
- "The tag says where it is going and why. The line shows the destination."
- "The flag is a claim. It tells the teammate to leave that patient alone."

## Shot 3. Asking for help (0:45 to 1:15)

Show: keep playing until the panel says "burst NOW" (tick 94). When the waiting area holds three or more patients, press 1 and then H. Wait for one staff member to turn toward Registration. Pause with Space so the tags can be read, then resume.

Say:
- "A burst just started. I'll ask for help at Registration."
- "One staff member heads to Registration. The yellow line under its name gives the reason."
- "The other one stays put, and its green line says who has it. So I know the request was heard."
- "After choosing, a staff member keeps its job for five ticks unless I ask for help. That stops them flickering between jobs."

## Shot 4. Hold and prioritize (1:15 to 1:35)

Show: press S to hold Sam. Point at Sam's tag ("holding at ...: you asked") and the red ring. Then press 2, press Down once or twice to pick a red patient, and press P. The patient moves to the front of the Consultation queue. Press S again to release Sam.

Say:
- "Hold keeps Sam at the current station for 20 ticks. The red ring marks it."
- "Prioritize moves a patient who has waited too long to the front."

## Shot 5. What claims buy (1:35 to 2:00)

Show: quit with Esc. Run `python play.py --policy noclaims --speed 1`. Watch the first 20 ticks. At tick 2 both Sam and Ana walk to the same patient at Registration. At tick 5 Ana turns back with "dropped Registration: Sam took it". The same thing happens at Consultation (tick 10) and Checkout (tick 19). If there is time, run `python play.py --speed 1` next and show that with claims only Sam walks to that first patient.

Say:
- "This is the ablation without claims."
- "Both staff chase the same patient, and one has to turn back."
- "With claims, only one goes."

## Shot 6. Results (2:00 to 2:30)

Show: the terminal running `python evaluate.py` (it finishes in a few seconds), then the results table.

Say:
- "I tested on 20 held-out seeds in steady and burst modes, with the same scripted player."
- "Against a first-in, first-out baseline, the full policy cut mean wait from 61.5 to 42.6 ticks in steady mode, and from 77.1 to 58.9 in burst mode."
- "It had the lower mean wait on all 20 seeds in both modes."
- "Without claims, the staff made about 10 duplicate trips per shift in steady mode and about 7 in burst mode. With claims they made none."
- "The waiting-time gain from claims was small, so claims mostly buy readability and less wasted walking."
- "Removing the five-tick commitment didn't lower waiting time. Plan changes went from 3.4 to 9.6 per shift in steady mode."

## Shot 7. What changed and what's missing (2:30 to 2:45)

Show: docs/final-design-notes.md, scrolled to "Changes from the draft".

Say:
- "The draft's arrival rate was more work than two staff can do, so I slowed it to one patient every 10 ticks."
- "I tuned the utility weights on separate training seeds only."
- "The code was written with Claude, from Anthropic, as a coding assistant. The README has the full disclosure."

If the classmate playtest has been run, add one line with its result here. If it has not, say: "I didn't get to run the classmate playtest."
