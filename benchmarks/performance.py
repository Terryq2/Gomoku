"""Time clean searches and collect search counts in a separate pass."""
import sys
from statistics import median
from time import perf_counter

from strategies.minimax import Minimax, _MoveEvaluator

from .fixtures import load
from .tactical import replay


def measure_search(board, depth):
    offered = visited = cutoffs = 0

    def count(frame, event, result):
        nonlocal offered, visited, cutoffs
        code = frame.f_code
        if event == "return" and code is Minimax.get_candidate.__code__ and result is not None:
            offered += len(result)
        elif event == "call":
            if code is _MoveEvaluator.after_move.__code__:
                visited += 1
            elif code is Minimax.add_killer_move.__code__:
                cutoffs += 1

    previous = sys.getprofile()
    try:
        sys.setprofile(count)
        answer = Minimax().run(depth, board)
    finally:
        sys.setprofile(previous)
    return answer, dict(visited=visited, offered=offered, cutoffs=cutoffs,
                        skipped_fraction=(offered - visited) / offered if offered else 0)


def evaluate(depth, repeats):
    cases = [load("openings")[0]]
    cases.extend(case for case in load("tactical")
                 if case["id"] in ("block-001", "double_threat-001", "defense-001"))
    for case in cases:
        times = []
        expected, counts = measure_search(replay(case["moves"]), depth)
        for _ in range(repeats):
            engine = Minimax()
            board = replay(case["moves"])
            start = perf_counter()
            answer = engine.run(depth, board)
            times.append((perf_counter() - start) * 1000)
            if answer != expected:
                raise RuntimeError(f"Inconsistent search result for {case['id']}")
        score, move = expected
        case.update(counts, score=score, move=move.point if move else None,
                    median_ms=median(times), times_ms=times)
    return dict(depth=depth, repeats=repeats, cases=cases)
