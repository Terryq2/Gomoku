"""Independent exact-five oracle and deterministic fixture generation.

Run python -m benchmarks.fixtures to regenerate the checked-in cases.
"""
import json
from collections import defaultdict
from pathlib import Path
from random import Random

SIZE = 15
DIRECTORY = Path(__file__).with_name("positions")
CELLS = [(x, y) for x in range(SIZE) for y in range(SIZE)]
COUNTS = dict(win=100, block=100, open_four=100, broken_four=100,
              double_threat=100, forced_win=200, defense=200, edge_overline=100)


def segments():
    for x, y in CELLS:
        for dx, dy in [(1, 0), (0, 1), (1, 1), (1, -1)]:
            if (x + 4*dx, y + 4*dy) in CELLS:
                line = {(x + i*dx, y + i*dy) for i in range(5)}
                yield line, (x - dx, y - dy), (x + 5*dx, y + 5*dy)


LINES = list(segments())


def threats(own, other):
    """Return immediate wins and moves creating two distinct winning replies."""
    wins = set()
    replies = defaultdict(set)
    for line, before, after in LINES:
        if not line.isdisjoint(other) or before in own or after in own:
            continue
        missing = line - own
        if not missing:
            raise ValueError("Position already won")
        if len(missing) == 1:
            wins.update(missing)
        elif len(missing) == 2:
            a, b = missing
            replies[a].add(b)
            replies[b].add(a)
    return wins, {p: ends for p, ends in replies.items() if len(ends) >= 2}


def answers(category, moves):
    """Solve the objective from the stones alone, without the search heuristic."""
    moves = list(map(tuple, moves))
    if len(set(moves)) != len(moves) or not set(moves).issubset(CELLS):
        raise ValueError("Invalid or repeated coordinates")
    turn = len(moves) % 2
    own, other = set(moves[turn::2]), set(moves[1-turn::2])
    wins, forks = threats(own, other)
    losses, enemy_forks = threats(other, own)
    if category in ("win", "broken_four", "edge_overline"):
        return wins
    if wins:
        return set()
    if category == "block":
        return losses if len(losses) == 1 else set()
    if category == "forced_win":
        return losses.intersection(forks) if len(losses) == 1 else set()
    if losses:
        return set()
    if category in ("open_four", "double_threat"):
        return set(forks)
    if category != "defense":
        raise ValueError(category)
    if forks or not enemy_forks:
        return set()
    # A fork is neutralized by occupying its start or reducing its replies
    # to one. A single stone cannot remove two distinct replies.
    safe = set(CELLS)
    for start, replies in enemy_forks.items():
        safe.intersection_update({start} | (replies if len(replies) == 2 else set()))
    return safe


def puzzle(rng, category, parity):
    """Plant a motif, vary its orientation and add distractors for both sides."""
    while True:
        own, other = [], []
        if category in ("win", "block"):
            own = [(x, 0) for x in range(1, 5)]
            other = [(5, 0)]
            if category == "block":
                own, other = other, own
        elif category == "broken_four":
            gap = rng.randint(1, 3)
            own = [(x - gap, 0) for x in range(5) if x != gap]
        elif category == "edge_overline":
            own = [(x, 0) for x in range(1, 5)]
            own += [(x, 3) for x in (0, 1, 2, 4, 5)]
        elif category == "open_four":
            own = [(-1, 0), (1, 0), (2, 0)]
        else:
            # Two intersecting broken fours, each missing the shared center.
            own = [(1, 0), (3, 0), (4, 0), (0, -1), (0, -3), (0, -4)]
            if category == "defense":
                own, other = other, own
            elif category == "forced_win":
                other = [(i, i) for i in (-2, -1, 1, 2)]

        origin = 0 if category == "edge_overline" else rng.randint(4, 8)
        row = rng.randint(5, 9)
        dx, dy = rng.choice([(1, 0), (0, 1), (1, 1), (1, -1)])
        if category == "edge_overline":
            dx, dy = 1, 0
        flip = rng.randrange(2)

        def transform(p):
            x, y = p
            a, b = origin + dx*x - dy*y, row + dy*x + dx*y
            return (SIZE - 1 - a if flip else a, b)

        own, other = list(map(transform, own)), list(map(transform, other))
        target = transform((0, 0))
        used = set(own + other + [target])
        if not used.issubset(CELLS):
            continue
        spare = [p for p in CELLS if p not in used]
        rng.shuffle(spare)
        count = rng.randint(max(7, len(own), len(other)), 15)
        own.extend(spare.pop() for _ in range(count - len(own)))
        other.extend(spare.pop() for _ in range(count + parity - len(other)))
        rng.shuffle(own)
        rng.shuffle(other)
        first, second = (other, own) if parity else (own, other)
        moves = [p for pair in zip(first, second) for p in pair] + first[count:]
        try:
            valid = answers(category, moves)
        except ValueError:
            continue
        if valid != {target}:
            continue
        if category == "edge_overline" and transform((3, 3)) not in spare:
            continue
        if category == "open_four" and any(transform((i, 0)) not in spare for i in (-2, 3)):
            continue
        return moves, target


def generate():
    rng = Random(6962)
    for category, count in COUNTS.items():
        for i in range(count):
            moves, target = puzzle(rng, category, i % 2)
            yield dict(id=f"{category}-{i+1:03}", category=category, moves=moves, answer=target)


def openings():
    rng = Random(250615)
    center = (7, 7)
    pool = [(x, y) for x, y in CELLS if max(abs(x-7), abs(y-7)) <= 2 and (x, y) != center]
    seen = set()
    while len(seen) < 100:
        moves = [center] + rng.sample(pool, 2 + len(seen) % 4)
        sides = tuple(frozenset(moves[i::2]) for i in (0, 1))
        if sides in seen or any(any(threats(a, b)) for a, b in (sides, sides[::-1])):
            continue
        seen.add(sides)
        yield dict(id=f"opening-{len(seen):03}", moves=moves)


def load(name):
    return json.loads((DIRECTORY / f"{name}.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    for name, cases in (("tactical", generate()), ("openings", openings())):
        rows = [json.dumps(case, separators=(",", ":")) for case in cases]
        (DIRECTORY / f"{name}.json").write_text("[\n" + ",\n".join(rows) + "\n]\n", encoding="utf-8")
