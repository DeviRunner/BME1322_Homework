# -*- coding: utf-8 -*-
"""gomoku_game.py — 广义五子棋 (m,n,k)-Game 棋局逻辑

与人机/人人/机机三种模式共用的核心状态机：负责落子、合法性检查、
K 连判定与和棋判定。棋盘大小 board_size 与连珠数 win_length 均为
构造参数，不写死具体数值，任意合法组合均可使用。
"""

EMPTY, BLACK, WHITE = 0, 1, 2
STONE_CHAR = {EMPTY: ".", BLACK: "X", WHITE: "O"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))  # 横、竖、两条斜线


class GomokuGame:
    def __init__(self, board_size=15, win_length=5):
        if board_size < 3:
            raise ValueError("board_size 必须 >= 3")
        if not (3 <= win_length <= board_size):
            raise ValueError("win_length 必须满足 3 <= win_length <= board_size")
        self.board_size = board_size
        self.win_length = win_length
        self.reset()

    def reset(self):
        n = self.board_size
        self.board = [[EMPTY] * n for _ in range(n)]
        self.current_player = BLACK
        self.last_move = None
        self.move_count = 0
        self.winner = None      # None: 未结束；0: 和棋；1/2: 获胜方
        self.game_over = False

    def get_board_copy(self):
        """返回棋盘的深拷贝，供 AI 只读使用。"""
        return [row[:] for row in self.board]

    def is_legal(self, r, c):
        n = self.board_size
        return 0 <= r < n and 0 <= c < n and self.board[r][c] == EMPTY

    def legal_moves(self):
        n = self.board_size
        return [(r, c) for r in range(n) for c in range(n)
                if self.board[r][c] == EMPTY]

    def check_win_at(self, r, c, player):
        """判断落子 (r, c) 后，player 是否连成 win_length 子及以上。"""
        n = self.board_size
        k = self.win_length
        for dr, dc in DIRECTIONS:
            count = 1
            for sign in (1, -1):
                rr, cc = r + sign * dr, c + sign * dc
                while 0 <= rr < n and 0 <= cc < n and self.board[rr][cc] == player:
                    count += 1
                    rr += sign * dr
                    cc += sign * dc
            if count >= k:
                return True
        return False

    def make_move(self, r, c):
        """在 (r, c) 为当前玩家落子，并更新游戏状态。

        返回 True 表示落子成功；坐标非法或棋局已结束返回 False。
        """
        if self.game_over:
            return False
        if not self.is_legal(r, c):
            return False

        player = self.current_player
        self.board[r][c] = player
        self.last_move = (r, c)
        self.move_count += 1

        if self.check_win_at(r, c, player):
            self.winner = player
            self.game_over = True
        elif self.move_count >= self.board_size * self.board_size:
            self.winner = 0
            self.game_over = True
        else:
            self.current_player = 3 - player
        return True

    def format_board(self):
        n = self.board_size
        header = "    " + " ".join(f"{c:>2}" for c in range(n))
        lines = [header]
        for r in range(n):
            row = " ".join(f"{STONE_CHAR[v]:>2}" for v in self.board[r])
            lines.append(f"{r:>3} {row}")
        return "\n".join(lines)
