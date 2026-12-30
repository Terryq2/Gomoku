import importlib.util
import tempfile
import unittest
from pathlib import Path

from board import Board


@unittest.skipUnless(importlib.util.find_spec("torch"), "PyTorch is optional")
class TrainingTests(unittest.TestCase):
    def test_perspective_mask_and_returns(self):
        import torch
        from .network import PolicyValue, encode
        from .selfplay import episode

        torch.set_num_threads(1)
        torch.manual_seed(123)
        board = Board(15)
        board.place(3, 7)
        state = encode(board)
        self.assertEqual(state[:, 7, 3].tolist(), [0, 1])
        net = PolicyValue()
        logits, value = net(state.unsqueeze(0))
        self.assertEqual(logits.softmax(1)[0, 7 * 15 + 3].item(), 0)
        self.assertLessEqual(value.abs().item(), 1)
        states, actions, rewards = episode(net)
        self.assertEqual(len(set(actions.tolist())), len(actions))
        self.assertEqual(len(states), len(rewards))
        self.assertTrue(torch.equal(rewards[1:], -rewards[:-1]))
        self.assertIn(rewards[-1].item(), (0, 1))

    def test_resume_matches_uninterrupted_training(self):
        import torch
        from .network import load_policy, read_checkpoint
        from .selfplay import train

        with tempfile.TemporaryDirectory() as directory:
            split = Path(directory) / "split.pt"
            full = Path(directory) / "full.pt"
            train(split, 1, 1)
            first = read_checkpoint(split)
            with self.assertRaises(FileExistsError):
                train(split, 1, 1)
            train(split, 1, 1, resume=True)
            train(full, 2, 1)
            resumed = read_checkpoint(split)
            expected = read_checkpoint(full)
            self.assertEqual((resumed["step"], resumed["played"]), (2, 2))
            self.assertFalse(torch.equal(first["model"]["policy.weight"],
                                         resumed["model"]["policy.weight"]))
            for key, tensor in resumed["model"].items():
                self.assertTrue(torch.isfinite(tensor).all())
                self.assertTrue(torch.equal(tensor, expected["model"][key]), key)
            board = Board(15)
            policy = load_policy(split)
            board.place(*policy(board))
            self.assertTrue(board.can_place(*policy(board)))
