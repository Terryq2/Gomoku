# Gomoku


## Trying it out

Use Python 3.9 or newer with Tkinter installed.

```sh
python -m pip install -r requirements.txt
python game.py
```

Run the regression tests with `python -m unittest discover -v`. The tests mock the Tk widgets so they can run without opening a window.

The desktop game starts on a 19×19 board. Click an intersection to place a stone. A dot marks the last move. The controls below the board also work from the keyboard.

| Key | Action |
| --- | --- |
| L | Undo the last stone |
| P | Toggle candidate rings for both colors |
| M | Analyze at depth three and display a suggested coordinate and score. Positive scores favor White. |

## Benchmarks and self-play

Run `python -m benchmarks tactical --limit 2` for a quick check. The [benchmark guide](benchmarks/README.md) covers the full 1,000 puzzles, timing, paired tournaments, and Rapfi. The optional [training guide](training/README.md) describes how to train a separate neural policy through self-play and test a checkpoint. Both use 15×15 exact-five positions. The desktop opponent continues to use minimax.

## Board
For an $n\times n$ board we index the top left corner as $(0,0)$. A larger $x$ coordinate brings us more right relative to the origin. A larger $y$ coordinate brings us more down relative to the origin. This scheme is illustrated on the following $15\times15$ board.

<img src="/images/board.png">


## Checking Win Conditions
[Board.check_win](board.py) checks the row, column and both diagonals through the last stone. A win requires exactly five consecutive stones. The scan looks up to five cells in each direction so it can distinguish a winning line from a longer one, even when the last stone is at an endpoint.

## Static Evaluations

The score is White’s pattern total minus Black’s. The board caches scores by position using a Zobrist hash. Placement and undo update the hash and the four affected line counts together.

### Evaluating horizontal and vertical lines

Only lines with at least two stones can match a scoring pattern. In the diagram below, only column $x=8$ qualifies.

<img src="/images/Static_evluation.png">

The board keeps track of the smallest rectangle containing the stones. Each move records the previous bounds so undo can restore them. In this example we check columns 5 through 10 and rows 5 through 12. We score each qualifying line at its full length to include empty cells next to stones.

<img src="/images/bounding_box.png">

### Evaluating diagonals
#### A characterization of diagonals
For convenience, suppose $d$ is a diagonal with end points $p_1 = (x_1, y_1)$ and $p_2 = (x_2, y_2)$ we call a diagonal a left diagonal if $x_1 < x_2$ and $y_1< y_2$ and a diagonal a right diagonal if $x_1 < x_2$ and $y_2< y_1$. This is best illustrated by the following diagram. The blue line is a left diagonal and the red line is a right diagonal.

<img src="/images/diagonals.png">

#### Left diagonals
Since there are more than one diagonal where stones can be placed to form a five in a row, we employ the following labeling scheme for labeling the diagonals. We shall demonstrate this scheme on a $15\times15$ board for convenience, although
this scheme can be generalized to any $n\times n$ board. Consider some placement of some stone $s$ on a $15\times 15$ board at **$p=(x,y)$ and take the difference $x-y = k$**. We consider the stone $s$ as belonging to the $k+(board size-1)$ th left diagonal. For example,
suppose player one placed a white stone on **$(3,8)$, then that stone belongs to the $9$ th left diagonal**, illustrated by the blue line in the following diagram.

<img src="/images/scheme_left_diagonal.png">

#### Right diagonals
Consider another of some stone $s$ on a $15\times 15$ board at **$p=(x,y)$ and take the sum $x+y = k$**. We consider the stone $s$ as belonging to the $k$ th left diagonal. For example,
suppose player one placed a white stone on **$(7,9)$, then that stone belongs to the $16$ th right diagonal**, illustrated by the red line in the following diagram.

<img src="/images/scheme_right_diagonal.png">

#### In Practice

The diagonal indices are $x-y+n-1$ and $x+y$. In both directions the middle diagonal has index $n-1$, so the length of diagonal $k$ is $n-|k-(n-1)|$. We skip diagonals shorter than five cells and those with fewer than two stones.

[Board._score_diagonals](board.py) starts at the leftmost cell of each qualifying diagonal. Each step increases $x$ by one and changes $y$ by one in the appropriate direction.

### Scoring function

[Board.score_line](board.py) represents the player's stones as 1, opposing stones as −1 and empty cells as 0. It slides a window of each pattern length along the line and adds the weight of every match. Overlapping matches count separately.
