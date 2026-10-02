#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gui.py - Tkinter graphical interface for Gomoku (PvE mode only).

The human player clicks on a board intersection to place a stone; the AI
replies automatically using the same protocol AI loaded by main_cli.py.
The AI runs in a background thread so the window never freezes while it
is thinking.

Usage:
    python gui.py --ai gomoku_ai.py --board 15 --win 5 --time 5 --human-color black



    cd /d "D:\大四上\人工智能\assignment1"
python gui.py --ai gomoku_ai.py --board 15 --win 5 --time 5 --human-color black
"""

import argparse
import queue
import threading
import tkinter as tk
from tkinter import messagebox

from gomoku_game import GomokuGame, BLACK, WHITE, EMPTY
from main_cli import load_ai, call_get_move

CELL = 36
MARGIN = 30
STONE_RADIUS = 15

STONE_FILL = {BLACK: "black", WHITE: "white"}
STONE_OUTLINE = {BLACK: "#202020", WHITE: "black"}
STONE_LABEL = {BLACK: "Black", WHITE: "White"}


class GomokuGUI:
    def __init__(self, root, ai_cls, ai_name, board_size, win_length, time_limit, human_player):
        self.root = root
        self.game = GomokuGame(board_size, win_length)
        self.board_size = board_size
        self.human_player = human_player
        self.ai_player = 3 - human_player
        self.ai = ai_cls(self.ai_player, board_size, win_length)
        self.ai_name = ai_name
        self.time_limit = time_limit

        self.event_queue = queue.Queue()
        self.ai_thinking = False
        self.result_announced = False

        size = MARGIN * 2 + (board_size - 1) * CELL
        root.title(f"Gomoku - PvE (you: {STONE_LABEL[human_player]}, AI: {ai_name})")

        left = tk.Frame(root)
        left.pack(side="left")
        self.canvas = tk.Canvas(left, width=size, height=size, bg="#DEB887",
                                 highlightthickness=0)
        self.canvas.pack(padx=10, pady=(10, 0))
        self.canvas.bind("<Button-1>", self.on_click)

        self.status = tk.Label(left, text="", font=("Segoe UI", 12))
        self.status.pack(pady=8)

        right = tk.Frame(root)
        right.pack(side="right", fill="y", padx=(0, 10), pady=10)
        tk.Label(right, text="Move record (X=Black, O=White)",
                 font=("Segoe UI", 10)).pack(anchor="w")
        text_frame = tk.Frame(right)
        text_frame.pack(fill="y", expand=True)
        scroll = tk.Scrollbar(text_frame)
        scroll.pack(side="right", fill="y")
        self.record = tk.Text(text_frame, width=20, height=1, state="disabled",
                              font=("Consolas", 11), yscrollcommand=scroll.set)
        self.record.pack(side="left", fill="y", expand=True)
        scroll.config(command=self.record.yview)
        self.move_count = 0

        root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.draw_board()
        self.update_status()

        if self.game.current_player == self.ai_player:
            self.trigger_ai_move()

        self.root.after(80, self.poll_queue)

    # -------------------------------------------------------------- drawing

    def draw_board(self):
        self.canvas.delete("all")
        n = self.board_size
        last = (n - 1) * CELL
        for i in range(n):
            offset = MARGIN + i * CELL
            self.canvas.create_line(MARGIN, offset, MARGIN + last, offset)
            self.canvas.create_line(offset, MARGIN, offset, MARGIN + last)

        for r, c in self.star_points():
            x, y = self.to_pixel(r, c)
            self.canvas.create_oval(x - 3, y - 3, x + 3, y + 3, fill="black")

        for r in range(n):
            for c in range(n):
                v = self.game.board[r][c]
                if v != EMPTY:
                    self.draw_stone(r, c, v)

        if self.game.last_move:
            r, c = self.game.last_move
            x, y = self.to_pixel(r, c)
            self.canvas.create_oval(x - 4, y - 4, x + 4, y + 4, outline="red", width=2)

    def draw_stone(self, r, c, player):
        x, y = self.to_pixel(r, c)
        self.canvas.create_oval(x - STONE_RADIUS, y - STONE_RADIUS,
                                 x + STONE_RADIUS, y + STONE_RADIUS,
                                 fill=STONE_FILL[player], outline=STONE_OUTLINE[player])

    def star_points(self):
        """Standard board markers: 4 corner stars symmetric about the center,
        plus the center point itself when the board size is odd."""
        n = self.board_size
        if n < 7:
            return []
        offset = 3 if n >= 13 else 2
        points = {
            (offset, offset),
            (offset, n - 1 - offset),
            (n - 1 - offset, offset),
            (n - 1 - offset, n - 1 - offset),
        }
        if n % 2 == 1:
            points.add((n // 2, n // 2))
        return points

    def record_move(self, player, r, c):
        self.move_count += 1
        mark = "X" if player == BLACK else "O"
        self.record.config(state="normal")
        self.record.insert("end", f"{self.move_count:>3}. {mark} ({r}, {c})\n")
        self.record.config(state="disabled")
        self.record.see("end")

    def to_pixel(self, r, c):
        return MARGIN + c * CELL, MARGIN + r * CELL

    def to_cell(self, x, y):
        c = round((x - MARGIN) / CELL)
        r = round((y - MARGIN) / CELL)
        return r, c

    # -------------------------------------------------------------- interaction

    def on_click(self, event):
        if self.game.game_over or self.ai_thinking:
            return
        if self.game.current_player != self.human_player:
            return
        r, c = self.to_cell(event.x, event.y)
        if not self.game.is_legal(r, c):
            return

        self.game.make_move(r, c)
        self.record_move(self.human_player, r, c)
        print(f"You -> ({r}, {c})")
        self.draw_board()
        self.update_status()
        if self.game.game_over:
            self.announce_result()
            return
        self.trigger_ai_move()

    def trigger_ai_move(self):
        self.ai_thinking = True
        self.update_status()
        board_snapshot = self.game.get_board_copy()
        last_move = self.game.last_move
        thread = threading.Thread(
            target=self._ai_worker, args=(board_snapshot, last_move), daemon=True)
        thread.start()

    def _ai_worker(self, board_snapshot, last_move):
        move, elapsed, error = call_get_move(
            self.ai, board_snapshot, last_move, self.time_limit)
        self.event_queue.put((move, elapsed, error))

    def poll_queue(self):
        try:
            while True:
                move, elapsed, error = self.event_queue.get_nowait()
                self.handle_ai_result(move, elapsed, error)
        except queue.Empty:
            pass
        self.root.after(80, self.poll_queue)

    def handle_ai_result(self, move, elapsed, error):
        self.ai_thinking = False
        player = self.ai_player

        def forfeit(reason):
            print(f"{self.ai_name} forfeits: {reason}")
            self.game.winner = self.human_player
            self.game.game_over = True

        if error:
            forfeit(error)
        elif not isinstance(move, (tuple, list)) or len(move) != 2:
            forfeit(f"illegal move {move!r}")
        else:
            r, c = move
            if (not isinstance(r, int) or not isinstance(c, int)
                    or isinstance(r, bool) or isinstance(c, bool)
                    or not self.game.is_legal(r, c)):
                forfeit(f"illegal move {move!r}")
            else:
                self.game.make_move(r, c)
                self.record_move(self.ai_player, r, c)
                print(f"{self.ai_name} -> ({r}, {c})  {elapsed:.2f}s")

        self.draw_board()
        self.update_status()
        if self.game.game_over:
            self.announce_result()

    # -------------------------------------------------------------- status

    def update_status(self):
        if self.game.game_over:
            return
        if self.ai_thinking:
            self.status.config(text=f"{self.ai_name} is thinking...")
        elif self.game.current_player == self.human_player:
            self.status.config(text=f"Your turn ({STONE_LABEL[self.human_player]})")
        else:
            self.status.config(text=f"{self.ai_name}'s turn")

    def announce_result(self):
        if self.result_announced:
            return
        self.result_announced = True
        print("\nFinal board:")
        print(self.game.format_board())
        if self.game.winner == 0:
            text = "Draw"
        elif self.game.winner == self.human_player:
            text = "You win!"
        else:
            text = f"{self.ai_name} wins!"
        self.status.config(text=text)
        messagebox.showinfo("Game Over", text)

    def on_close(self):
        if not self.result_announced:
            print("\nWindow closed before game over. Board at close time:")
            print(self.game.format_board())
        self.root.destroy()


def main():
    parser = argparse.ArgumentParser(description="Gomoku GUI (PvE mode)")
    parser.add_argument("--ai", required=True, help="Path to AI file (gomoku_ai.py)")
    parser.add_argument("--board", type=int, default=15, help="Board size N (default 15)")
    parser.add_argument("--win", type=int, default=5, help="Win length K (default 5)")
    parser.add_argument("--time", type=float, default=5.0,
                         help="AI time limit per move in seconds (default 5.0)")
    parser.add_argument("--human-color", choices=["black", "white"], default="black",
                         help="Human stone color (default black, moves first)")
    args = parser.parse_args()

    if args.board < 3:
        parser.error("--board must be >= 3")
    if not (3 <= args.win <= args.board):
        parser.error("must satisfy 3 <= --win <= --board")
    if args.time <= 0:
        parser.error("--time must be > 0")

    ai_cls, ai_name = load_ai(args.ai)
    human_player = BLACK if args.human_color == "black" else WHITE

    root = tk.Tk()
    GomokuGUI(root, ai_cls, ai_name, args.board, args.win, args.time, human_player)
    root.mainloop()


if __name__ == "__main__":
    main()
