"""Playable keyboard version of Clinic Shift.

Usage: python play.py [--seed N] [--mode steady|burst]
                      [--policy full|noclaims|nocommit|full-draft|fifo]
                      [--speed TICKS_PER_SECOND] [--auto] [--paused]
       python play.py --frames DIR [--every K]   (headless, saves PNG frames)
"""

import argparse
import os
import random
import sys
import time

from . import config
from .arrivals import MODES
from .player import ScriptedPlayer
from .policies import POLICY_NAMES
from .sim import Simulation

SPEEDS = (1, 2, 3, 4, 6, 8, 12, 16)


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Clinic Shift: coordinate two AI staff members.")
    p.add_argument("--seed", type=int, default=1, help="arrival seed (default 1)")
    p.add_argument("--mode", choices=MODES, default="burst", help="arrival pattern (default burst)")
    p.add_argument("--policy", choices=POLICY_NAMES, default="full",
                   help="staff policy (default full)")
    p.add_argument("--speed", type=int, default=3, help="ticks per second (default 3)")
    p.add_argument("--auto", action="store_true",
                   help="let the scripted player issue help requests")
    p.add_argument("--paused", action="store_true", help="start paused (press Space to begin)")
    p.add_argument("--frames", metavar="DIR",
                   help="run headless with the scripted player and save PNG frames to DIR")
    p.add_argument("--every", type=int, default=10, help="with --frames, save every K ticks")
    return p.parse_args(argv)


def new_sim(args, seed):
    return Simulation(seed=seed, mode=args.mode, policy=args.policy)


def step_sim(sim, player):
    for s in sim.staff:
        s.prev_pos = s.pos
    if player is not None:
        player.act(sim)
    sim.step()


def save_frames(args):
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    import pygame
    from .render import WIN_H, WIN_W, Renderer

    pygame.init()
    screen = pygame.display.set_mode((WIN_W, WIN_H))
    renderer = Renderer(screen)
    sim = new_sim(args, args.seed)
    player = ScriptedPlayer()
    os.makedirs(args.frames, exist_ok=True)
    ui = {"selected": 0, "cursor": 0, "speed": args.speed, "auto": True}
    while True:
        if sim.tick % args.every == 0 or sim.done:
            renderer.draw(sim, ui)
            path = os.path.join(args.frames, f"tick_{sim.tick:03d}.png")
            pygame.image.save(screen, path)
        if sim.done:
            break
        step_sim(sim, player)
    pygame.quit()
    print(f"saved frames to {args.frames}")
    return sim


def main(argv=None):
    args = parse_args(argv)
    if args.frames:
        save_frames(args)
        return

    import pygame
    from .render import WIN_H, WIN_W, Renderer

    pygame.init()
    pygame.display.set_caption("Clinic Shift")
    screen = pygame.display.set_mode((WIN_W, WIN_H))
    renderer = Renderer(screen)
    clock = pygame.time.Clock()

    seed = args.seed
    sim = new_sim(args, seed)
    player = ScriptedPlayer() if args.auto else None
    speed_i = min(range(len(SPEEDS)), key=lambda i: abs(SPEEDS[i] - args.speed))
    ui = {"selected": 0, "cursor": 0, "paused": args.paused, "auto": args.auto,
          "speed": SPEEDS[speed_i], "flash": "", "flash_until": 0.0}
    acc = 0.0

    def flash(msg):
        ui["flash"] = msg
        ui["flash_until"] = time.time() + 2.0

    running = True
    while running:
        dt = clock.tick(60) / 1000.0
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                key = event.key
                queue = sim.queues[ui["selected"]]
                if key == pygame.K_ESCAPE:
                    running = False
                elif key in (pygame.K_1, pygame.K_2, pygame.K_3):
                    ui["selected"] = key - pygame.K_1
                    ui["cursor"] = 0
                elif key == pygame.K_UP:
                    ui["cursor"] = max(0, ui["cursor"] - 1)
                elif key == pygame.K_DOWN:
                    ui["cursor"] = min(max(0, len(queue) - 1), ui["cursor"] + 1)
                elif key == pygame.K_h:
                    st = ui["selected"]
                    if not sim.request_help(st):
                        flash(f"Help at {config.STATIONS[st]} is already active")
                elif key == pygame.K_p:
                    if queue and ui["cursor"] < len(queue):
                        if sim.prioritize(ui["selected"], queue[ui["cursor"]].pid):
                            ui["cursor"] = 0
                elif key == pygame.K_s:
                    sim.toggle_hold(0)
                elif key == pygame.K_a:
                    sim.toggle_hold(1)
                elif key == pygame.K_SPACE:
                    ui["paused"] = not ui["paused"]
                elif key in (pygame.K_PLUS, pygame.K_EQUALS, pygame.K_KP_PLUS):
                    speed_i = min(len(SPEEDS) - 1, speed_i + 1)
                    ui["speed"] = SPEEDS[speed_i]
                elif key in (pygame.K_MINUS, pygame.K_KP_MINUS):
                    speed_i = max(0, speed_i - 1)
                    ui["speed"] = SPEEDS[speed_i]
                elif key == pygame.K_r:
                    sim = new_sim(args, seed)
                    acc = 0.0
                elif key == pygame.K_n:
                    seed = random.randrange(100, 10_000)
                    sim = new_sim(args, seed)
                    acc = 0.0
                    flash(f"New seed {seed}")
                elif key == pygame.K_F12:
                    os.makedirs("screenshots", exist_ok=True)
                    path = os.path.join("screenshots", f"seed{seed}_tick{sim.tick:03d}.png")
                    pygame.image.save(screen, path)
                    flash(f"Saved {path}")

        queue = sim.queues[ui["selected"]]
        ui["cursor"] = min(ui["cursor"], max(0, len(queue) - 1))

        if not ui["paused"] and not sim.done:
            acc += dt * ui["speed"]
            while acc >= 1.0 and not sim.done:
                step_sim(sim, player)
                acc -= 1.0
        if time.time() > ui["flash_until"]:
            ui["flash"] = ""
        frac = 1.0 if (ui["paused"] or sim.done) else min(1.0, acc)
        renderer.draw(sim, ui, frac)
        pygame.display.flip()

    pygame.quit()


if __name__ == "__main__":
    sys.exit(main())
