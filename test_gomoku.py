import unittest
from concurrent.futures import Future
from types import SimpleNamespace
from unittest.mock import Mock, patch

from board import Board
from bot import Bot
from stones import Stone
from strategies.minimax import Minimax, _MoveEvaluator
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
        lines_through = self.board.lines_through

        def fail_inside_child(x, y):
            if len(self.board.move_stack) == 2:
                raise RuntimeError("child evaluation failed")
            return lines_through(x, y)

        with patch.object(self.board, "lines_through", side_effect=fail_inside_child):
            with self.assertRaisesRegex(RuntimeError, "child evaluation failed"):
                Minimax().run(2, self.board)
        self.assertEqual(position(self.board), before)

    def test_search_limits(self):
        with self.assertRaises(ValueError):
            Minimax().run(0, self.board)
        self.assertEqual(Minimax().run(2, self.board), (0, None))
        full = Board(1)
        full.place(0, 0)
        self.assertEqual(Minimax().run(2, full), (0, None))


class SearchPerformanceTests(unittest.TestCase):
    def test_incremental_scores_match_full_evaluation(self):
        board = Board(7)
        for point in [(0, 0), (6, 0), (1, 1), (5, 1), (2, 2), (4, 2), (0, 2)]:
            board.place(*point)
        for turn in [(0, 1), (3, 3)]:
            evaluator = _MoveEvaluator(board)
            before = position(board)
            for x in range(7):
                for y in range(7):
                    if not board.can_place(x, y):
                        continue
                    predicted = evaluator.after_move(x, y)
                    board.place(x, y)
                    # Bypass the cache that now contains the prediction.
                    actual = board._score(Stone.WHITE) - board._score(Stone.BLACK)
                    board.cancel()
                    self.assertEqual(predicted, actual, (x, y, board.current_player))
            self.assertEqual(position(board), before)
            board.place(*turn)

    def test_leaf_search_does_not_place_stones(self):
        board = Board(19)
        board.place(9, 9)
        with patch.object(board, "place", wraps=board.place) as place:
            Minimax().run(1, board)
            place.assert_not_called()

    def test_original_scores_and_first_best_moves(self):
        moves = [
            (9, 9), (10, 9), (9, 10), (9, 8), (10, 10), (8, 10), (11, 9),
            (8, 8), (8, 9), (11, 10), (10, 8), (12, 8), (7, 11), (7, 9),
            (10, 11), (11, 11), (7, 10), (8, 12), (12, 9), (6, 8), (11, 7),
        ]
        # Reference outputs from the full-board search at commit 6772efa.
        for count, depth, score, point in [
            (1, 2, 700, (8, 9)),
            (9, 2, 10800, (7, 8)),
            (21, 2, 4300, (8, 7)),
            (5, 3, -21300, (11, 10)),
        ]:
            with self.subTest(count=count, depth=depth):
                board = Board(19)
                for move in moves[:count]:
                    board.place(*move)
                before = position(board)
                actual, reply = Minimax().run(depth, board)
                self.assertEqual((actual, reply.point), (score, point))
                self.assertEqual(position(board), before)


class InterfaceTests(unittest.TestCase):
    def setUp(self):
        with patch("user_interface.tk.Tk") as root, patch("user_interface.tk.Canvas"), \
                patch("user_interface.tk.PhotoImage") as table:
            table.return_value.width.return_value = 1254
            table.return_value.height.return_value = 1254
            table.return_value.subsample.return_value.width.return_value = 627
            table.return_value.subsample.return_value.height.return_value = 627
            root.return_value.winfo_screenwidth.return_value = 1200
            root.return_value.winfo_screenheight.return_value = 800
            self.ui = UI(Board(9), Bot())
        self.ui.on_canvas_resize(SimpleNamespace(width=600, height=400))
        self.center = SimpleNamespace(x=300, y=200)

    def test_toolbar_and_last_move_follow_undo(self):
        ui = self.ui
        ui._play(Point(4, 4))
        ui._play(Point(5, 4))
        tags = [call.kwargs["tags"] for call in ui.canvas.create_oval.call_args_list]
        self.assertIn("last", tags)
        ui.on_key_p(None)
        self.assertTrue(ui.show_candidates)
        ui.on_key_l(None)
        self.assertFalse(ui.show_candidates)
        self.assertEqual(ui.board.move_stack[-1].point, Point(4, 4))
        ui.mouse_move(self.center)
        ui.toolbar.itemconfigure.assert_called_with("coords", text="(4, 4)")

    def test_analysis_does_not_place_stone(self):
        ui = self.ui
        ui._play(Point(4, 4))
        before = position(ui.board)
        completed = Future()
        completed.set_result(Minimax().run(1, ui.board))
        ui._poll_search(completed, play_move=False)
        self.assertTrue(ui.analysis)
        self.assertEqual(position(ui.board), before)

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
