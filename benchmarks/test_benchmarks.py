import sys
import unittest
from collections import Counter
from unittest.mock import Mock

from . import fixtures, performance, tactical, tournament
from .elo import summarize


class FixtureTests(unittest.TestCase):
    def test_all_puzzle_answers_and_categories(self):
        cases = fixtures.load("tactical")
        self.assertEqual(Counter(c["category"] for c in cases), fixtures.COUNTS)
        self.assertEqual(len({c["id"] for c in cases}), 1000)
        self.assertEqual(len({tuple(map(tuple, c["moves"])) for c in cases}), 1000)
        for c in cases:
            with self.subTest(case=c["id"]):
                board = tactical.replay(c["moves"])
                target = tuple(c["answer"])
                self.assertTrue(board.can_place(*target))
                self.assertEqual(fixtures.answers(c["category"], c["moves"]), {target})

    def test_oracle_excludes_six_and_finds_both_ends_of_four(self):
        own = {(x, 2) for x in range(1, 5)}
        self.assertEqual(fixtures.threats(own, set())[0], {(0, 2), (5, 2)})
        self.assertEqual(fixtures.threats(own | {(6, 2)}, set())[0], {(0, 2)})

    def test_tactical_subset(self):
        result = tactical.evaluate(1, limit=1)
        self.assertEqual(result["total"], 8)
        self.assertEqual(result["correct"], sum(c["correct"] for c in result["cases"]))
        with self.assertRaises(ValueError):
            tactical.evaluate(1, case_id="absent")

    def test_counts_and_timing_are_separate(self):
        old = sys.getprofile()
        result = performance.evaluate(2, 2)
        self.assertIs(sys.getprofile(), old)
        for case in result["cases"]:
            self.assertGreater(case["visited"], 0)
            self.assertLessEqual(case["visited"], case["offered"])
            self.assertEqual(len(case["times_ms"]), 2)


class TournamentTests(unittest.TestCase):
    def test_elo(self):
        self.assertEqual(summarize(1, 2, 1)["elo_delta"], 0)
        self.assertAlmostEqual(summarize(10, 0, 1)["elo_delta"], 400)
        self.assertIsNone(summarize(0, 0, 2)["elo_delta"])
        with self.assertRaises(ValueError):
            summarize(0, 0, 0)

    def test_forfeits_go_to_opponent(self):
        for value, reason in [((0, 0), "illegal move"), (TimeoutError(), "timeout"),
                              (BrokenPipeError(), "engine error")]:
            with self.subTest(reason=reason):
                player = Mock()
                player.choose.side_effect = [value]
                result = tournament.play({"moves": [[0, 0]]}, {"B": player}, "A", 250)
                self.assertEqual(result["winner"], "A")
                self.assertEqual(result["reason"], reason)

    def test_relative_colors_for_board_command(self):
        player = object.__new__(tournament.Engine)
        player.request = Mock(return_value="4,6")
        self.assertEqual(player.choose([(7, 7), (6, 7), (5, 9)], 500), (4, 6))
        lines, _ = player.request.call_args.args
        self.assertIn("INFO rule 1", lines)
        self.assertEqual(lines[-4:], ["7,7,2", "6,7,1", "5,9,2", "DONE"])

    def test_openings_and_swapped_pair(self):
        for opening in fixtures.load("openings"):
            tactical.replay(opening["moves"])
        command = tournament.local(1)
        result = tournament.run(command, command, 1, 3000)
        first, second = result["games"]
        self.assertEqual((first["first"], second["first"]), ("A", "B"))
        self.assertEqual(first["opening"], second["opening"])
        self.assertEqual(result["summary"]["forfeits"], 0)
        self.assertEqual(result["summary"]["elo_delta"], 0)
