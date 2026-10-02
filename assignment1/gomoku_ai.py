# -*- coding: utf-8 -*-
"""gomoku_ai.py — 统一协议 AI

MiniMax + Alpha-Beta + 迭代加深，评估函数按棋型打分，以 win_length
自适应。另有置换表、历史启发、VCF/VCT 威胁搜索三项加分优化。算法
细节与实验见 report.md。
"""

import random
import time

EMPTY, BLACK, WHITE = 0, 1, 2
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))

NAME = "basic-alphabeta"

TT_EXACT, TT_LOWER, TT_UPPER = 0, 1, 2


class _TimeUp(Exception):
    """迭代加深超时信号，不代表错误。"""


class GomokuAI:
    # 评估权重放成类属性，方便调参脚本用子类覆盖，不用碰逻辑本身。
    # {deficit（还差几子成 K 连）: (两端均堵, 一端开放, 两端均开放)}
    SHAPE_TABLE = {
        1: (50, 5000, 500000),
        2: (10, 200, 5000),
        3: (5, 50, 200),
    }
    SHAPE_DEFAULT = (1, 5, 20)   # deficit >= 4 兜底
    FORK_DOUBLE_FOUR = 120000
    FORK_FOUR_THREE = 40000
    FORK_DOUBLE_THREE = 15000
    THREAT_SHARE = 0.6   # 威胁搜索占每步时限的比例
    THREAT_CAP = 3.0     # 威胁搜索总预算上限（秒）
    VCF_DEPTH = 14       # 威胁搜索最大层数

    def __init__(self, player_id: int, board_size: int, win_length: int):
        self.player_id = player_id
        self.opponent_id = 3 - player_id
        self.board_size = board_size
        self.win_length = win_length
        self.max_depth_cap = 8
        self.time_reserve = 0.15
        self.vcf_depth_cap = self.VCF_DEPTH
        self._stones = None        # {BLACK: set(), WHITE: set()}
        self._candidates = None

        # Zobrist 哈希：局面哈希是已落子格子对应随机数的异或和，落子/
        # 悔棋只需异或一次即可增量更新。置换表/历史表跨整局保留（同一
        # 实例只服务一局），不在每次 get_move 时清空。
        rng = random.Random()
        n = board_size
        self._zobrist = {
            BLACK: [[rng.getrandbits(64) for _ in range(n)] for _ in range(n)],
            WHITE: [[rng.getrandbits(64) for _ in range(n)] for _ in range(n)],
        }
        self._hash = 0
        self._tt = {}
        self._history = {}

    # ---------------------------------------------------------- 对外接口

    def get_move(self, board, last_opponent_move, time_limit):
        self._deadline = time.perf_counter() + time_limit - self.time_reserve
        board = [row[:] for row in board]  # 防御性拷贝，不修改调用者传入的对象
        self._init_state(board)
        self._age_history()

        threat_budget = min(time_limit * self.THREAT_SHARE, self.THREAT_CAP)
        forced = self._forced_move(board, threat_budget)
        if forced is not None:
            return forced

        candidates = list(self._candidates)
        if not candidates:
            n = self.board_size
            return n // 2, n // 2
        if len(candidates) == 1:
            return candidates[0]

        candidates = self._order_moves(board, candidates, self.player_id)
        best_move = candidates[0]
        depth = 1
        try:
            while depth <= self.max_depth_cap:
                move, _ = self._search_root(board, candidates, depth)
                if move is not None:
                    best_move = move
                    candidates = self._reorder(candidates, best_move)
                depth += 1
        except _TimeUp:
            pass
        return best_move

    # ---------------------------------------------------- 增量状态维护

    def _init_state(self, board):
        """扫描一次棋盘建立棋子集合/候选点集合/哈希；此后靠 _make_move/
        _undo_move 增量更新。每次都重新扫描而不是信任跨调用的状态，
        因为传入的 board 每次都是裁判的新副本。"""
        n = self.board_size
        radius = 2
        self._stones = {BLACK: set(), WHITE: set()}
        self._hash = 0
        for r in range(n):
            for c in range(n):
                v = board[r][c]
                if v != EMPTY:
                    self._stones[v].add((r, c))
                    self._hash ^= self._zobrist[v][r][c]

        all_stones = self._stones[BLACK] | self._stones[WHITE]
        candidates = set()
        if not all_stones:
            candidates.add((n // 2, n // 2))
        else:
            for r, c in all_stones:
                for dr in range(-radius, radius + 1):
                    for dc in range(-radius, radius + 1):
                        rr, cc = r + dr, c + dc
                        if 0 <= rr < n and 0 <= cc < n and board[rr][cc] == EMPTY:
                            candidates.add((rr, cc))
        self._candidates = candidates

    def _make_move(self, board, r, c, player, radius=2):
        """落子并增量更新棋子集合/候选点/哈希，返回新增候选点供 _undo_move 撤销。"""
        n = self.board_size
        board[r][c] = player
        self._stones[player].add((r, c))
        self._candidates.discard((r, c))
        self._hash ^= self._zobrist[player][r][c]

        added = []
        for dr in range(-radius, radius + 1):
            for dc in range(-radius, radius + 1):
                rr, cc = r + dr, c + dc
                if (0 <= rr < n and 0 <= cc < n and board[rr][cc] == EMPTY
                        and (rr, cc) not in self._candidates):
                    self._candidates.add((rr, cc))
                    added.append((rr, cc))
        return added

    def _undo_move(self, board, r, c, player, added):
        board[r][c] = EMPTY
        self._stones[player].discard((r, c))
        for cell in added:
            self._candidates.discard(cell)
        self._candidates.add((r, c))
        self._hash ^= self._zobrist[player][r][c]

    # ---------------------------------------------------- 强制应对（战术安全网）

    def _forced_move(self, board, threat_budget):
        """minimax 之前的安全网，按优先级依次检查：

        1. 自己能直接获胜。
        2. 对手能直接获胜，必须挡（多个点则用评估函数挑一个）。
        3. 自己有 VCT 链条（见 _vct_search），直接走第一步。
        4. 对手一步能做出两端开放的活四，必须提前占位——除非自己这
           一步也能做出同等级的活四（抢攻更快）。
        5. 对手有 VCT 链条，占据链条第一步破坏这条必胜路径。

        threat_budget（秒）是威胁搜索总预算，对手占 60%（防守更要紧）、自己占 40%，互不挤占。
        """
        my_wins = self._winning_cells(board, self.player_id)
        if my_wins:
            return next(iter(my_wins))

        opp_wins = self._winning_cells(board, self.opponent_id)
        if opp_wins:
            return self._best_of(board, opp_wins)

        my_vct_move = self._safe_vct(board, self.player_id, threat_budget * 0.4)
        if my_vct_move is not None:
            return my_vct_move

        opp_open_four_cells = self._cells_creating_open_four(board, self.opponent_id)
        if opp_open_four_cells and not self._can_make_open_four(board, self.player_id):
            return self._best_of(board, opp_open_four_cells)

        opp_vct_move = self._safe_vct(board, self.opponent_id, threat_budget * 0.6)
        if opp_vct_move is not None and not self._can_make_open_four(board, self.player_id):
            return opp_vct_move

        return None

    def _winning_cells(self, board, player):
        """player 下一手能直接连成 K 子的所有落子点（只需查 _candidates，
        半径 2 足以覆盖任意 K，包括跳子补空）。"""
        cells = set()
        for r, c in self._candidates:
            board[r][c] = player
            if self._is_win(board, r, c, player):
                cells.add((r, c))
            board[r][c] = EMPTY
        return cells

    def _would_create_open_four(self, board, r, c, player):
        """落子后重新测量四个方向的连续长度，而不是预判当前棋型，天然
        覆盖跳三补空（如 X.XX）这类间断棋型。"""
        n = self.board_size
        k = self.win_length
        board[r][c] = player
        result = False
        for dr, dc in DIRECTIONS:
            count = 1
            rr, cc = r + dr, c + dc
            while 0 <= rr < n and 0 <= cc < n and board[rr][cc] == player:
                count += 1
                rr += dr
                cc += dc
            end_open = 0 <= rr < n and 0 <= cc < n and board[rr][cc] == EMPTY

            rr2, cc2 = r - dr, c - dc
            while 0 <= rr2 < n and 0 <= cc2 < n and board[rr2][cc2] == player:
                count += 1
                rr2 -= dr
                cc2 -= dc
            start_open = 0 <= rr2 < n and 0 <= cc2 < n and board[rr2][cc2] == EMPTY

            if k - count <= 1 and end_open and start_open:
                result = True
                break
        board[r][c] = EMPTY
        return result

    def _cells_creating_open_four(self, board, player):
        return {(r, c) for r, c in self._candidates
                if self._would_create_open_four(board, r, c, player)}

    def _can_make_open_four(self, board, player):
        """只有两端都开放的活四才是无论如何都拦不住的棋型，值得放弃回防；
        单端开放的冲四只逼对手应一步，赢不了与活三的速度竞赛。"""
        return any(self._would_create_open_four(board, r, c, player)
                   for r, c in self._candidates)

    # ------------------------------------------ VCF（连续冲四）威胁搜索

    def _snapshot(self, board):
        return ([row[:] for row in board], {k: set(v) for k, v in self._stones.items()},
                set(self._candidates), self._hash)

    def _restore(self, board, saved):
        """超时异常会从递归深处直接抛出，来不及撤销试下的棋子；恢复现场，
        否则后续安全网规则/minimax 会在被污染的棋盘上运行。"""
        rows, stones, candidates, h = saved
        for r, row in enumerate(rows):
            board[r][:] = row
        self._stones, self._candidates, self._hash = stones, candidates, h

    def _deepen(self, search, board, attacker):
        """威胁搜索逐层加深：直接按最大深度做深度优先会先陷进深处的失败分支
        耗尽时限，导致浅层就存在的杀法（如四三）被超时漏掉。"""
        for depth in range(1, self.vcf_depth_cap + 1):
            move = search(board, attacker, 3 - attacker, depth)
            if move is not None:
                return move
        return None

    def _safe_vcf(self, board, attacker, budget):
        """带独立时限的包装，超时视为"没找到"，不让异常泄漏到 _forced_move 外。"""
        old_deadline = self._deadline
        self._deadline = min(self._deadline, time.perf_counter() + budget)
        saved = self._snapshot(board)
        try:
            return self._deepen(self._vcf_search, board, attacker)
        except _TimeUp:
            self._restore(board, saved)
            return None
        finally:
            self._deadline = old_deadline

    def _vcf_search(self, board, attacker, defender, depth_budget):
        """只考虑 attacker 能否形成冲四：完成点 >=2（活四）直接判定必胜；
        只有 1 个完成点则 defender 被迫挡住（除非 defender 已有更快的
        直接获胜手），递归看 attacker 能否延续链条。"""
        self._check_time()
        if depth_budget <= 0:
            return None

        for r, c in list(self._candidates):
            added = self._make_move(board, r, c, attacker)
            completions = self._winning_cells(board, attacker)
            outcome = None
            # defender 检查必须同时覆盖两个分支：defender 被逼着挡的那个
            # 格子有时会顺带帮自己凑成新的获胜点，不能只在"单一完成点"
            # 分支里查，否则会漏判 defender 其实会无视这步直接取胜。
            if completions and not self._winning_cells(board, defender):
                if len(completions) >= 2:
                    outcome = (r, c)
                else:
                    block_cell = next(iter(completions))
                    b_added = self._make_move(board, block_cell[0], block_cell[1], defender)
                    nxt = self._vcf_search(board, attacker, defender, depth_budget - 1)
                    self._undo_move(board, block_cell[0], block_cell[1], defender, b_added)
                    if nxt is not None:
                        outcome = (r, c)
            self._undo_move(board, r, c, attacker, added)
            if outcome is not None:
                return outcome
        return None

    # ------------------------------------------ VCT（连续强制着法）威胁搜索

    def _would_create_live_three(self, board, r, c, player):
        """同 _would_create_open_four，但判定 deficit==2 的活三，返回
        两个开放端坐标，没有则 None。"""
        n = self.board_size
        k = self.win_length
        board[r][c] = player
        result = None
        for dr, dc in DIRECTIONS:
            count = 1
            rr, cc = r + dr, c + dc
            while 0 <= rr < n and 0 <= cc < n and board[rr][cc] == player:
                count += 1
                rr += dr
                cc += dc
            end_cell = (rr, cc)
            end_open = 0 <= rr < n and 0 <= cc < n and board[rr][cc] == EMPTY

            rr2, cc2 = r - dr, c - dc
            while 0 <= rr2 < n and 0 <= cc2 < n and board[rr2][cc2] == player:
                count += 1
                rr2 -= dr
                cc2 -= dc
            start_cell = (rr2, cc2)
            start_open = 0 <= rr2 < n and 0 <= cc2 < n and board[rr2][cc2] == EMPTY

            if k - count == 2 and end_open and start_open:
                result = (start_cell, end_cell)
                break
        board[r][c] = EMPTY
        return result

    def _completions_through(self, board, r, c, player):
        """board[r][c] 已是 player 时，只看穿过该点的长度 k 窗口：恰有 k-1 个
        己方子、1 个空格、无对方子，则空格是完成点。与"落子后全盘重扫
        _winning_cells"等价，但只检查本步新产生的完成点，快得多。"""
        n = self.board_size
        k = self.win_length
        cells = set()
        for dr, dc in DIRECTIONS:
            for off in range(k):
                sr, sc = r - off * dr, c - off * dc
                er, ec = sr + (k - 1) * dr, sc + (k - 1) * dc
                if not (0 <= sr < n and 0 <= sc < n and 0 <= er < n and 0 <= ec < n):
                    continue
                stones = 0
                empty = None
                ok = True
                for i in range(k):
                    rr, cc = sr + i * dr, sc + i * dc
                    v = board[rr][cc]
                    if v == player:
                        stones += 1
                    elif v == EMPTY:
                        if empty is not None:
                            ok = False
                            break
                        empty = (rr, cc)
                    else:
                        ok = False
                        break
                if ok and stones == k - 1 and empty is not None:
                    cells.add(empty)
        return cells

    def _has_forcing_four(self, board, player):
        """player 是否有一步能形成冲四；用于判断 defender 会不会无视
        attacker 的活三、自己抢开冲四——有这个可能就保守放弃这条活三分支。"""
        for r, c in self._candidates:
            board[r][c] = player
            found = bool(self._completions_through(board, r, c, player))
            board[r][c] = EMPTY
            if found:
                return True
        return False

    def _safe_vct(self, board, attacker, budget):
        """先用便宜的 VCF 找纯冲四链（占预算 40%），找不到再用 VCT。预算
        是本次搜索自己的秒数，不与别的搜索共用截止时间——否则先跑的搜索
        会把预算吃光，后跑的（如查对手杀法）直接超时。"""
        start = time.perf_counter()
        move = self._safe_vcf(board, attacker, budget * 0.4)
        if move is not None:
            return move
        old_deadline = self._deadline
        self._deadline = min(self._deadline, start + budget)
        saved = self._snapshot(board)
        try:
            return self._deepen(self._vct_search, board, attacker)
        except _TimeUp:
            self._restore(board, saved)
            return None
        finally:
            self._deadline = old_deadline

    def _vct_search(self, board, attacker, defender, depth_budget):
        """在 VCF 基础上把"做出活三"也算强制着法。冲四分支处理同
        _vcf_search；活三分支要求 defender 既无直接获胜手也无冲四可走
        （否则保守放弃），且两个开放端都被挡住后链条仍能继续，两个
        分支都成立才算数。冲四优先于活三尝试（分支更窄更快）。"""
        self._check_time()
        if depth_budget <= 0:
            return None

        candidates = list(self._candidates)
        four_moves = []       # [(r, c, completions)]
        three_moves = []      # [(r, c, (end1, end2))]
        for r, c in candidates:
            board[r][c] = attacker
            completions = self._completions_through(board, r, c, attacker)
            board[r][c] = EMPTY
            if completions:
                four_moves.append((r, c, completions))

        four_coords = {(r, c) for r, c, _ in four_moves}
        for r, c in candidates:
            if (r, c) in four_coords:
                continue
            ends = self._would_create_live_three(board, r, c, attacker)
            if ends:
                three_moves.append((r, c, ends))

        for r, c, completions in four_moves:
            added = self._make_move(board, r, c, attacker)
            outcome = None
            if not self._winning_cells(board, defender):
                if len(completions) >= 2:
                    outcome = (r, c)
                else:
                    block_cell = next(iter(completions))
                    b_added = self._make_move(board, block_cell[0], block_cell[1], defender)
                    nxt = self._vct_search(board, attacker, defender, depth_budget - 1)
                    self._undo_move(board, block_cell[0], block_cell[1], defender, b_added)
                    if nxt is not None:
                        outcome = (r, c)
            self._undo_move(board, r, c, attacker, added)
            if outcome is not None:
                return outcome

        for r, c, ends in three_moves:
            added = self._make_move(board, r, c, attacker)
            outcome = None
            if (not self._winning_cells(board, defender)
                    and not self._has_forcing_four(board, defender)):
                both_blocks_still_lose = True
                for br, bc in ends:
                    b_added = self._make_move(board, br, bc, defender)
                    nxt = self._vct_search(board, attacker, defender, depth_budget - 1)
                    self._undo_move(board, br, bc, defender, b_added)
                    if nxt is None:
                        both_blocks_still_lose = False
                        break
                if both_blocks_still_lose:
                    outcome = (r, c)
            self._undo_move(board, r, c, attacker, added)
            if outcome is not None:
                return outcome

        return None

    def _best_of(self, board, cells):
        """给定候选点集合，用静态评估函数挑一个最有利的。"""
        best_move, best_score = None, float("-inf")
        player = self.player_id
        for r, c in cells:
            board[r][c] = player
            self._stones[player].add((r, c))
            score = self._evaluate(board)
            self._stones[player].discard((r, c))
            board[r][c] = EMPTY
            if score > best_score:
                best_score, best_move = score, (r, c)
        return best_move

    # ---------------------------------------------------------- 搜索

    def _check_time(self):
        if time.perf_counter() >= self._deadline:
            raise _TimeUp()

    def _search_root(self, board, candidates, depth):
        best_score = float("-inf")
        best_move = None
        alpha, beta = float("-inf"), float("inf")

        for r, c in candidates:
            self._check_time()
            added = self._make_move(board, r, c, self.player_id)
            if self._is_win(board, r, c, self.player_id):
                score = 10 ** 9
            else:
                score = self._minimax(board, depth - 1, alpha, beta, False)
            self._undo_move(board, r, c, self.player_id, added)

            if score > best_score:
                best_score, best_move = score, (r, c)
            alpha = max(alpha, best_score)
        return best_move, best_score

    def _minimax(self, board, depth, alpha, beta, maximizing):
        self._check_time()
        if depth == 0:
            return self._evaluate(board)

        # 置换表：同一局面若已在不低于当前深度下搜过，直接复用（或用
        # 存储的上/下界收紧窗口），避免不同分支转置到同一局面时重搜。
        key = self._hash
        original_alpha = alpha
        entry = self._tt.get(key)
        tt_move = None
        if entry is not None:
            e_depth, e_score, e_flag, e_move = entry
            tt_move = e_move
            if e_depth >= depth:
                if e_flag == TT_EXACT:
                    return e_score
                elif e_flag == TT_LOWER:
                    alpha = max(alpha, e_score)
                elif e_flag == TT_UPPER:
                    beta = min(beta, e_score)
                if alpha >= beta:
                    return e_score

        player = self.player_id if maximizing else self.opponent_id
        moves = list(self._candidates)
        if not moves:
            return self._evaluate(board)
        moves = self._order_moves(board, moves, player)
        if tt_move is not None and tt_move in moves:
            moves = self._reorder(moves, tt_move)

        best_here = None
        if maximizing:
            value = float("-inf")
            for r, c in moves:
                added = self._make_move(board, r, c, player)
                if self._is_win(board, r, c, player):
                    self._undo_move(board, r, c, player, added)
                    value, best_here = 10 ** 9 - (self.max_depth_cap - depth), (r, c)
                    break
                child = self._minimax(board, depth - 1, alpha, beta, False)
                self._undo_move(board, r, c, player, added)
                if child > value:
                    value, best_here = child, (r, c)
                alpha = max(alpha, value)
                if alpha >= beta:
                    self._record_history(r, c, depth)
                    break
        else:
            value = float("inf")
            for r, c in moves:
                added = self._make_move(board, r, c, player)
                if self._is_win(board, r, c, player):
                    self._undo_move(board, r, c, player, added)
                    value, best_here = -(10 ** 9) + (self.max_depth_cap - depth), (r, c)
                    break
                child = self._minimax(board, depth - 1, alpha, beta, True)
                self._undo_move(board, r, c, player, added)
                if child < value:
                    value, best_here = child, (r, c)
                beta = min(beta, value)
                if alpha >= beta:
                    self._record_history(r, c, depth)
                    break

        if value <= original_alpha:
            flag = TT_UPPER
        elif value >= beta:
            flag = TT_LOWER
        else:
            flag = TT_EXACT
        self._tt[key] = (depth, value, flag, best_here)
        return value

    # ---------------------------------------------------------- 辅助函数

    def _is_win(self, board, r, c, player):
        n = self.board_size
        k = self.win_length
        for dr, dc in DIRECTIONS:
            count = 1
            for sign in (1, -1):
                rr, cc = r + sign * dr, c + sign * dc
                while 0 <= rr < n and 0 <= cc < n and board[rr][cc] == player:
                    count += 1
                    rr += sign * dr
                    cc += sign * dc
            if count >= k:
                return True
        return False

    @staticmethod
    def _reorder(candidates, best_move):
        if best_move in candidates:
            return [best_move] + [m for m in candidates if m != best_move]
        return candidates

    def _quick_score(self, board, r, c, player):
        """着法排序用的轻量启发式：只看落子点四个方向的棋型分，不做
        完整局面评估。"""
        n = self.board_size
        k = self.win_length
        board[r][c] = player
        total = 0
        for dr, dc in DIRECTIONS:
            count = 1
            rr, cc = r + dr, c + dc
            while 0 <= rr < n and 0 <= cc < n and board[rr][cc] == player:
                count += 1
                rr += dr
                cc += dc
            end_open = 0 <= rr < n and 0 <= cc < n and board[rr][cc] == EMPTY
            rr2, cc2 = r - dr, c - dc
            while 0 <= rr2 < n and 0 <= cc2 < n and board[rr2][cc2] == player:
                count += 1
                rr2 -= dr
                cc2 -= dc
            start_open = 0 <= rr2 < n and 0 <= cc2 < n and board[rr2][cc2] == EMPTY
            open_ends = int(end_open) + int(start_open)
            total += self._shape_score(count, open_ends, k)
        board[r][c] = EMPTY
        return total

    def _order_moves(self, board, moves, player):
        """quick_score 是主键，历史分数只作次级 tie-breaker（两者量纲
        差异很大，加权相加容易互相盖过）。"""
        scored = [(self._quick_score(board, r, c, player),
                   self._history.get((r, c), 0), r, c) for r, c in moves]
        scored.sort(key=lambda t: (t[0], t[1]), reverse=True)
        return [(r, c) for _, _, r, c in scored]

    def _record_history(self, r, c, depth):
        self._history[(r, c)] = self._history.get((r, c), 0) + depth * depth

    def _age_history(self):
        """每次 get_move 开始时衰减一半，而不是清零或永久保留，避免
        早期棋局的分数主导后续完全不同局面下的排序。"""
        stale = []
        for key in self._history:
            self._history[key] *= 0.5
            if self._history[key] < 1:
                stale.append(key)
        for key in stale:
            del self._history[key]

    # ---------------------------------------------------------- 评估函数

    def _evaluate(self, board):
        return (self._score_player(board, self.player_id)
                - self._score_player(board, self.opponent_id))

    def _scan_shapes(self, board, player):
        """遍历 player 的连子线段，每条方向线只从起点扫一次（上一格不
        是同色即为起点），避免重复计数。只遍历 self._stones[player]
        而非整个棋盘，是主要性能优化点。

        返回 (length, open_ends, pre_cell, post_cell)：pre/post_cell
        是线段两端相邻格坐标，越界或非空为 None。
        """
        n = self.board_size
        shapes = []
        for r, c in self._stones[player]:
            for dr, dc in DIRECTIONS:
                pr, pc = r - dr, c - dc
                if 0 <= pr < n and 0 <= pc < n and board[pr][pc] == player:
                    continue

                length = 0
                rr, cc = r, c
                while 0 <= rr < n and 0 <= cc < n and board[rr][cc] == player:
                    length += 1
                    rr += dr
                    cc += dc

                pre_cell = (pr, pc) if 0 <= pr < n and 0 <= pc < n and board[pr][pc] == EMPTY else None
                post_cell = (rr, cc) if 0 <= rr < n and 0 <= cc < n and board[rr][cc] == EMPTY else None
                open_ends = (pre_cell is not None) + (post_cell is not None)
                shapes.append((length, open_ends, pre_cell, post_cell))
        return shapes

    def _score_player(self, board, player):
        """按棋型（连子长度 + 两端开放情况）打分，以 win_length 自适应。
        额外统计冲四/活三次数，给双四、四+活三、双活三这类"叉"加分——
        逐条线加性打分体现不出叉比孤立威胁更致命。"""
        k = self.win_length
        total = 0
        four_count = 0
        live_three_count = 0
        for length, open_ends, _pre, _post in self._scan_shapes(board, player):
            deficit = k - length
            total += self._shape_score(length, open_ends, k)
            if deficit == 1 and open_ends >= 1:
                four_count += 1
            elif deficit == 2 and open_ends == 2:
                live_three_count += 1

        total += self._fork_bonus(four_count, live_three_count)
        return total

    @classmethod
    def _fork_bonus(cls, four_count, live_three_count):
        bonus = 0
        if four_count >= 2:
            bonus += cls.FORK_DOUBLE_FOUR
        if four_count >= 1 and live_three_count >= 1:
            bonus += cls.FORK_FOUR_THREE
        if live_three_count >= 2:
            bonus += cls.FORK_DOUBLE_THREE
        return bonus

    @classmethod
    def _shape_score(cls, length, open_ends, k):
        deficit = k - length
        if deficit <= 0:
            return 10 ** 9
        scores = cls.SHAPE_TABLE.get(deficit, cls.SHAPE_DEFAULT)
        return scores[open_ends]
