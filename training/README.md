# Neural self-play

This optional CPU experiment trains a 15×15 exact-five player from scratch. It runs independently of the desktop game, minimax and Rapfi. A short run checks the learning pipeline and does not establish playing strength.

Use a Python environment compatible with PyTorch (tested on Python 3.13 with CPU PyTorch 2.7.1). Run these commands from the repository root.

```sh
python -m pip install -r training/requirements.txt
python -m training --checkpoint runs/policy.pt --games 4 --updates 2 --seed 42
python -m training --checkpoint runs/policy.pt --games 4 --updates 1 --resume
python -m benchmarks tournament --model runs/policy.pt --opponent-depth 1 --pairs 4
```

Use a fresh checkpoint path or pass `--resume` to advance the saved run by the requested number of updates. Each update replaces that checkpoint atomically. Copy it before resuming to preserve a baseline. To compare two checkpoints, pass `--model runs/new.pt --opponent-model runs/old.pt` to the tournament. Use only trusted checkpoints. No model is downloaded.

## Learning loop

- Two binary planes encode the current player's stones and their opponent's. A shared convolutional trunk predicts a masked policy over 225 intersections and a scalar value in [−1, 1].
- Both players sample legal actions from the same frozen policy for a batch of complete games. Terminal rewards are +1 for the winner, −1 for the loser and zero for draws. White moves first.
- The policy gradient uses the final reward minus a detached value baseline. Value regression and an entropy bonus share the same update. Gradients accumulate in chunks of 64 positions before a clipped AdamW step. Each new update uses fresh games.
- A checkpoint stores the model, optimizer, CPU sampling state and counters. Resuming restores the sampling state regardless of the initial seed argument. Under the same CPU environment and batch settings the tests compare resumed weights to uninterrupted training.
- Tournament play selects the highest-scoring legal move directly, with no tree search or training. Use paired results against a fixed opponent to evaluate progress. Training loss alone does not measure strength.

The implementation is a small policy-gradient baseline. It does not reproduce Rapfi’s NNUE model or training procedure.
