import logging
import threading
import tkinter as tk
from concurrent.futures import Future
from copy import deepcopy
from math import ceil
from tkinter import messagebox
from typing import Optional

from board import Board
from bot import Bot
from utilities import Point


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
        size = min(900, int(0.8 * min(self.root.winfo_screenwidth(), self.root.winfo_screenheight())))
        self.canvas = tk.Canvas(
            self.root, width=size, height=size, bg="#F5DEB3", highlightthickness=0
        )
        self.canvas.pack(fill=tk.BOTH, expand=True)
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

    def _hide_coordinates(self, event=None):
        self.canvas.delete("coord_display")

    def mouse_move(self, event):
        point = self._hit_test(event)
        self._hide_coordinates()
        if point is None:
            return
        # Keep labels inside the canvas near the bottom and right edges.
        right = event.x > self.canvas.winfo_width() / 2
        bottom = event.y > self.canvas.winfo_height() / 2
        offset = self.stone_radius + 4
        self.canvas.create_text(
            event.x + (-offset if right else offset),
            event.y + (-offset if bottom else offset),
            text=f"({point.x}, {point.y})", fill="#C33149",
            font=("Arial", max(8, ceil(self.stone_radius * 0.7)), "bold"),
            anchor=("s" if bottom else "n") + ("e" if right else "w"),
            tags="coord_display",
        )

    def on_canvas_resize(self, event):
        self.cell_size = max(1, min(event.width, event.height)) / (self.board_size + 1)
        self.stone_radius = self.cell_size * 0.35
        span = (self.board_size - 1) * self.cell_size
        self.origin_x = (event.width - span) / 2
        self.origin_y = (event.height - span) / 2
        self.canvas.delete("all")
        for i in range(self.board_size):
            x, y = self._position(Point(i, i))
            self.canvas.create_line(self.origin_x, y, self.origin_x + span, y, tags="grid")
            self.canvas.create_line(x, self.origin_y, x, self.origin_y + span, tags="grid")
        self.redraw_board()

    def _draw_stone(self, point: Point, color: str, tag="stones"):
        x, y = self._position(point)
        radius = self.stone_radius
        self.canvas.create_oval(
            x - radius, y - radius, x + radius, y + radius, fill=color, tags=tag
        )

    def redraw_board(self):
        self.canvas.delete("candidates")
        self.canvas.delete("stones")
        for move in self.board.move_stack:
            self._draw_stone(move.point, move.player.name.lower())

    def _play(self, point: Point) -> bool:
        """Return whether a legal move was made and play should continue."""
        player = self.board.current_player
        if not self.board.place(*point):
            return False
        self.redraw_board()
        if self.board.check_win(*point, player):
            result = f"{player} won!"
        elif len(self.board.move_stack) == self.board_size**2:
            result = "Draw!"
        else:
            return True

        if messagebox.askyesno("Game Over", f"{result}\nDo you want to play again?"):
            self.board.reset()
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
                depths = (1, 2) if play_move else (3,)
                for depth in depths:
                    answer = self.bot.minimax.run(max_depth=depth, board=snapshot)
                result.set_result(answer)
            except Exception as error:
                result.set_exception(error)

        try:
            threading.Thread(target=search, daemon=True).start()
        except RuntimeError as error:
            result.set_exception(error)
        self.busy = True
        self._poll_search(result, play_move)

    def _poll_search(self, result: Future, play_move: bool):
        # Only the Tk thread schedules callbacks or touches widgets.
        if not result.done():
            self.root.after(30, self._poll_search, result, play_move)
            return
        self.busy = False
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
            print(score, move)

    def on_key_m(self, event):
        if not self.busy and self.bot is not None:
            self._start_search(play_move=False)

    def on_key_l(self, event):
        if not self.busy and self.board.cancel():
            self.redraw_board()

    def on_key_p(self, event):
        self.canvas.delete("candidates")
        manager = self.board.candidates_manager
        for candidate in manager.candidates_added_white:
            self._draw_stone(candidate.point, "#ADD8E6", "candidates")
        for candidate in manager.candidates_added_black:
            self._draw_stone(candidate.point, "#F08080", "candidates")
