from dataclasses import dataclass
from typing import NamedTuple

from stones import Stone


class Point(NamedTuple):
    x: int
    y: int


@dataclass(frozen=True, init=False)
class Candidate:
    point: Point
    player: Stone

    def __init__(self, x: int, y: int, stone: Stone):
        object.__setattr__(self, "point", Point(x, y))
        object.__setattr__(self, "player", stone)

    def __str__(self):
        return f"({self.point.x}, {self.point.y})"


@dataclass
class Move:
    point: Point
    player: Stone
    candidates_added: list[Point]
    removed_indices: dict[Stone, int]
    previous_bounds: tuple


class CandidateManager:
    """Keep candidate order stable across speculative moves and undo."""

    def __init__(self, board_size: int):
        self.board_size = board_size
        self.candidates_added_white = []
        self.candidates_added_black = []
        self._lists = {
            Stone.WHITE: self.candidates_added_white,
            Stone.BLACK: self.candidates_added_black,
        }
        self._points = {Stone.WHITE: set(), Stone.BLACK: set()}

    def add_candidate_for_player(self, point: Point, player: Stone, index=None) -> bool:
        if point in self._points[player]:
            return False
        self._points[player].add(point)
        candidates = self._lists[player]
        candidate = Candidate(point.x, point.y, player)
        if index is None:
            candidates.append(candidate)
        else:
            candidates.insert(index, candidate)
        return True

    def is_a_candidate(self, point: Point, player: Stone) -> bool:
        return point in self._points[player]

    def pop_candidate(self, point: Point, player: Stone):
        """Return the original list index, or None if absent."""
        if point not in self._points[player]:
            return None
        candidates = self._lists[player]
        # Undo removes newly added candidates in reverse insertion order.
        if candidates[-1].point == point:
            index = len(candidates) - 1
        else:
            index = candidates.index(Candidate(point.x, point.y, player))
        candidates.pop(index)
        self._points[player].remove(point)
        return index

    def remove_candidate_from_player(self, point: Point, player: Stone) -> bool:
        return self.pop_candidate(point, player) is not None

    def clear_all_candidates_at_point(self, point: Point) -> bool:
        for player in self._lists:
            self.pop_candidate(point, player)
        return True
