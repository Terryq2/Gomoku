"""Relative performance of A against B, with draws worth half a point."""
from math import log10


def summarize(wins, draws, losses):
    games = wins + draws + losses
    if min(wins, draws, losses) < 0 or not games:
        raise ValueError("Need nonnegative counts and at least one game")
    score = (wins + 0.5 * draws) / games
    # A clean sweep has no finite maximum-likelihood rating difference.
    delta = 400 * log10(score / (1 - score)) if 0 < score < 1 else None
    return dict(wins=wins, draws=draws, losses=losses, score=score, elo_delta=delta)
