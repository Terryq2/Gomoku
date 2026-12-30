"""Tactical accuracy on frozen exact-five puzzles."""
from collections import Counter
from time import perf_counter

from board import Board
from strategies.minimax import Minimax

from .fixtures import SIZE, load


def replay(moves):
    board = Board(SIZE)
    for x, y in moves:
        player = board.current_player
        if not board.place(x, y) or board.check_win(x, y, player):
            raise ValueError(f"Illegal or terminal fixture at {(x, y)}")
    return board


def evaluate(depth, category=None, case_id=None, limit=None):
    results = []
    totals, correct = Counter(), Counter()
    for case in load("tactical"):
        group = case["category"]
        if (category and category != group) or (case_id and case_id != case["id"]):
            continue
        if limit and totals[group] >= limit:
            continue
        board = replay(case["moves"])
        engine = Minimax()
        start = perf_counter()
        score, move = engine.run(depth, board)
        elapsed = (perf_counter() - start) * 1000
        actual = list(move.point) if move else None
        passed = actual == case["answer"]
        totals[group] += 1
        correct[group] += passed
        results.append(dict(**case, side=str(board.current_player), actual=actual, score=score,
                            correct=passed, ms=elapsed))
    if not results:
        raise ValueError("No matching puzzle")
    groups = {g: dict(correct=correct[g], total=n, accuracy=correct[g]/n) for g, n in totals.items()}
    return dict(depth=depth, categories=groups, correct=sum(correct.values()),
                total=len(results), accuracy=sum(correct.values())/len(results), cases=results)
