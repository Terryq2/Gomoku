"""Run paired exact-five games against a checkout, checkpoint or Rapfi."""
import re
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
from time import perf_counter

from .elo import summarize
from .fixtures import SIZE, load
from .tactical import replay

ROOT = Path(__file__).resolve().parents[1]


def local(depth, root=ROOT, model=None):
    root = Path(root).resolve()
    if not (root / "board.py").is_file():
        raise ValueError(f"Cannot find board.py in {root}")
    worker = Path(__file__).with_name("worker.py")
    return [sys.executable, "-B", "-u", str(worker), str(root), str(depth),
            str(Path(model).resolve()) if model else ""]


class Engine:
    def __init__(self, process):
        self.process = process
        self.messages = Queue()
        Thread(target=self._read, daemon=True).start()

    def _read(self):
        try:
            for line in self.process.stdout:
                text = line.strip()
                if text and not text.startswith(("MESSAGE ", "DEBUG ")):
                    self.messages.put((perf_counter(), text))
        finally:
            self.messages.put(None)

    def request(self, lines, seconds):
        deadline = perf_counter() + seconds
        self.process.stdin.write("\n".join(lines) + "\n")
        self.process.stdin.flush()
        try:
            response = self.messages.get(timeout=max(0, deadline - perf_counter()))
        except Empty:
            raise TimeoutError("Engine deadline exceeded") from None
        if response is None:
            raise BrokenPipeError("Engine exited")
        received, text = response
        if received > deadline:
            raise TimeoutError("Engine deadline exceeded")
        return text

    def choose(self, moves, timeout_ms):
        # Piskvork colors are relative to the receiving engine. Preserve ply order.
        # Reserve part of the hard wall-clock limit for position and weight loading.
        budget = search_budget(timeout_ms)
        lines = ["INFO rule 1", f"INFO timeout_turn {budget}", "BOARD"]
        lines.extend(f"{x},{y},{1 if i % 2 == len(moves) % 2 else 2}"
                     for i, (x, y) in enumerate(moves))
        response = self.request(lines + ["DONE"], timeout_ms / 1000)
        if not re.fullmatch(r"\d+,\d+", response):
            raise ValueError(f"Unexpected engine response: {response[:160]}")
        return tuple(map(int, response.split(",")))


def search_budget(timeout_ms):
    return timeout_ms - min(100, timeout_ms // 4)


@contextmanager
def engine(command):
    # External engines locate weights and configuration relative to their directory.
    cwd = Path(command[0]).parent if len(command) == 1 else ROOT
    with subprocess.Popen(command, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          text=True, encoding="utf-8", errors="replace") as process:
        try:
            player = Engine(process)
            ready = player.request([f"START {SIZE}"], 30)
            if ready != "OK":
                raise RuntimeError(f"Engine refused START: {ready}")
            yield player
        finally:
            if process.poll() is None:
                try:
                    process.stdin.write("END\n")
                    process.stdin.flush()
                    process.wait(timeout=1)
                except (OSError, subprocess.TimeoutExpired):
                    process.kill()
                    process.wait()


def play(opening, players, first, timeout_ms):
    moves = list(opening["moves"])
    board = replay(moves)
    order = (first, "B" if first == "A" else "A")
    turns = []
    winner, reason = None, "full board"
    while len(moves) < SIZE * SIZE:
        side = len(moves) % 2
        name = order[side]
        turn = dict(engine=name)
        turns.append(turn)
        start = perf_counter()
        try:
            point = players[name].choose(moves, timeout_ms)
            turn["move"] = point
        except TimeoutError:
            reason = "timeout"
        except (ValueError, OSError) as error:
            reason = "engine error"
            turn["error"] = str(error)
        finally:
            turn["ms"] = (perf_counter() - start) * 1000
        if "move" not in turn:
            winner = order[1-side]
            break
        color = board.current_player
        if not board.place(*point):
            winner, reason = order[1-side], "illegal move"
            break
        moves.append(point)
        if board.check_win(*point, color):
            winner, reason = name, "exact five"
            break
    return dict(opening=opening, first=first, winner=winner, reason=reason, turns=turns)


def run(a, b, pairs, timeout_ms, offset=0):
    openings = load("openings")
    if offset < 0 or pairs < 1 or offset + pairs > len(openings):
        raise ValueError(f"Choose a range within the {len(openings)} available openings")
    games = []
    for opening in openings[offset:offset + pairs]:
        for first in ("A", "B"):
            with engine(a) as left, engine(b) as right:
                game = play(opening, {"A": left, "B": right}, first, timeout_ms)
            games.append(game)
            print(f"{opening['id']} first={first} winner={game['winner'] or 'draw'} "
                  f"({game['reason']}, {len(game['turns'])} turns)", flush=True)
    results = [game["winner"] for game in games]
    stats = summarize(results.count("A"), results.count(None), results.count("B"))
    stats["forfeits"] = sum(g["reason"] not in ("full board", "exact five") for g in games)
    for name in ("A", "B"):
        times = [t["ms"] for g in games for t in g["turns"] if t["engine"] == name]
        stats[f"mean_ms_{name}"] = sum(times) / len(times) if times else None
    return dict(commands=dict(A=a, B=b), timeout_ms=timeout_ms,
                requested_search_ms=search_budget(timeout_ms), summary=stats, games=games)
