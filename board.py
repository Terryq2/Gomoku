import random
from functools import lru_cache
from typing import Callable, Iterator, Sequence

import numpy

from stones import Stone
from utilities import CandidateManager, Move, Point


class Board:
    directions = (
        (-1, 0), (1, 0), (0, 1), (0, -1),
        (-1, -1), (1, -1), (-1, 1), (1, 1),
    )

    def __init__(self, board_size: int):
        if board_size < 1:
            raise ValueError("Board size must be positive")
        self.board_size = board_size
        self.zobrist_table = self.generate_zobrist_table()
        self.reset()
        self.pattern_score = {
            (1, 1, 1, 1, 1): 1000000,
            (0, 1, 1, 1, 1, 0): 100000,
            (1, 1, 1, 1, 0): 10000,
            (0, 1, 1, 1, 1): 10000,
            (1, 1, 1, 0, 1): 10000,
            (1, 1, 0, 1, 1): 10000,
            (1, 0, 1, 1, 1): 10000,
            (0, 1, 1, 1, -1): 10000,
            (-1, 1, 1, 1, 0): 10000,
            (0, 1, 1, 1, 0): 5000,
            (0, 1, 0, 1, 1, 0): 5000,
            (1, 1, 1, 0): 1000,
            (0, 1, 1, 1): 1000,
            (1, 1, 0, 1, 0): 1000,
            (0, 1, 0, 1, 1): 1000,
            (0, 1, 1, 0, 1): 1000,
            (0, 1, 1, 0): 500,
            (0, 1, 0, 1, 0): 500,
            (1, 1, 0): 100,
            (0, 1, 1): 100,
            (1, 0, 1): 100,
        }

    def reset(self) -> bool:
        """Start a fresh game with the same board size and hashing keys."""
        size = self.board_size
        self.board = [[Stone.EMPTY] * size for _ in range(size)]
        self.current_player = Stone.WHITE
        self.move_stack: list[Move] = []
        self.candidates_manager = CandidateManager(size)
        self.min_x = self.min_y = size
        self.max_x = self.max_y = -1
        self.num_of_elements_in_rows = numpy.zeros(size, dtype=int)
        self.num_of_elements_in_cols = numpy.zeros(size, dtype=int)
        self.num_of_elements_in_left_diagonals = numpy.zeros(2 * size - 1, dtype=int)
        self.num_of_elements_in_right_diagonals = numpy.zeros(2 * size - 1, dtype=int)
        self.transposition_table: dict[int, int] = {}
        self.initialize_hashing_for_board()
        return True

    def get_stone_index_for_hashing(self, stone: Stone) -> int:
        return {Stone.EMPTY: 0, Stone.BLACK: 1, Stone.WHITE: 2}[stone]

    def generate_zobrist_table(self) -> list[list[list[int]]]:
        return [
            [[random.getrandbits(64) for _ in range(3)] for _ in range(self.board_size)]
            for _ in range(self.board_size)
        ]

    def initialize_hashing_for_board(self) -> None:
        self.hash_for_board = 0
        for y, row in enumerate(self.board):
            for x, stone in enumerate(row):
                self.hash_for_board ^= self.zobrist_table[y][x][self.get_stone_index_for_hashing(stone)]

    def hash_after_change(self, x: int, y: int, stone: Stone) -> int:
        """Compute the key for a replacement without modifying the board."""
        keys = self.zobrist_table[y][x]
        old = keys[self.get_stone_index_for_hashing(self.board[y][x])]
        return self.hash_for_board ^ old ^ keys[self.get_stone_index_for_hashing(stone)]

    def _set_cell(self, x: int, y: int, stone: Stone) -> None:
        """Update the cell, hash and line counts together for placement and undo."""
        self.hash_for_board = self.hash_after_change(x, y, stone)
        self.board[y][x] = stone
        delta = -1 if stone == Stone.EMPTY else 1
        self.num_of_elements_in_rows[y] += delta
        self.num_of_elements_in_cols[x] += delta
        self.num_of_elements_in_right_diagonals[x + y] += delta
        self.num_of_elements_in_left_diagonals[x - y + self.board_size - 1] += delta

    def can_place(self, x: int, y: int) -> bool:
        return self.in_bounds(x, y) and self.board[y][x] == Stone.EMPTY

    def place(self, x: int, y: int) -> bool:
        """Reject illegal moves before changing any board state."""
        if not self.can_place(x, y):
            return False

        player = self.current_player
        bounds = (self.min_x, self.max_x, self.min_y, self.max_y)
        self.min_x, self.max_x = min(self.min_x, x), max(self.max_x, x)
        self.min_y, self.max_y = min(self.min_y, y), max(self.max_y, y)
        self._set_cell(x, y, player)

        manager = self.candidates_manager
        point = Point(x, y)
        removed = {}
        for color in (Stone.WHITE, Stone.BLACK):
            index = manager.pop_candidate(point, color)
            if index is not None:
                removed[color] = index

        added = []
        for distance in (1, 2):
            for dx, dy in self.directions:
                nx, ny = x + dx * distance, y + dy * distance
                if self.in_bounds(nx, ny) and self.board[ny][nx] == Stone.EMPTY:
                    neighbor = Point(nx, ny)
                    if manager.add_candidate_for_player(neighbor, player):
                        added.append(neighbor)

        self.move_stack.append(Move(point, player, added, removed, bounds))
        self.current_player = Stone(-player)
        return True

    def cancel(self) -> bool:
        if not self.move_stack:
            return False

        move = self.move_stack.pop()
        self._set_cell(move.point.x, move.point.y, Stone.EMPTY)
        self.min_x, self.max_x, self.min_y, self.max_y = move.previous_bounds
        self.current_player = move.player
        for point in reversed(move.candidates_added):
            self.candidates_manager.remove_candidate_from_player(point, move.player)
        for color, index in move.removed_indices.items():
            self.candidates_manager.add_candidate_for_player(move.point, color, index)
        return True

    def check_win(self, x: int, y: int, player: Stone) -> bool:
        """A winning line contains exactly five stones including the last move."""
        if player == Stone.EMPTY or not self.in_bounds(x, y) or self.board[y][x] != player:
            return False
        return any(
            self.count_consecutive(x, y, dx, dy, player) == 5
            for dx, dy in ((1, 0), (0, 1), (1, 1), (1, -1))
        )

    def count_consecutive(self, x: int, y: int, dx: int, dy: int, player: Stone) -> int:
        count = 1
        for sign in (-1, 1):
            # A fifth neighbor distinguishes an overline from exactly five.
            for step in range(1, 6):
                nx, ny = x + sign * step * dx, y + sign * step * dy
                if not self.in_bounds(nx, ny) or self.board[ny][nx] != player:
                    break
                count += 1
        return count

    def in_bounds(self, x: int, y: int) -> bool:
        return 0 <= x < self.board_size and 0 <= y < self.board_size

    def evaluate_board(self) -> int:
        if self.hash_for_board not in self.transposition_table:
            self.transposition_table[self.hash_for_board] = (
                self._score(Stone.WHITE) - self._score(Stone.BLACK)
            )
        return self.transposition_table[self.hash_for_board]

    def _score(self, player: Stone) -> int:
        return (
            self.evaluate_horizontals(player)
            + self.evaluate_verticals(player)
            + self.evaluate_diagonals(player)
        )

    def evaluate_left_diagonals(self, player: Stone) -> int:
        return self._score_diagonals(player, self.num_of_elements_in_left_diagonals, 1)

    def evaluate_right_diagonals(self, player: Stone) -> int:
        return self._score_diagonals(player, self.num_of_elements_in_right_diagonals, -1)

    def _diagonal(self, index: int, dy: int) -> tuple[Stone, ...]:
        """Return the diagonal from left to right, as required by the patterns."""
        middle = self.board_size - 1
        offset = index - middle
        x = max(0, offset)
        y = max(0, -offset) if dy == 1 else min(index, middle)
        length = self.board_size - abs(offset)
        return tuple(self.board[y + dy * i][x + i] for i in range(length))

    def _score_diagonals(self, player: Stone, counts: numpy.ndarray, dy: int) -> int:
        score = 0
        for index in range(4, len(counts) - 4):
            if counts[index] >= 2:
                score += self.score_line(self._diagonal(index, dy), player)
        return score

    def lines_through(self, x: int, y: int) -> Iterator[tuple[tuple[Stone, ...], int]]:
        """Yield each potentially scoring line and the offset of an empty cell.

        An empty line cannot match a pattern even after adding one stone.
        As in full evaluation, diagonals shorter than five never contribute.
        """
        if self.num_of_elements_in_rows[y]:
            yield tuple(self.board[y]), x
        if self.num_of_elements_in_cols[x]:
            yield tuple(row[x] for row in self.board), y

        middle = self.board_size - 1
        for index, dy, counts in (
            (x - y + middle, 1, self.num_of_elements_in_left_diagonals),
            (x + y, -1, self.num_of_elements_in_right_diagonals),
        ):
            if 4 <= index < len(counts) - 4 and counts[index]:
                start_x = max(0, index - middle)
                yield self._diagonal(index, dy), x - start_x

    def evaluate_horizontals(self, player: Stone) -> int:
        """Evaluate the possible horizontals"""
        score = 0

        for y in range(self.min_y, self.max_y + 1):
            if self.num_of_elements_in_rows[y] >= 2:
                score += self.score_line(self.board[y], player)

        return score

    def evaluate_verticals(self, player: Stone) -> int:
        """Evaluate the possible verticals"""
        score = 0
        for x in range(self.min_x, self.max_x + 1):
            if self.num_of_elements_in_cols[x] >= 2:
                col = [self.board[y][x] for y in range(self.board_size)]
                score += self.score_line(col, player)

        return score

    def evaluate_diagonals(self, player: Stone) -> int:
        """Combining the score of the diagonal evaluations"""
        score = self.evaluate_left_diagonals(player)
        score += self.evaluate_right_diagonals(player)
        return score

    def score_line(self, line: Sequence[Stone], player: Stone) -> int:
        stones = tuple(stone * player for stone in line)
        return _score_windows(stones, self.pattern_score, max(map(len, self.pattern_score)))

    def make_line_scorer(self) -> Callable[[tuple[Stone, ...]], int]:
        """Build a bounded, per-search cache of White minus Black line scores."""
        # White is +1 and Black is -1. Negating a pattern swaps the two colors.
        weights = self.pattern_score.copy()
        for pattern, value in self.pattern_score.items():
            opposite = tuple(-stone for stone in pattern)
            weights[opposite] = weights.get(opposite, 0) - value
        max_length = max(map(len, weights))

        @lru_cache(maxsize=4096)
        def balance(line):
            return _score_windows(line, weights, max_length)

        return balance


def _score_windows(stones: tuple, weights: dict, max_length: int) -> int:
    score = 0
    for size in range(3, max_length + 1):
        for i in range(len(stones) - size + 1):
            score += weights.get(stones[i:i + size], 0)
    return score
