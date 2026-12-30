# Gomoku benchmarks

Run from the project root after installing the main requirements. All three commands use 15×15, White first, exact five. Coordinates are zero-based `[x, y]` with the origin in the top left. The desktop board size is independent. No GUI or PyTorch is needed for minimax tests.

## Tactical accuracy

```sh
python -m benchmarks tactical --depth 2 --output results/tactics.json
python -m benchmarks tactical --category defense --limit 10
python -m benchmarks tactical --case edge_overline-001
```

The full suite uses 1,000 fixed synthetic cases with equal turns for both colors in each group. Each search starts with a fresh board and engine. The report includes the move history, expected coordinate, move played, score and milliseconds. Use a new output filename for each run. Omit `--output` for console results only.

| Group | Cases | Objective |
| --- | ---: | --- |
| win | 100 | Complete a four with one end blocked |
| block | 100 | Stop the opponent’s only immediate win |
| open_four | 100 | Create four consecutive stones with two winning ends |
| broken_four | 100 | Fill an interior gap to win |
| double_threat | 100 | Create two distinct winning replies on intersecting lines |
| forced_win | 200 | Block an immediate loss while creating a fork that wins on the next turn |
| defense | 200 | Prevent all immediate enemy forks with one stone |
| edge_overline | 100 | Choose an edge win over a tempting line of six |

The generator in [fixtures.py](fixtures.py) enumerates five-cell segments and excludes same-color extensions. A fork has at least two winning continuations. An opponent without a winning reply can block only one. Defense asks for direct prevention of these forks, without considering alternative long-term plans. The oracle rejects ambiguous answers. `python -m benchmarks.fixtures` regenerates both JSON files with fixed seeds. Keep them unchanged for comparable runs.

The cases reuse motifs in different settings. A percentage here measures these tasks, not a probability of beating another player. They are independent of Gomocup.

## Timing and search efficiency

```sh
python -m benchmarks performance --depth 2 --repeats 11 --output results/speed.json
```

Compare medians on the same machine with similar background load. Timed samples use separate cold engines and boards. Replay and initialization are outside the timer. An additional profiled search counts child evaluations (including cache hits), candidates offered at visited nodes, and alpha-beta cutoffs. The fraction skipped is one minus visited divided by offered. It excludes descendants of skipped moves. The counters depend on the current minimax method names. The runner checks that profiled and timed answers agree.

## Paired tournaments

```sh
python -m benchmarks tournament --depth 2 --opponent-depth 1 --pairs 4
python -m benchmarks tournament --checkout ../Gomoku-baseline --opponent-depth 2 --pairs 10
python -m benchmarks tournament --rapfi "C:/engines/Rapfi/pbrain-rapfi-windows-sse.exe" --pairs 5 --timeout-ms 500 --output results/rapfi.json
```

A is the current checkout at depth two by default. B defaults to depth one. Pass a trusted local checkout containing compatible Board and Minimax classes to compare versions. The worker uses the current Python environment. To run a [neural checkpoint](../training/README.md), specify `--model` for A or `--opponent-model` for B. Depth only applies to minimax.

For Rapfi, extract the [official engine archive](https://github.com/dotb1ue/rapfi/releases/tag/250615) and leave the weights and configuration beside the appropriate executable for your CPU. Pass its full path to `--rapfi`. The runner uses the [Piskvork protocol](https://plastovicka.github.io/protocl2en.htm) with START 15, INFO rule 1, INFO timeout_turn and an ordered BOARD with relative colors. Only run trusted engines and checkouts. They execute locally.

The 100 generated openings start near the center and exclude immediate wins and forks. They have not been rated for balance. Each pair plays the same opening twice with first player reversed and fresh processes. Use `--offset` to skip openings. Startup has a separate 30-second limit. Per-turn wall time includes board transfer, position reconstruction and any on-demand model loading. Each engine receives the deadline minus the smaller of 100 ms and 25% for search. Fixed-depth minimax does not adapt its search to the clock. Both players have the same hard deadline. An illegal move, timeout or engine failure after startup forfeits the game.

JSON contains the opening, first player, turns, timings, reason for termination, engine commands (including local paths) and totals. A’s score is (wins + draws / 2) / games. Relative Elo is 400 × log10(score / (1 − score)). At zero or one the estimate is undefined and recorded as null. Forfeits count toward the results. Inspect them before interpreting strength. A short run is a smoke test. Use more independent openings before drawing conclusions. Local Elo is not calibrated to Gomocup.
