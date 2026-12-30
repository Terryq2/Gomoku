"""Private worker for a local checkout. Accepts the manager's ordered BOARD subset."""
import contextlib
import sys


def main():
    root, depth, model = sys.argv[1:]
    sys.path.insert(0, root)
    output = sys.stdout
    with contextlib.redirect_stdout(sys.stderr):
        from board import Board
        if model:
            from training.network import load_policy
            choose = load_policy(model)
        else:
            from strategies.minimax import Minimax
            engine = Minimax()

            def choose(board):
                _, move = engine.run(int(depth), board)
                return move.point if move else (-1, -1)

        for line in sys.stdin:
            command = line.strip()
            if command.startswith("START "):
                size = int(command.split()[1])
                print("OK", file=output, flush=True)
            elif command == "BOARD":
                board = Board(size)
                for record in sys.stdin:
                    if record.strip() == "DONE":
                        break
                    x, y, _ = map(int, record.split(","))
                    if not board.place(x, y):
                        raise ValueError(record)
                x, y = choose(board)
                print(f"{x},{y}", file=output, flush=True)
            elif command == "END":
                break


if __name__ == "__main__":
    main()
