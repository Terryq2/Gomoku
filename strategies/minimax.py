from math import inf
from typing import Optional

from board import Board
from stones import Stone
from utilities import Candidate


class Minimax:
    """Alpha-beta search. White maximizes the score and Black minimizes it."""

    def __init__(self):
        self.killer_moves = {}

    def run(self, max_depth: int, board: Board) -> tuple[int, Optional[Candidate]]:
        if not isinstance(max_depth, int) or max_depth < 1:
            raise ValueError("Search depth must be a positive integer")
        return self._search(board, 0, max_depth, -inf, inf)

    def _search(self, board, depth, max_depth, alpha, beta):
        if depth == max_depth:
            return board.evaluate_board(), None

        player = board.current_player
        candidates = self.get_candidate(board, player, depth)
        if not candidates:
            return board.evaluate_board(), None

        maximizing = player == Stone.WHITE
        best_score = -inf if maximizing else inf
        best_move = None
        for candidate in candidates:
            if not board.place(*candidate.point):
                raise RuntimeError(f"Invalid search candidate {candidate}")
            try:
                score, _ = self._search(board, depth + 1, max_depth, alpha, beta)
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
        candidates = [Candidate(c.point.x, c.point.y, player) for c in source]
        for move in reversed(self.killer_moves.get(depth, [])):
            if move in candidates:
                candidates.remove(move)
                candidates.insert(0, move)
        return candidates
