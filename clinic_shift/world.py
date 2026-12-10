"""Static clinic map and grid pathfinding.

Legend:
  #  wall
  .  floor (staff can walk)
  w  waiting area (Registration queue sits here, staff cannot walk)
  b  bench (Consultation or Checkout queue sits here, staff cannot walk)
  R  Registration desk (staff stand here to serve)
  C  Consultation desk
  K  Checkout desk
"""

from collections import deque

LAYOUT = (
    "############",
    "#ww.RR.bbb.#",
    "#ww....CC..#",
    "#ww..#.....#",
    "#ww..#.....#",
    "#....#KK...#",
    "#....#bbb..#",
    "############",
)

GRID_W = len(LAYOUT[0])
GRID_H = len(LAYOUT)

DESK_CHARS = ("R", "C", "K")  # index matches config.STATIONS
WALKABLE = set(".RCK")

STAFF_START = ((3, 3), (8, 3))

# Where each station's queue is drawn (tiles that hold seated patients).
QUEUE_AREAS = (
    tuple((x, y) for y in range(1, 5) for x in (1, 2)),  # waiting area
    ((7, 1), (8, 1), (9, 1)),  # consultation bench
    ((6, 6), (7, 6), (8, 6)),  # checkout bench
)

NEIGHBORS = ((1, 0), (-1, 0), (0, 1), (0, -1))


def tile(x, y):
    return LAYOUT[y][x]


def is_walkable(pos):
    x, y = pos
    if not (0 <= x < GRID_W and 0 <= y < GRID_H):
        return False
    return LAYOUT[y][x] in WALKABLE


def station_desks():
    """Return a tuple of desk-position tuples, one per station."""
    desks = [[] for _ in DESK_CHARS]
    for y, row in enumerate(LAYOUT):
        for x, ch in enumerate(row):
            if ch in DESK_CHARS:
                desks[DESK_CHARS.index(ch)].append((x, y))
    return tuple(tuple(d) for d in desks)


DESKS = station_desks()
WALKABLE_TILES = tuple(
    (x, y) for y in range(GRID_H) for x in range(GRID_W) if is_walkable((x, y))
)


def bfs_distances(start, blocked=frozenset()):
    """Grid distances from start to every reachable walkable tile."""
    dist = {start: 0}
    frontier = deque([start])
    while frontier:
        cur = frontier.popleft()
        for dx, dy in NEIGHBORS:
            nxt = (cur[0] + dx, cur[1] + dy)
            if nxt in dist or nxt in blocked or not is_walkable(nxt):
                continue
            dist[nxt] = dist[cur] + 1
            frontier.append(nxt)
    return dist


def find_path(start, goal, blocked=frozenset()):
    """Shortest path from start to goal as a list of steps (start excluded).

    Returns [] if start == goal and None if goal cannot be reached. Neighbor
    order is fixed, so paths are deterministic.
    """
    if start == goal:
        return []
    prev = {start: None}
    frontier = deque([start])
    while frontier:
        cur = frontier.popleft()
        if cur == goal:
            break
        for dx, dy in NEIGHBORS:
            nxt = (cur[0] + dx, cur[1] + dy)
            if nxt in prev or nxt in blocked or not is_walkable(nxt):
                continue
            prev[nxt] = cur
            frontier.append(nxt)
    if goal not in prev:
        return None
    path = []
    cur = goal
    while cur != start:
        path.append(cur)
        cur = prev[cur]
    path.reverse()
    return path


# Static all-pairs distances (the map is tiny: under 60 walkable tiles).
DIST = {t: bfs_distances(t) for t in WALKABLE_TILES}
MAX_DIST = max(d for table in DIST.values() for d in table.values())


def distance(a, b):
    return DIST[a].get(b, MAX_DIST * 2)
