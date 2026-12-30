import argparse

from .selfplay import train


def main():
    cli = argparse.ArgumentParser(prog="python -m training")
    cli.add_argument("--checkpoint", required=True, help="checkpoint file to create or resume")
    cli.add_argument("--updates", type=int, default=1, help="additional optimizer steps")
    cli.add_argument("--games", type=int, default=4, help="self-play games per update")
    cli.add_argument("--seed", type=int, default=42, help="initial seed for a new run")
    cli.add_argument("--resume", action="store_true", help="continue the existing checkpoint")
    args = cli.parse_args()
    try:
        train(args.checkpoint, args.updates, args.games, args.seed, args.resume)
    except (ValueError, OSError) as error:
        cli.error(str(error))


if __name__ == "__main__":
    main()
