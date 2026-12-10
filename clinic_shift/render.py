"""Pygame renderer. Reads the simulation, never changes it.

Readable-intent cues (design section "Making intent readable"):
  * a line from each staff member to its destination desk, with a claim flag
    on the desk when the staff member holds a claim
  * a tag above each staff member ("to Consultation: queue 4",
    "helping: you asked", "serving P12 3/6")
  * a second line naming the reason for 10 ticks after a plan is abandoned
  * an acknowledgment line ("Sam has it") when a help request goes to the
    teammate
"""

import pygame

from . import config
from .sim import RECOVERING, SERVING, TRAVELING
from .world import DESKS, GRID_H, GRID_W, LAYOUT, QUEUE_AREAS

TILE = 64
MAP_W, MAP_H = GRID_W * TILE, GRID_H * TILE
PANEL_W = 470
LOG_H = 176
WIN_W, WIN_H = MAP_W + PANEL_W, MAP_H + LOG_H

BG = (30, 34, 40)
PANEL_BG = (38, 43, 51)
TEXT = (232, 232, 228)
DIM = (150, 156, 166)
FLOOR = (233, 229, 219)
FLOOR_LINE = (220, 215, 203)
WALL = (58, 63, 71)
WAITING = (214, 228, 240)
BENCH = (228, 214, 190)
STATION_COLORS = ((74, 144, 217), (142, 107, 191), (224, 145, 58))
STAFF_COLORS = ((42, 157, 143), (231, 111, 81))
REASON = (250, 210, 90)
ACK = (140, 220, 150)
HELP = (220, 60, 60)
WAIT_COLORS = ((92, 184, 92), (240, 173, 78), (217, 83, 79))


def wait_color(wait):
    if wait < 10:
        return WAIT_COLORS[0]
    if wait < 25:
        return WAIT_COLORS[1]
    return WAIT_COLORS[2]


def tile_rect(pos):
    return pygame.Rect(pos[0] * TILE, pos[1] * TILE, TILE, TILE)


