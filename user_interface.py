import logging
import threading
import tkinter as tk
from concurrent.futures import Future
from copy import deepcopy
from pathlib import Path
from tkinter import messagebox
from typing import Optional

from board import Board
from bot import Bot
from stones import Stone
from utilities import Point


PINE = "#142e2b"
MINT = "#a9dcca"
GOLD = "#edb974"
CREAM = "#fff6e4"
INK = "#47534f"


class UI:
    def __init__(self, board: Board, bot: Optional[Bot] = None):
        self.bot = bot
        self.board = board
        self.board_size = board.board_size
        self.busy = False
        self.stone_radius = 0
        self.cell_size = 1
        self.origin_x = self.origin_y = 0

        self.root = tk.Tk()
        self.root.title("Gomoku")
        self.root.configure(bg=PINE)
        self.root.minsize(400, 500)
        size = min(840, int(self.root.winfo_screenwidth() * 0.88),
                   int(self.root.winfo_screenheight() * 0.88) - 72)
        texture = Path(__file__).with_name("images") / "qingshi.png"
        self.table = tk.PhotoImage(master=self.root, file=str(texture))
        self.small_table = self.table.subsample(2)
        self.toolbar = tk.Canvas(self.root, height=60, bg=PINE, highlightthickness=0)
        self.toolbar.pack(side=tk.BOTTOM, fill=tk.X)
        for key, action in (("L", self.on_key_l), ("P", self.on_key_p), ("M", self.on_key_m)):
            self.toolbar.tag_bind(f"key-{key}", "<Button-1>", action)
        self.canvas = tk.Canvas(self.root, width=size, height=size, bg="#d6d6ca", highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.show_candidates = False
        self.analysis = None
        self.canvas.bind("<Configure>", self.on_canvas_resize)
        self.canvas.bind("<Button-1>", self.on_click)
        self.canvas.bind("<Motion>", self.mouse_move)
        self.canvas.bind("<Leave>", self._hide_coordinates)
        self.canvas.bind("<KeyPress-m>", self.on_key_m)
        self.canvas.bind("<KeyPress-l>", self.on_key_l)
        self.canvas.bind("<KeyPress-p>", self.on_key_p)
        self.canvas.focus_set()
        self.root.mainloop()

    def _position(self, point: Point):
        return (
            self.origin_x + point.x * self.cell_size,
            self.origin_y + point.y * self.cell_size,
        )

    def _hit_test(self, event) -> Optional[Point]:
        """Use the same circular target for hover and placement."""
        x = (event.x - self.origin_x) / self.cell_size
        y = (event.y - self.origin_y) / self.cell_size
        point = Point(round(x), round(y))
        if self.board.in_bounds(*point) and (x - point.x)**2 + (y - point.y)**2 <= 0.2:
            return point
        return None

    def _draw_status(self):
        self.canvas.delete("status")
        player = self.board.current_player
        text = self.analysis or ("Thinking…" if self.busy else f"{player} to move")
        label = self.canvas.create_text(self.width-18, 17, text=text, anchor="e", tags="status",
                                        fill=PINE, font=("Segoe UI", -14, "bold"))
        if not self.analysis:
            x = self.canvas.bbox(label)[0] - 14
            self.canvas.create_oval(x-7, 10, x+7, 24, fill=player.name.lower(),
                                    outline=INK, tags="status")

    def _draw_toolbar(self):
        bar = self.toolbar
        bar.delete("all")
        controls = [
            ("L", "Undo", 80),
            ("P", "Candidates", 114),
            ("M", "Analyze", 94),
        ]
        x = 14
        for key, name, width in controls:
            enabled = self.board.move_stack and not self.busy and (key != "M" or self.bot is not None)
            color = CREAM if enabled else "#819793"
            active = key == "P" and self.show_candidates
            tag = f"key-{key}"
            bar.create_rectangle(x, 13, x+width, 47, fill="#31554d" if active else "#203e39",
                                 outline=MINT if active else "", tags=tag)
            bar.create_text(x+15, 30, text=key, fill=GOLD if enabled else color,
                            font=("Consolas", -14, "bold"), tags=tag)
            bar.create_text(x+30, 30, text=name, anchor="w", fill=color,
                            font=("Segoe UI", -13), tags=tag)
            x += width + 7
        bar.create_text(self.width-16, 30, text="(–, –)", fill=MINT, anchor="e",
                        font=("Consolas", -14), tags="coords")

    def _refresh_controls(self):
        if hasattr(self, "width"):
            self._draw_status()
            self._draw_toolbar()

    def _hide_coordinates(self, event=None):
        self.canvas.delete("hover")
        self.toolbar.itemconfigure("coords", text="(–, –)")

    def mouse_move(self, event):
        point = self._hit_test(event)
        self._hide_coordinates()
        if point is None:
            return
        self.toolbar.itemconfigure("coords", text=f"({point.x}, {point.y})")
        if not self.busy and self.board.can_place(*point):
            x, y = self._position(point)
            r = self.stone_radius
            self.canvas.create_oval(x-r, y-r, x+r, y+r, outline="#146251", width=2, tags="hover")

    def on_canvas_resize(self, event):
        self.width = event.width
        self.cell_size = max(1, min(event.width, event.height) - 36) / (self.board_size + 1)
        self.stone_radius = self.cell_size * 0.43
        span = (self.board_size - 1) * self.cell_size
        self.origin_x = (event.width - span) / 2
        self.origin_y = (event.height - span) / 2
        self.canvas.delete("all")
        # Anchor the carved corner at the lower right and tile on large screens.
        table = self.table
        if max(event.width, event.height) <= self.small_table.width():
            table = self.small_table
        for right in range(event.width, 0, -table.width()):
            for bottom in range(event.height, 0, -table.height()):
                self.canvas.create_image(right, bottom, anchor="se", image=table, tags="table")

        left, top = self.origin_x, self.origin_y
        for i in range(self.board_size):
            x, y = self._position(Point(i, i))
            # A fine highlight on one side makes the grid look incised.
            for offset, color in ((1, "#f4f3e9"), (0, INK)):
                self.canvas.create_line(left, y+offset, left+span, y+offset, fill=color, tags="grid")
                self.canvas.create_line(x+offset, top, x+offset, top+span, fill=color, tags="grid")
        if self.board_size >= 9 and self.board_size % 2:
            inset = 3 if self.board_size >= 13 else 2
            marks = (inset, self.board_size // 2, self.board_size - 1 - inset)
            r = max(2, self.cell_size * 0.087)
            for i in marks:
                for j in marks:
                    x, y = self._position(Point(i, j))
                    self.canvas.create_oval(x-r, y-r, x+r, y+r, fill=INK, outline="", tags="grid")
        self.redraw_board()

    def _draw_stone(self, point, white, last):
        x, y = self._position(point)
        r = self.stone_radius
        self.canvas.create_oval(x-r+1, y-r+2, x+r+1, y+r+2, fill="#94978c", outline="", tags="shadow")
        face, edge = ("#fffcf3", "#8e9088") if white else ("#282d30", "#101417")
        self.canvas.create_oval(x-r, y-r, x+r, y+r, fill=face, outline=edge, tags="stones")
        self.canvas.create_arc(x-r*.8, y-r*.8, x+r*.8, y+r*.8, start=100, extent=62,
                               style=tk.ARC, width=2, outline="#ffffff" if white else "#50585a",
                               tags="shine")
        if last:
            d = max(2, r * .24)
            self.canvas.create_oval(x-d, y-d, x+d, y+d, fill="#c0442c" if white else GOLD,
                                    outline="", tags="last")

    def _draw_candidates(self):
        manager = self.board.candidates_manager
        for candidates, color, scale in (
            (manager.candidates_added_white, "#fefbf3", .51),
            (manager.candidates_added_black, "#283435", .33),
        ):
            r = self.stone_radius * scale
            for candidate in candidates:
                x, y = self._position(candidate.point)
                self.canvas.create_oval(x-r, y-r, x+r, y+r, outline=color, width=2, tags="candidates")

    def redraw_board(self):
        for tag in ("candidates", "stones", "shadow", "shine", "last", "hover"):
            self.canvas.delete(tag)
        for move in self.board.move_stack:
            self._draw_stone(move.point, move.player == Stone.WHITE, move is self.board.move_stack[-1])
        if self.show_candidates:
            self._draw_candidates()
        self._refresh_controls()

    def _play(self, point: Point) -> bool:
        """Return whether a legal move was made and play should continue."""
        player = self.board.current_player
        if not self.board.place(*point):
            return False
        self.analysis = None
        self.show_candidates = False
        self.redraw_board()
        if self.board.check_win(*point, player):
            result = f"{player} won!"
        elif len(self.board.move_stack) == self.board_size**2:
            result = "Draw!"
        else:
            return True

        self.analysis = result
        self._refresh_controls()
        if messagebox.askyesno("Game Over", f"{result}\nDo you want to play again?"):
            self.board.reset()
            self.analysis = None
            self.redraw_board()
        else:
            self.root.destroy()
        return False

    def on_click(self, event):
        if self.busy:
            return
        point = self._hit_test(event)
        if point is not None and self._play(point) and self.bot is not None:
            self._start_search(play_move=True)

    def _start_search(self, play_move: bool):
        # Minimax places and undoes speculative stones. Only the worker sees these.
        snapshot = deepcopy(self.board)
        result = Future()

        def search():
            try:
                depth = 2 if play_move else 3
                answer = self.bot.minimax.run(max_depth=depth, board=snapshot)
                result.set_result(answer)
            except Exception as error:
                result.set_exception(error)

        try:
            threading.Thread(target=search, daemon=True).start()
        except RuntimeError as error:
            result.set_exception(error)
        self.busy = True
        self.analysis = None if play_move else "Analyzing…"
        self._hide_coordinates()
        self._refresh_controls()
        self._poll_search(result, play_move)

    def _poll_search(self, result: Future, play_move: bool):
        # Only the Tk thread schedules callbacks or touches widgets.
        if not result.done():
            self.root.after(30, self._poll_search, result, play_move)
            return
        self.busy = False
        self.analysis = None
        self._refresh_controls()
        try:
            score, move = result.result()
            if play_move and (move is None or not self.board.can_place(*move.point)):
                raise ValueError("No legal reply returned")
        except Exception:
            logging.exception("Minimax failed")
            if play_move:
                self.board.cancel()
                self.redraw_board()
            messagebox.showerror("Gomoku", "The search failed. Please try again.")
            return

        if play_move:
            self._play(move.point)
        else:
            self.analysis = f"{move}   {score:+d}" if move else "No move"
            self._refresh_controls()
            print(score, move)

    def on_key_m(self, event):
        if not self.busy and self.bot is not None and self.board.move_stack:
            self._start_search(play_move=False)

    def on_key_l(self, event):
        if not self.busy and self.board.cancel():
            self.analysis = None
            self.show_candidates = False
            self.redraw_board()

    def on_key_p(self, event):
        if not self.busy and self.board.move_stack:
            self.show_candidates = not self.show_candidates
            self.redraw_board()
