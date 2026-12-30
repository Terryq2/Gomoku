import unittest
from concurrent.futures import Future
from types import SimpleNamespace
from unittest.mock import Mock, patch

from board import Board
from bot import Bot
from stones import Stone
from strategies.minimax import Minimax
from user_interface import UI
from utilities import Point


def position(board):
    """Capture observable game state, excluding the evaluation cache."""
    manager = board.candidates_manager
    return (
        tuple(map(tuple, board.board)), board.current_player, tuple(board.move_stack),
        board.hash_for_board, board.min_x, board.max_x, board.min_y, board.max_y,
        tuple(board.num_of_elements_in_rows), tuple(board.num_of_elements_in_cols),
        tuple(board.num_of_elements_in_left_diagonals),
        tuple(board.num_of_elements_in_right_diagonals),
        tuple(manager.candidates_added_white), tuple(manager.candidates_added_black),
    )


class BoardTests(unittest.TestCase):
    def setUp(self):
        self.board = Board(9)

    def test_invalid_moves_do_not_change_position(self):
        self.board.place(2, 2)
        before = position(self.board)
        for point in [(2, 2), (-1, 0), (0, -1), (9, 4), (1, 9)]:
            self.assertFalse(self.board.place(*point))
            self.assertEqual(position(self.board), before)

    def test_undo_and_reset(self):
        board = self.board
        empty = position(board)
        self.assertFalse(board.cancel())
        self.assertEqual(board.evaluate_board(), 0)
        board.place(3, 3)
        board.place(5, 5)
        before = position(board)
        for point in [(4, 4), (0, 8), (8, 0)]:
            board.place(*point)
            incremental = board.hash_for_board
            board.initialize_hashing_for_board()
            self.assertEqual(incremental, board.hash_for_board)
            self.assertTrue(board.cancel())
            self.assertEqual(position(board), before)
        board.reset()
        board.reset()
        self.assertEqual(position(board), empty)
        self.assertFalse(board.transposition_table)

    def test_diagonal_scores_match_direct_enumeration(self):
        board = self.board
        for point in [(4, 8), (8, 8), (5, 7), (0, 8), (6, 6), (1, 1), (7, 5)]:
            board.place(*point)
        for player in (Stone.WHITE, Stone.BLACK):
            expected = 0
            for slope in (1, -1):
                for intercept in range(-8, 17):
                    line = [board.board[slope*x + intercept][x] for x in range(9)
                            if 0 <= slope*x + intercept < 9]
                    if len(line) >= 5:
                        expected += board.score_line(line, player)
            self.assertEqual(board.evaluate_diagonals(player), expected)

    def test_exact_five_on_each_axis(self):
        for dx, dy in [(1, 0), (0, 1), (1, 1), (1, -1)]:
            board = Board(9)
            points = [(4 + i*dx, 4 + i*dy) for i in range(-2, 4)]
            for i, point in enumerate(points):
                board.place(*point)
                self.assertEqual(board.check_win(*point, Stone.WHITE), i == 4)
                board.place(i, 0)
            for point in points:
                self.assertFalse(board.check_win(*point, Stone.WHITE))

    def test_search_restores_position_and_returns_legal_reply(self):
        self.board.place(4, 4)
        before = position(self.board)
        _, reply = Minimax().run(2, self.board)
        self.assertEqual(reply.player, Stone.BLACK)
        self.assertTrue(self.board.can_place(*reply.point))
        self.assertEqual(position(self.board), before)

    def test_search_unwinds_on_failure(self):
        self.board.place(4, 4)
        before = position(self.board)
        with patch.object(self.board, "evaluate_board", side_effect=[0, 0, RuntimeError()]):
            with self.assertRaises(RuntimeError):
                Minimax().run(2, self.board)
        self.assertEqual(position(self.board), before)

    def test_search_limits(self):
        with self.assertRaises(ValueError):
            Minimax().run(0, self.board)
        self.assertEqual(Minimax().run(2, self.board), (0, None))
        full = Board(1)
        full.place(0, 0)
        self.assertEqual(Minimax().run(2, full), (0, None))


class InterfaceTests(unittest.TestCase):
    def setUp(self):
        with patch("user_interface.tk.Tk") as root, patch("user_interface.tk.Canvas"):
            root.return_value.winfo_screenwidth.return_value = 1200
            root.return_value.winfo_screenheight.return_value = 800
            self.ui = UI(Board(9), Bot())
        self.ui.on_canvas_resize(SimpleNamespace(width=600, height=400))
        self.center = SimpleNamespace(x=300, y=200)

    def test_hit_testing_and_busy_input(self):
        ui = self.ui
        self.assertEqual(ui._hit_test(self.center), Point(4, 4))
        self.assertIsNone(ui._hit_test(SimpleNamespace(x=320, y=200)))
        self.assertIsNone(ui._hit_test(SimpleNamespace(x=100, y=40)))
        ui.board.place(4, 4)
        ui._start_search = Mock()
        ui.on_click(self.center)
        ui.busy = True
        ui.on_key_l(None)
        ui.on_click(SimpleNamespace(x=340, y=200))
        ui.on_key_m(None)
        ui._start_search.assert_not_called()
        self.assertEqual(len(ui.board.move_stack), 1)

    @patch("user_interface.messagebox.showerror")
    def test_failed_search_restores_human_turn(self, show_error):
        self.ui.board.place(4, 4)
        self.ui.busy = True
        result = Future()
        result.set_exception(RuntimeError())
        with self.assertLogs(level="ERROR"):
            self.ui._poll_search(result, play_move=True)
        self.assertFalse(self.ui.busy)
        self.assertFalse(self.ui.board.move_stack)
        show_error.assert_called_once()

    @patch("user_interface.messagebox.askyesno", return_value=True)
    def test_full_board_restarts_without_bot_search(self, ask):
        self.ui.board = Board(1)
        self.ui.board_size = 1
        self.ui.on_canvas_resize(SimpleNamespace(width=600, height=400))
        self.ui.on_click(self.center)
        ask.assert_called_once()
        self.assertFalse(self.ui.board.move_stack)
        self.assertFalse(self.ui.busy)