def tile_center(pos):
    return (pos[0] * TILE + TILE // 2, pos[1] * TILE + TILE // 2)


class Renderer:
    def __init__(self, screen):
        self.screen = screen
        self.font_s = pygame.font.Font(None, 19)
        self.font = pygame.font.Font(None, 23)
        self.font_b = pygame.font.Font(None, 27)
        self.font_l = pygame.font.Font(None, 40)
        self.font_xl = pygame.font.Font(None, 64)

    # ------------------------------------------------------------------
    def text(self, txt, pos, font=None, color=TEXT, center=False):
        surf = (font or self.font).render(txt, True, color)
        rect = surf.get_rect()
        if center:
            rect.center = pos
        else:
            rect.topleft = pos
        self.screen.blit(surf, rect)
        return rect

    def draw(self, sim, ui, frac=1.0):
        self.screen.fill(BG)
        self.draw_map(sim, ui)
        self.draw_queues(sim, ui)
        self.draw_staff(sim, frac)
        self.draw_panel(sim, ui)
        self.draw_log(sim)
        if sim.done:
            self.draw_summary(sim)
        elif ui.get("paused"):
            self.banner("PAUSED  (Space to resume)")
        if ui.get("flash"):
            self.text(ui["flash"], (12, MAP_H - 30), self.font_b, REASON)

    def banner(self, msg):
        surf = self.font_l.render(msg, True, TEXT)
        rect = surf.get_rect(center=(MAP_W // 2, MAP_H // 2))
        box = rect.inflate(30, 20)
        pygame.draw.rect(self.screen, (20, 22, 26), box, border_radius=8)
        self.screen.blit(surf, rect)

    # ------------------------------------------------------------------
    def draw_map(self, sim, ui):
        for y, row in enumerate(LAYOUT):
            for x, ch in enumerate(row):
                r = tile_rect((x, y))
                if ch == "#":
                    pygame.draw.rect(self.screen, WALL, r)
                elif ch == "w":
                    pygame.draw.rect(self.screen, WAITING, r)
                    pygame.draw.rect(self.screen, FLOOR_LINE, r, 1)
                elif ch == "b":
                    pygame.draw.rect(self.screen, BENCH, r)
                    pygame.draw.rect(self.screen, FLOOR_LINE, r, 1)
                else:
                    pygame.draw.rect(self.screen, FLOOR, r)
                    pygame.draw.rect(self.screen, FLOOR_LINE, r, 1)

        pulse = (pygame.time.get_ticks() // 300) % 2 == 0
        for st, desks in enumerate(DESKS):
            color = STATION_COLORS[st]
            for desk in desks:
                r = tile_rect(desk).inflate(-8, -8)
                pygame.draw.rect(self.screen, color, r, border_radius=6)
                pygame.draw.rect(self.screen, (255, 255, 255), r, 2, border_radius=6)
            box = tile_rect(desks[0]).union(tile_rect(desks[-1]))
            if sim.help_active(st) and not sim.done:
                pygame.draw.rect(self.screen, HELP, box.inflate(6, 6), 4 if pulse else 2,
                                 border_radius=8)
            if ui.get("selected") == st:
                pygame.draw.rect(self.screen, (255, 255, 255), box.inflate(12, 12), 2,
                                 border_radius=10)

        # Station labels on the wall row next to each station.
        labels = ((DESKS[0], 0), (DESKS[1], 0), (DESKS[2], GRID_H - 1))
        for st, (desks, row) in enumerate(labels):
            cx = (desks[0][0] + desks[-1][0] + 1) * TILE // 2
            n = len(sim.queues[st])
            label = f"{st + 1}  {config.STATIONS[st]}  ({n})"
            help_req = next((r for r in sim.active_help() if r.station == st), None)
            if help_req is not None and not sim.done:
                label += f"  HELP {help_req.until_tick - sim.tick}"
            rect = self.text(label, (cx, row * TILE + TILE // 2), self.font_b,
                             STATION_COLORS[st], center=True)
            if help_req is not None and not sim.done:
                tail = self.font_b.render(f"HELP {help_req.until_tick - sim.tick}", True, HELP)
                self.screen.blit(tail, (rect.right - tail.get_width(), rect.y))
        self.text("waiting area", (2 * TILE, 5 * TILE - 22), self.font_s, DIM, center=True)

    def draw_queues(self, sim, ui):
        for st, area in enumerate(QUEUE_AREAS):
            # Registration fills the waiting area from the desk side.
            tiles = list(area)
            if st == 0:
                tiles.sort(key=lambda p: (p[1], -p[0]))
            slots = []
            for t in tiles:
                x0, y0 = t[0] * TILE, t[1] * TILE
                for dy in (0, 1):
                    for dx in (0, 1):
                        slots.append((x0 + 16 + dx * 32, y0 + 16 + dy * 32))
            queue = sim.queues[st]
            shown = queue[: len(slots)]
            for i, p in enumerate(shown):
                c = slots[i]
                ready = p.queue_enter_tick <= sim.tick
                color = wait_color(sim.current_wait(p)) if ready else (190, 190, 190)
                pygame.draw.circle(self.screen, color, c, 13)
                pygame.draw.circle(self.screen, (60, 60, 60), c, 13, 1)
                self.text(str(p.pid), c, self.font_s, (20, 20, 20), center=True)
                if ui.get("selected") == st and ui.get("cursor", 0) == i:
                    pygame.draw.circle(self.screen, (20, 20, 20), c, 16, 3)
            extra = len(queue) - len(shown)
            if extra > 0:
                last = tile_rect(tiles[-1])
                self.text(f"+{extra}", (last.right - 4, last.bottom - 14), self.font_b, HELP,
                          center=True)

    def draw_staff(self, sim, frac):
        # Destination lines and claim flags first, so tags sit on top.
        for s in sim.staff:
            color = STAFF_COLORS[s.sid]
            px, py = self.staff_pixel(s, frac)
            if s.state == TRAVELING and s.plan is not None:
                end = tile_center(s.plan.desk)
                pygame.draw.line(self.screen, color, (px, py), end, 4)
                pygame.draw.circle(self.screen, color, end, 8, 3)
            claim = sim.claims.get(s.sid)
            if claim is not None and s.plan is not None:
                fx, fy = tile_rect(s.plan.desk).topleft
                pygame.draw.line(self.screen, (40, 40, 40), (fx + 8, fy + 6), (fx + 8, fy + 28), 2)
                pygame.draw.polygon(self.screen, color,
                                    [(fx + 9, fy + 6), (fx + 26, fy + 11), (fx + 9, fy + 16)])

        for s in sim.staff:
            color = STAFF_COLORS[s.sid]
            px, py = self.staff_pixel(s, frac)
            pygame.draw.circle(self.screen, color, (px, py), 20)
            ring = (255, 255, 255)
            if sim.is_held(s):
                ring = HELP
            pygame.draw.circle(self.screen, ring, (px, py), 20, 3)
            self.text(s.name[0], (px, py), self.font_b, (255, 255, 255), center=True)
            if s.state == SERVING:
                total = config.SERVICE_TICKS[s.service_station]
                done = total - s.service_left
                bar = pygame.Rect(px - 20, py + 24, 40, 6)
                pygame.draw.rect(self.screen, (80, 80, 80), bar)
                pygame.draw.rect(self.screen, color, (bar.x, bar.y, bar.w * done // total, bar.h))
            elif s.state == RECOVERING:
                self.text("zz", (px + 16, py - 26), self.font, DIM)
            self.draw_tag(sim, s, px, py)

    def staff_pixel(self, s, frac):
        prev = getattr(s, "prev_pos", s.pos)
        ax, ay = tile_center(prev)
        bx, by = tile_center(s.pos)
        return (int(ax + (bx - ax) * frac), int(ay + (by - ay) * frac))

    def draw_tag(self, sim, s, px, py):
        lines = [(sim.intent_tag(s), TEXT)]
        if sim.reason_line(s):
            lines.append((sim.reason_line(s), REASON))
        if sim.ack_line(s):
            lines.append((sim.ack_line(s), ACK))
        surfs = [self.font.render(f"{s.name}: {lines[0][0]}", True, lines[0][1])]
        surfs += [self.font.render(t, True, c) for t, c in lines[1:]]
        w = max(x.get_width() for x in surfs) + 12
        h = sum(x.get_height() for x in surfs) + 8
        box = pygame.Rect(0, 0, w, h)
        box.midbottom = (px, py - 24)
        if box.top < 2:
            box.midtop = (px, py + 30)
        box.clamp_ip(pygame.Rect(0, 0, MAP_W, MAP_H))
        pygame.draw.rect(self.screen, (25, 28, 33), box, border_radius=6)
        pygame.draw.rect(self.screen, STAFF_COLORS[s.sid], box, 2, border_radius=6)
        y = box.y + 4
        for surf in surfs:
            self.screen.blit(surf, (box.x + 6, y))
            y += surf.get_height()

    # ------------------------------------------------------------------
    def draw_panel(self, sim, ui):
        x0 = MAP_W
        pygame.draw.rect(self.screen, PANEL_BG, (x0, 0, PANEL_W, WIN_H))
        x = x0 + 16
        y = 10
        self.text("CLINIC SHIFT", (x, y), self.font_l)
        self.text(f"tick {min(sim.tick, sim.shift_ticks)} / {sim.shift_ticks}",
                  (x0 + PANEL_W - 150, y + 8), self.font_b)
        y += 36
        mode = sim.mode
        win = sim.schedule.burst_window
        if win:
            lo, hi = win
            if lo <= sim.tick < hi:
                mode = "burst NOW"
            elif sim.tick < lo:
                mode = "burst mode"
        auto = "  auto player" if ui.get("auto") else ""
        self.text(f"seed {sim.seed}   {mode}   policy {sim.policy.name}   x{ui.get('speed', 1)}{auto}",
                  (x, y), self.font, DIM)
        y += 30

        self.text("STAFF", (x, y), self.font_b, DIM)
        y += 24
        for s in sim.staff:
            pygame.draw.circle(self.screen, STAFF_COLORS[s.sid], (x + 8, y + 9), 8)
            held = "  [HOLD]" if sim.is_held(s) else ""
            self.text(f"{s.name}  {s.state}{held}", (x + 22, y), self.font_b)
            y += 22
            self.text(sim.intent_tag(s), (x + 22, y), self.font)
            y += 20
            extra = sim.reason_line(s) or sim.ack_line(s)
            if extra:
                self.text(extra, (x + 22, y), self.font, REASON if sim.reason_line(s) else ACK)
            y += 22

        y += 4
        self.text("STATIONS", (x, y), self.font_b, DIM)
        y += 24
        for st in range(len(config.STATIONS)):
            waiting = sim.waiting(st)
            longest = max((sim.current_wait(p) for p in waiting), default=0)
            sel = ui.get("selected") == st
            marker = ">" if sel else " "
            color = STATION_COLORS[st]
            self.text(f"{marker} {st + 1} {config.STATIONS[st]}", (x, y), self.font_b, color)
            info = f"queue {len(sim.queues[st])}  longest {longest}"
            self.text(info, (x + 200, y + 2), self.font)
            if sim.help_active(st) and not sim.done:
                self.text("HELP", (x + 395, y), self.font_b, HELP)
            y += 24

        y += 6
        st = ui.get("selected", 0)
        self.text(f"QUEUE  {config.STATIONS[st]}", (x, y), self.font_b, DIM)
        y += 24
        queue = sim.queues[st]
        cur = ui.get("cursor", 0)
        start = max(0, min(cur - 2, len(queue) - 5))
        for i in range(start, min(len(queue), start + 5)):
            p = queue[i]
            mark = ">" if i == cur else " "
            self.text(f"{mark} P{p.pid}   waiting {sim.current_wait(p)}   total wait {p.total_wait}",
                      (x + 6, y), self.font, wait_color(sim.current_wait(p)))
            y += 20
        if not queue:
            self.text("  empty", (x + 6, y), self.font, DIM)
            y += 20
        y = max(y, 458)

        m = sim.metrics()
        self.text("SHIFT SO FAR", (x, y), self.font_b, DIM)
        y += 24
        self.text(f"completed {m['completed']}   arrived {m['arrivals']}   "
                  f"mean wait {m['mean_wait']:.1f}", (x, y), self.font)
        y += 20
        self.text(f"help requests {m['help_requests']}   staff arrived {m['help_answered']}",
                  (x, y), self.font)
        y += 28

        self.text("CONTROLS", (x, y), self.font_b, DIM)
        y += 22
        for line in ("1 2 3 select station    H request help there",
                     "Up/Down pick patient    P move patient to front",
                     "S hold/release Sam      A hold/release Ana",
                     "Space pause   +/- speed   R restart   N new seed",
                     "F12 screenshot   Esc quit"):
            self.text(line, (x, y), self.font_s, TEXT)
            y += 18

    def draw_log(self, sim):
        y0 = MAP_H
        pygame.draw.rect(self.screen, (24, 27, 32), (0, y0, MAP_W, LOG_H))
        self.text("WHAT JUST HAPPENED", (12, y0 + 8), self.font_b, DIM)
        y = y0 + 32
        for tick, msg in sim.events[-7:]:
            color = TEXT
            if msg.startswith("You:"):
                color = REASON
            elif "switched" in msg or "dropped" in msg:
                color = (250, 170, 120)
            elif "has it" in msg:
                color = ACK
            self.text(f"t{tick:>3}  {msg}", (12, y), self.font, color)
            y += 20

    def draw_summary(self, sim):
        m = sim.metrics()
        overlay = pygame.Surface((MAP_W, MAP_H), pygame.SRCALPHA)
        overlay.fill((10, 12, 15, 215))
        self.screen.blit(overlay, (0, 0))
        cx = MAP_W // 2
        self.text("Shift over", (cx, 90), self.font_xl, TEXT, center=True)
        delay = m["mean_help_delay"]
        delay_txt = "n/a" if delay != delay else f"{delay:.1f} ticks"
        lines = (
            f"Completed visits: {m['completed']} of {m['arrivals']} patients",
            f"Mean wait: {m['mean_wait']:.1f} ticks    95th percentile: {m['p95_wait']:.1f}",
            f"Help requests: {m['help_requests']}    staff arrived: {m['help_answered']}"
            f"    mean delay: {delay_txt}",
            f"Duplicate claims: {m['duplicate_claims']}    plan changes: {m['plan_changes']}"
            f"    blocked moves: {m['blocked_ticks']}",
            "",
            "R replay this seed    N new seed    Esc quit",
        )
        y = 160
        for line in lines:
            self.text(line, (cx, y), self.font_b, TEXT, center=True)
            y += 38
