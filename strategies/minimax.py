from math import inf
from typing import Optional

from board import Board
from stones import Stone
from utilities import Candidate


class _MoveEvaluator:
    """Score a legal child position without placing a stone."""

    def __init__(self, board: Board):
        self.board = board
        self.balance = board.make_line_scorer()

    def after_move(self, x: int, y: int) -> int:
        board = self.board
        if not board.can_place(x, y):
            raise RuntimeError(f"Invalid search candidate ({x}, {y})")
        player = board.current_player
        key = board.hash_after_change(x, y, player)
        if key in board.transposition_table:
            return board.transposition_table[key]

        score = board.evaluate_board()
        for line, index in board.lines_through(x, y):
            changed = line[:index] + (player,) + line[index + 1:]
            score += self.balance(changed) - self.balance(line)
        board.transposition_table[key] = score
        return score


class Minimax:
    """Alpha-beta search. White maximizes the score and Black minimizes it."""

    def __init__(self):
        self.killer_moves = {}

    def run(self, max_depth: int, board: Board) -> tuple[int, Optional[Candidate]]:
        if not isinstance(max_depth, int) or max_depth < 1:
            raise ValueError("Search depth must be a positive integer")
        return self._search(_MoveEvaluator(board), 0, max_depth, -inf, inf)

    def _search(self, evaluator, depth, max_depth, alpha, beta):
        board = evaluator.board
        player = board.current_player
        candidates = self.get_candidate(board, player, depth)
        if not candidates:
            return board.evaluate_board(), None

        maximizing = player == Stone.WHITE
        best_score = -inf if maximizing else inf
        best_move = None
        for candidate in candidates:
            # Cache the child score for move ordering. At a leaf we're done
            # without touching the board, move history or candidate lists.
            score = evaluator.after_move(*candidate.point)
            if depth + 1 < max_depth:
                board.place(*candidate.point)
                try:
                    score, _ = self._search(evaluator, depth + 1, max_depth, alpha, beta)
                finally:
                    board.cancel()

            if maximizing:
                if score > best_score:
                    best_score, best_move = score, candidate
                alpha = max(alpha, best_score)
            else:
                if score < best_score:
                    best_score, best_move = score, candidate
                beta = min(beta, best_score)

            if beta <= alpha:
                self.add_killer_move(depth, candidate)
                break

        return best_score, best_move

    def add_killer_move(self, depth: int, move: Candidate) -> None:
        moves = self.killer_moves.setdefault(depth, [])
        if move not in moves:
            moves.insert(0, move)
            del moves[3:]

    def get_candidate(self, board: Board, player: Stone, depth: int) -> list[Candidate]:
        """Prefer the leading side's threats, falling back to the other list."""
        score = board.evaluate_board()
        white = board.candidates_manager.candidates_added_white
        black = board.candidates_manager.candidates_added_black
        prefer_white = score >= 1000 or (score > -1000 and player == Stone.WHITE)
        source = (white or black) if prefer_white else (black or white)
        if source and source[0].player == player:
            candidates = source.copy()
        else:
            candidates = [Candidate(c.point.x, c.point.y, player) for c in source]
        for move in reversed(self.killer_moves.get(depth, [])):
            if move in candidates:
                candidates.remove(move)
                candidates.insert(0, move)
        return candidates
