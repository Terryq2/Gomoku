"""Command line entry point for reproducible benchmark reports."""
import argparse
import json
import platform
from pathlib import Path

from . import performance, tactical, tournament
from .fixtures import COUNTS, SIZE


def positive(text):
    n = int(text)
    if n < 1:
        raise argparse.ArgumentTypeError("must be positive")
    return n


def parser():
    root = argparse.ArgumentParser(prog="python -m benchmarks")
    commands = root.add_subparsers(dest="mode", required=True)
    puzzles = commands.add_parser("tactical", help="score the frozen tactical suite")
    puzzles.add_argument("--category", choices=COUNTS)
    puzzles.add_argument("--case", help="replay a single puzzle by ID")
    puzzles.add_argument("--limit", type=positive, help="maximum puzzles per category")
    speed = commands.add_parser("performance", help="time cold searches and count moves")
    speed.add_argument("--repeats", type=positive, default=5)
    games = commands.add_parser("tournament", help="run paired games with swapped sides")
    games.add_argument("--model", type=Path, help="use a trained checkpoint for A")
    games.add_argument("--opponent-depth", type=positive, default=1)
    opponent = games.add_mutually_exclusive_group()
    opponent.add_argument("--checkout", type=Path, help="trusted local checkout for B")
    opponent.add_argument("--rapfi", type=Path, help="path to the Rapfi executable for B")
    opponent.add_argument("--opponent-model", type=Path, help="trained checkpoint for B")
    games.add_argument("--pairs", type=positive, default=4)
    games.add_argument("--offset", type=int, default=0, help="number of openings to skip")
    games.add_argument("--timeout-ms", type=positive, default=1000, help="hard per-move deadline")
    for command in (puzzles, speed, games):
        command.add_argument("--depth", type=positive, default=2, help="local minimax search depth")
        command.add_argument("--output", type=Path, help="save detailed JSON to this path")
    return root


def main():
    cli = parser()
    args = cli.parse_args()
    if args.output and args.output.exists():
        cli.error("Output already exists. Choose a new filename.")
    try:
        if args.mode == "tactical":
            report = tactical.evaluate(args.depth, args.category, args.case, args.limit)
            for group, result in report["categories"].items():
                print(f"{group:16} {result['correct']:3}/{result['total']:<3} {result['accuracy']:6.1%}")
            print(f"Overall {report['correct']}/{report['total']} ({report['accuracy']:.1%})")
            if args.case:
                print(json.dumps(report["cases"][0]))
        elif args.mode == "performance":
            report = performance.evaluate(args.depth, args.repeats)
            for r in report["cases"]:
                print(f"{r['id']:18} {r['median_ms']:8.3f} ms   "
                      f"{r['visited']}/{r['offered']} moves visited   "
                      f"{r['skipped_fraction']:.1%} skipped   {r['cutoffs']} cutoffs")
        else:
            a = tournament.local(args.depth, model=args.model)
            if args.rapfi:
                b = [str(args.rapfi.resolve())]
            else:
                b = tournament.local(args.opponent_depth, args.checkout or tournament.ROOT,
                                     args.opponent_model)
            report = tournament.run(a, b, args.pairs, args.timeout_ms, args.offset)
            s = report["summary"]
            delta = s["elo_delta"]
            rating = f"{delta:+.1f}" if delta is not None else "no finite estimate"
            print(f"A wins/draws/losses {s['wins']}/{s['draws']}/{s['losses']}   "
                  f"score {s['score']:.1%}   relative Elo {rating}   forfeits {s['forfeits']}")
        if args.output:
            report.update(mode=args.mode, size=SIZE, rule="exact-five", python=platform.python_version())
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open("x", encoding="utf-8") as file:
                json.dump(report, file, indent=2, allow_nan=False)
    except (ValueError, RuntimeError, OSError) as error:
        cli.error(str(error))


if __name__ == "__main__":
    main()
