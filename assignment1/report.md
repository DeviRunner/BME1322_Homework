# 广义五子棋游戏与对抗搜索 —— 实验报告

## 1. 总体设计

### 1.1 代码结构

```
assignment1/
├── gomoku_ai.py      # 统一协议 AI（评赛用，路径/类名/接口签名不可改）
├── gomoku_game.py    # 棋局逻辑：落子、K 连判定、和棋判定（N、K 完全参数化）
├── main_cli.py       # 命令行入口：人人 / 人机 / 机机三种模式
├── gui.py            # 图形界面（Tkinter）：人机对战，点击落子，右侧显示棋谱
├── random_ai.py      # 参考实现：随机合法落子，用于自测和实验基线
├── requirements.txt  # 仅用标准库
└── report.md
```

### 1.2 三种对战模式

- **人人对战**：`main_cli.py pvp`，两名玩家在终端交替输入 `row col`。
- **人机对战**：CLI 版 `main_cli.py pve`；GUI 版 `gui.py`，点击棋盘交叉点落子。GUI 中 AI 在后台线程搜索，结果通过队列传回主线程，窗口不会卡死；棋盘为经典样式（网格 + 星位 + 天元），红圈标出最后一手，右侧面板实时记录棋谱。
- **机机对战**：`main_cli.py eve`，加载两份协议 AI 文件自动对局，支持 `--games` 交换先后手、`--quiet`；超时看门狗（独立线程 + `join(time_limit)`）的做法与课程裁判 `arena.py` 一致，超时/异常/非法落子直接判负。

```bash
python main_cli.py pvp --board 9 --win 4
python main_cli.py pve --ai gomoku_ai.py --board 15 --win 5 --time 5 --human-color black
python gui.py --ai gomoku_ai.py --board 15 --win 5 --time 5 --human-color black
python main_cli.py eve --ai-a gomoku_ai.py --ai-b random_ai.py --board 15 --win 5 --time 5 --games 2
```

### 1.3 N、K 配置机制

游戏程序与 AI 都通过 `--board N --win K` 接收配置，构造函数把它们存为实例属性，其后所有涉及尺寸与连珠数的地方都读取这两个属性。AI 的棋型打分、胜负判断、威胁搜索统一用 `self.win_length` 计算"还差几子成 K 连"，所以同一份 `gomoku_ai.py` 。

### 1.4 版本与实验约定

| 版本 | 内容 | 对应章节 |
|---|---|---|
| **v1.0** | MiniMax + Alpha-Beta + 迭代加深 + 候选着法 + 着法排序 + 评估函数 + 三条硬规则安全网 | 第 2 节 |
| **v2.0** | v1.0 + 置换表 + 历史启发 + VCF/VCT 威胁搜索 + 加强的安全网 | 第 3 节 |

除特别说明外，实验都直接用 `gomoku_game.py` 对局（规则与 `arena.py` 一致）并调用 `GomokuAI.get_move` 计时。为在合理时间内跑完足够多局，实验里 AI 每步时限为 1.0 秒（比赛默认 5 秒）。AI 本身是确定性的，**自我对战类实验必须加随机开局**，否则同一配置每次都精确重放同一盘棋。每个实验会注明它跑在哪个版本上。

## 2. v1.0：满足基础要求的版本

### 2.1 搜索框架

核心是 **MiniMax + Alpha-Beta 剪枝**，外层套 **迭代加深**：从深度 1 开始逐层加深，每层用上一层的最优着法把候选列表重排（好着法排前，提升下一层剪枝），时间耗尽时用 `_TimeUp` 异常从递归深处跳出，返回上一层已完整搜完的最佳着法——无论时限多少都有可用解，也不必预先猜搜多深。

```
function get_move(board, last_move, time_limit):
    deadline = now() + time_limit - reserve
    forced = forced_move(board)            # 安全网，见 2.4
    if forced is not None: return forced

    candidates = order_by_quick_score(candidate_moves(board))
    best = candidates[0]
    for depth = 1, 2, 3, ...:
        try:
            best = search_root(board, candidates, depth)
            candidates = float_to_front(candidates, best)
        except TimeUp: break
    return best

function minimax(board, depth, alpha, beta, maximizing):
    if depth == 0: return evaluate(board)
    for move in order_by_quick_score(candidate_moves(board)):
        make_move(move)
        if is_win(move): value = WIN_SCORE
        else: value = minimax(board, depth-1, alpha, beta, not maximizing)
        undo_move(move)
        update alpha / beta; prune if alpha >= beta
    return best value
```

### 2.2 候选着法与性能优化

- **候选着法**：只考虑已有棋子切比雪夫距离 ≤ 2 的空位，棋盘全空时下中心。半径 2 足以覆盖任意 K 下"补空成连"的情形（窗口内差一子成 K 连时，缺口格必与窗口内某个己方棋子相邻）。
- **增量维护**：最初每个节点都全盘扫描生成候选、评估也整盘扫描，一个 69 候选点的中局局面跑到深度 3 就要 6.19 秒。改为 `_init_state` 每次 `get_move` 只扫一次，之后 `_make_move/_undo_move` 只更新受影响邻域，评估只遍历己方棋子集合。同一局面深度 3 降到 0.45 秒（约 14 倍），5 秒内能稳定到深度 4~5。
- **着法排序**：展开子节点前用轻量启发 `_quick_score`（只看落子点四个方向的棋型分）排序，提升剪枝率。

### 2.3 评估函数

按"棋型"打分：某方向上连续同色棋子长度与两端是否开放。定义 `deficit = K − 连子长度`，deficit 越小、开放端越多，分数指数级增高。再统计冲四/活四、活三，对**叉**（双四、四三、双三：同一步在两个方向同时制造强威胁，对手只能防一个）加额外分——逐线独立相加体现不出"叉比孤立威胁更致命"。

### 2.4 战术安全网 `_forced_move`

只靠有限深度搜索 + 评估，会在实测中暴露致命问题：迭代加深在复杂局面常只能完整搜完深度 1，深度 1 看不到对手的应对。因此在进入 minimax 之前先做**不依赖深度**的检查：

1. 自己一步能赢 → 直接走；
2. 对手一步能赢 → 必须挡；
3. 对手有一步能做出两端开放的活四 → 提前占据那个点，除非自己这一步也能做出活四（抢攻更快）。

第 3 条的判定不是匹配固定"连三"模板，而是直接模拟"对手在每个空位落子是否形成活四"，所以连续三 `XXX` 与跳三 `X.XX` 同样识别，无需维护模式表。

### 2.5 自适应与合规

- 所有"连成几子"的判断都以 `self.win_length` 为参数；候选半径与棋盘尺寸无关。
- `get_move` 开头深拷贝传入的 `board`，搜索在拷贝上进行，不修改调用者的对象。
- 每局裁判新建 `GomokuAI` 实例；实例内的缓存只在同一局的回合间保留，不跨局记忆。
- **时限管理**：`get_move` 开头算出截止时间 `deadline = now + time_limit − 0.15s`（预留 0.15 秒给返回与调度），搜索中定期检查，超时就抛 `_TimeUp` 跳出，返回上一层已完整搜完的最佳着法，不会"顶格"用满时限；v2.0 的威胁搜索另有独立预算（3.4 节）。实测 5 秒时限下单步最长 4.85 秒、1 秒时限下 0.85 秒（3.6.1）。
- 没有任何针对特定对手 ID/名字的判断；唯一的固定启发是"空盘下中心"，不构成查表式固定应答。

### 2.6 实验：对 random_ai 的胜率与思考时间

配置：9×9，K=5，time_limit=1.0s，20 局（交换先后手各 10 局）。

| 指标 | 结果 |
|---|---|
| 战绩 | **20 胜 0 平 0 负**，胜率 100% |
| 平均对局长度 | 11.7 手 |
| AI 平均每步思考时间 | 641.1 ms |
| AI 单步最长思考时间 | 850.5 ms |

稳定击败random ai，大多数对局 15 手内结束。平均思考时间明显低于 1.0 秒时限，说明迭代加深会较快收敛，或被安全网直接命中。

### 2.7 失败棋谱的原因分析

我（人类，执黑）在 GUI 里对 v1.0 反复对局并复盘，先后暴露了两类问题。

#### 2.7.1 开发中修复的逻辑问题

1. **浅层搜索看不到对手的应对**：深度 1 的静态评估只看自己这步的收益，AI 在"对手已有活三、自己又能抢出双三"时选择抢攻而放任对手活三坐大，最终输掉。修复：加入 2.4 节的硬规则安全网。
2. **"能抢攻就不用回防"的例外过宽**：安全网起初认为"自己能形成冲四（一端开放即可）"就可放弃回防，但冲四只能逼对手应一步，并不保证赢下与对手活三的速度竞赛。收紧为必须是**两端开放的活四**才允许不防。
3. **"叉"的权重过高压过防守判断**：为让 AI 认出叉棋型给了很高的组合加分，结果 AI 会为抢自己的双三而无视对手已摆出的活三。降低组合加分，并把"必须防守"从"依赖权重排序"改为不依赖权重的硬规则，避免"权重调得好不好"决定生死。

#### 2.7.2 三次"多威胁点"失利

上述修复后，v1.0 在 15×15、K=5、5 秒时限下又输了三局（完整棋谱与终局棋盘见附录 A/B/C）。复盘定位到决策点后发现安全网都正确挡住了每个**单独出现**的威胁，问题是对手能同时铺出多个杀棋点，AI 一步只能占一个：

| 局 | 失利原因 |
|---|---|
| 第一局 | 对手用 `(2,5)`、`(2,7)` 等看似无害的闲着铺垫，埋出两个相互独立的活四落点 `(2,6)` 与 `(11,10)`；AI 挡一个，对手从另一个获胜。 |
| 第二局 | 对手把第 10 列竖三连出后，盘面同时出现三个活四落点 `(12,10)`/`(11,7)`/`(11,11)`；AI 挡 `(11,7)`，对手从 `(12,10)` 获胜。 |
| 第三局 | 对手同时把两条线做到"只差一子成五"（`(5,10)`/`(4,12)`），AI 挡哪个都输在另一个上。 |

**共同结论**：v1.0 能可靠防住单一、已成型的活三/活四，但对"通过多步铺垫、最终汇聚成多个同时成立的杀棋点"的复合杀棋（VCT, Victory by Continuous Threat）缺乏预判。这些铺垫着法本身只是活二/活三级别的发展，评估函数与 depth≤5 的 minimax 都看不到后面的汇聚。这直接决定了 v2.0 的方向：显式搜索"连续威胁"。

## 3. v2.0：进阶版本

### 3.1 置换表

用 Zobrist 哈希标识局面（每个"格子 + 棋色"对应一个随机 64 位数，局面哈希为已落子随机数的异或和），随 `_make_move/_undo_move` 每次只异或一次增量更新。`_minimax` 进入节点先查表：同一局面若已在不低于当前深度下搜过，直接复用结果或用上/下界收紧 alpha-beta 窗口；命中的最佳着法排到候选最前。表在同一局内持续保留（不跨局）。

```
function minimax(board, depth, alpha, beta, maximizing):
    entry = TT[hash]                                  # hash 由 make_move/undo_move 增量维护
    if entry and entry.depth >= depth:
        if entry.flag == EXACT: return entry.score
        if entry.flag == LOWER: alpha = max(alpha, entry.score)
        if entry.flag == UPPER: beta  = min(beta,  entry.score)
        if alpha >= beta: return entry.score
    if depth == 0: return evaluate(board)
    alpha0 = alpha
    for move in order(candidates, first = entry.best_move):   # 置换表最佳着法优先
        make_move(move)
        value = WIN_SCORE if is_win(move) else minimax(board, depth-1, alpha, beta, not maximizing)
        undo_move(move)
        update best / alpha / beta; if alpha >= beta: record_history(move, depth); break
    TT[hash] = (depth, best score, flag by (alpha0, beta), best move)
    return best score
```
同一局面下，深度 4 耗时 2.43s → 1.40s（约快 42%），深度 5 从 7.83s → 5.10s。

### 3.2 历史启发（负结果）

记录哪些落子点在其他分支造成过 alpha-beta 剪枝（按 `depth²` 加权），排序时作为 `_quick_score` 之外的次级依据，每次 `get_move` 开始衰减一半。**实测基本无效**：同一局面深度 3~6 的耗时 0.37/1.50/5.16/24.60s，对比只有置换表的 0.34/1.40/5.10/24.57s，在误差内。推测原因：半径 2 邻域下中局候选只有几十个，`_quick_score` 已经排得差不多了。保留代码，不算已验证的提升。

### 3.3 VCF / VCT 威胁搜索

针对 2.7.2 的失利，实现了威胁空间搜索：

- **VCF**（连续冲四）：只考虑能形成冲四的着法。冲四几乎总强迫防守方在唯一的开放端应一手，分支因子极小，能搜到远深于普通 minimax 的层数。冲四有 ≥2 个完成点（活四）则防守方拦不住，链条成功；只有 1 个完成点则视为被迫挡在那里，递归看攻方能否继续冲四。
- **VCT**：在 VCF 基础上把"做出两端开放的活三"也算强制着法。活三有**两个**开放端，防守方挡哪个都合理，所以要求攻方在**两种**挡法之后都还能把链条走下去。同时在假定防守方"必须回应"之前，要检查防守方既没有更快的直接取胜手，也没有自己的冲四可走（否则它会无视这步活三、反客为主）。

伪代码（VCF 是只保留"冲四"分支的特例）：

```
function vct_search(board, attacker, defender, depth):      # 返回必胜链的第一步或 None
    if depth == 0: return None
    fours  = [m for m in candidates if attacker 落 m 后存在"差一子成 K 连"的完成点]
    threes = [m for m in candidates if m not in fours and attacker 落 m 形成两端开放的活三]

    for m in fours:                                          # 冲四优先：分支窄、强制性最强
        make_move(m, attacker)
        if defender 已有直接获胜点: undo; continue           # 两个分支都必须检查
        if m 的完成点 >= 2:                                  # 活四，defender 拦不住
            return m
        make_move(唯一完成点, defender)                      # defender 被迫挡住
        ok = vct_search(board, attacker, defender, depth-1) is not None
        undo 两步
        if ok: return m

    for m in threes:
        make_move(m, attacker)
        if defender 没有直接获胜点 and defender 没有冲四可走:
            if all( vct_search(... 在 defender 挡住活三的某一端 e 后 ...) is not None
                    for e in m 的两个开放端 ):               # 两种挡法都要赢
                undo; return m
        undo
    return None

function safe_vct(board, attacker, budget):                  # 独立预算 + 迭代加深 + 超时恢复
    saved = snapshot(board)
    try:    for d in 1..14:                                  # 先浅后深，浅层杀法先出结果
                move = vcf_search(d) within 40% budget  or  vct_search(d) within budget
                if move: return move
    except TimeUp: restore(board, saved)
    return None
```

**VCF 的一个真实 bug**：最初只在"单一完成点、被迫挡"的分支里检查防守方是否已有更快胜法，漏掉了"两个完成点、判活四必胜"的分支。防守方被逼着挡的格子有时会顺带凑出自己的获胜点，若不在**每一步**重新检查，就会把"防守方无视活四、直接取胜"误判为攻方必胜。修复后用真实局面重验。

### 3.4 加强的安全网与时间管理

v2.0 的 `_forced_move` 变为五条（1、2 同 2.4）：

1. 自己一步能赢 → 走；
2. 对手一步能赢 → 挡；
3. 自己有 VCT → 直接执行整条链的第一步；
4. 对手在某格落子会形成活四 → 占据，除非自己能先做出活四（即 2.4 的第 3 条）；
5. 对手有 VCT → 占据其链条第一步。


```
function get_move(board, last_move, time_limit):
    deadline = now() + time_limit - 0.15
    budget   = min(0.6 * time_limit, 3.0)                   # 威胁搜索总预算
    forced = forced_move(board, budget)                     # 先过安全网
    if forced: return forced
    return iterative_deepening_minimax(board)               # 2.1 节，带置换表/历史启发

function forced_move(board, budget):
    if win_cells(me):  return any of them                                   # 规则 1
    if win_cells(opp): return best_of(win_cells(opp))                       # 规则 2
    if m = safe_vct(board, me,  0.4 * budget): return m                     # 规则 3
    if open_four_cells(opp) and not can_make_open_four(me):
        return best_of(open_four_cells(opp))                                # 规则 4
    if m = safe_vct(board, opp, 0.6 * budget) and not can_make_open_four(me):
        return m                                                            # 规则 5
    return None
```

在 1~5 秒时限的真实对局中，又暴露并修复了几个**只有时间紧张时才出现**的问题：

| 问题 | 现象与修复 |
|---|---|
| 威胁搜索在深度 14 一次 DFS 超时 | 安全网漏掉本可发现的叉。改为**迭代加深的威胁搜索**（`_deepen`，深度 1…14），浅层链条先出结果。 |
| 超时后状态被破坏 | `_TimeUp` 从递归深处抛出，棋盘/棋子集合/候选集合/哈希停在中间状态，后面的规则在被污染的状态上继续跑。改为每次搜索前 `_snapshot`、超时后 `_restore`。 |
| 共用一个截止时间，对手 VCT 被饿死 | 自己的 VCT 先把预算耗光，对手的 VCT 没机会运行（1 秒时限最明显）。改为各自独立预算（总预算 `min(0.6·time_limit, 3.0)`，自己 40%、对手 60%），每个 VCT 内部先跑 VCF（占 40%）再跑 VCT。 |
| VCT 太慢（单次 0.6~0.8 秒） | 四连检测原来要逐方向扫描。改为基于窗口的 `_completions_through`（只检查经过落子点、含该点的 K 长窗口里"差一子"的格），并与原实现在约 6300 个局面上逐一对拍，**0 处不一致**。 |

### 3.5 对历史失利的复盘验证

把 2.7.2 的三局在离失利约 20 步处冻结为历史局面，黑棋按原谱继续，白棋换成当前最终版 v2.0 实时决策（5 秒），看结局是否改变。v2.0应对了所有问题。

### 3.6 实验

以下 3.6.1~3.6.4 作业要求的实验都是用**最终版 v2.0**时限均为 1.0 秒（除非注明）

#### 3.6.1 对 random_ai 的胜率与思考时间

每个配置 20 局（交换先后手各 10 局）。

| 配置 | 时限 | 战绩 | 平均对局长度 | 平均每步思考 | 单步最长 |
|---|---|---|---|---|---|
| 9×9, K=5 | 1s | 20W 0D 0L | 12.2 手 | 500 ms | 851 ms |
| 9×9, K=4 | 1s | 20W 0D 0L | 8.0 手 | 92 ms | 850 ms |
| 15×15, K=5 | 1s | 20W 0D 0L | 12.4 手 | 518 ms | 850 ms |
| 13×13, K=6 | 1s | 20W 0D 0L | 12.2 手 | 511 ms | 850 ms |
| 15×15, K=5（默认） | 5s | 20W 0D 0L | 12.5 手 | 2685 ms | 4851 ms |

四种 (N,K) 组合、两种时限下全部 100% 胜率，先后手各 10 胜；最长单步用时始终低于时限（850ms/1s，4851ms/5s），不会超时。K 越小越快结束（K=4 平均 8 手、92 ms/步：VCT 很快找到杀着直接走子）。与 2.6 节对照：v1.0 在 9×9, K=5 上为 20W、11.7 手、641 ms，说明最终版速度更快、胜率不变。

#### 3.6.2 自我对战

最终版对自己，每个开局下一盘（2 步随机开局后黑棋先走），统计先后手胜负：

| 配置 | 局数 | 黑胜 / 白胜 / 和 | 平均手数（最短~最长） | 平均每步思考（黑 / 白） |
|---|---|---|---|---|
| 9×9, K=5 | 20 | 11 / 5 / 4 | 34.0（17~81） | 462 / 443 ms |
| 15×15, K=5 | 16 | 13 / 3 / 0 | 26.2（19~33） | 461 / 356 ms |
| 9×9, K=4 | 12 | 11 / 1 / 0 | 9.4（9~12） | 79 / 57 ms |

先手（黑）有明显优势，棋盘越大、K 越小越明显（K=4 几乎是先手必胜）；这符合五子棋类游戏先手占优的已知规律。只有 9×9, K=5 出现和棋（4 局，下满 81 格），说明小棋盘 + K=5 时防守方容易守住。（早期 v1.0 在 9×9, K=5 上 16 局为 5:7:4，这里黑棋更占优，可能是最终版的威胁搜索让先手更容易杀出）

#### 3.6.3 不同 (N, K) 配置下的表现

综合 3.6.1/3.6.2 的数据：

- **棋盘从 9×9 放大到 15×15**（K=5）：对 `random_ai` 的用时与手数几乎不变（500 → 518 ms），自我对战的先手优势变大（11:5 → 13:3）、和棋消失。候选着法限制在已有棋子附近，计算量取决于局面复杂度而非总格数。
- **K 从 5 降到 4**（9×9）：对局长度缩短（12.2 → 8.0 手），思考时间降到约 1/5，自我对战几乎变成先手必胜。K 越小棋型越容易触发，节奏越快。
- **K 从 5 增到 6**（13×13）：对 `random_ai` 依然 100% 胜率，说明 AI 对各种 K 的自适应都生效。

#### 3.6.4 搜索深度对比

最终版（`max_depth_cap=8`）对人为限制到 `max_depth_cap=2` 的弱化版（其余完全相同，安全网与 VCT 仍然开启），同一开局互换颜色各一局：

| 配置 | 局数 | 深 胜 / 浅 胜 / 和 | 平均手数 |
|---|---|---|---|
| 9×9, K=5 | 20 | 6 / 2 / 12 | 59.4 |
| 15×15, K=5 | 16 | 9 / 7 / 0 | 30.4 |

深搜版略占优（9×9：6:2；15×15：9:7），但优势远谈不上压倒性，9×9 上大多数对局和棋。原因同 2.4 节：安全网与 VCT **不依赖搜索深度**，浅搜版也有同样的战术底线，深度差异只影响安全网管不到的布局阶段；9×9 空间小，容易互守到下满。**强制规则的存在使棋力对搜索深度不敏感**。（v1.0 时代同样的对比为 3:3:6，趋势相同。）

#### 3.6.5 评估权重自动调参（负结果）

把 `SHAPE_TABLE`/`SHAPE_DEFAULT`/`FORK_*` 做成类属性，用爬山法每轮对某个标量做小幅扰动，与当前最优权重打 8 局小赛（9×9，K=5，0.4s，2 步随机开局），净胜更多就接受，共 24 轮，最后用 16 局验证。用最终版代码重跑（早期版本上也做过一次，结论相同）：

| 指标 | 早期版本 | 最终版 |
|---|---|---|
| 24 轮中被接受 | 10 轮 | 9 轮 |
| 总耗时 | 871.6 秒 | 1617.3 秒 |
| 最终验证（调优后 vs 原始，16 局） | 5 胜 / 8 负 / 3 平 | 3 胜 / 6 负 / 7 平 |

两次都**调优失败**：每轮只用 8 局判断优劣，单局的随机开局/时序噪声就足以让并不更好的候选连续"看起来更优"（最终版 24 轮里 9 次被接受），相当于在噪声上做梯度上升；独立复验时"优化"后的权重反而更差。**因此未写回 `gomoku_ai.py`，保持原始手工权重。** 若要做可靠，需要大幅增加每轮局数（或 SPRT 序贯检验）、多次重复只接受稳定复现的改进、并用更大棋盘做最终验证，超出本次作业的时间预算。

#### 3.6.6 新旧版在不同 (N, K) 下对战

最终版 v2.0 对"旧版"（子类关闭 VCF/VCT，近似 v1.0：只保留 2.4 节三条规则，仍带置换表）。每个配置先随机取 2 步开局（中心 5×5 区域内），**同一开局互换颜色各下一次**，随机种子固定。表中"新胜 / 旧胜 / 和"。

| 配置 | 时限 | 对局数 | 新 / 旧 / 和 | 平均手数 | 平均每步用时（新 / 旧） |
|---|---|---|---|---|---|
| 7×7, K=4 | 1s | 16 | 8 / 8 / 0 | 9.8 | 42 / 288 ms |
| 9×9, K=4 | 1s | 16 | 8 / 8 / 0 | 9.4 | 47 / 312 ms |
| 9×9, K=5 | 1s | 16 | 6 / 9 / 1 | 25.7 | 408 / 587 ms |
| 13×13, K=5 | 1s | 16 | 3 / 13 / 0 | 20.1 | 416 / 607 ms |
| 15×15, K=5 | 1s | 16 | 10 / 6 / 0 | 23.1 | 437 / 489 ms |
| 9×9, K=5 | 5s | 24 | 9 / 8 / 7 | 41.7 | 1935 / 2856 ms |
| 13×13, K=5 | 5s | 24 | 13 / 10 / 1 | 39.7 | 1833 / 3198 ms |
| 15×15, K=5 | 5s | 16 | 7 / 9 / 0 | 27.9 | 1541 / 3351 ms |

（15×15, K=6 的第一局就拖到下满 225 手和棋，约 7 分钟，已放弃。）

观察与分析：

- **K=4 的小棋盘没有区分度**：每个开局互换颜色后恰好 8:8，对局只有约 9~10 手——先手方总能赢，等于比的是"谁先手"，不是棋力。
- **1 秒时限下新版并不占优**，13×13 上 3:13 甚至明显落后；15×15 上 10:6 则领先，不同配置差异很大。看了 13×13 的一局：白（新版）输在第 15 手，终局前黑棋已同时形成两个活三，此时无解，问题出在更早的布局着法，而不是最后一步。**推测**原因是 1 秒时安全网（威胁搜索）占掉约 0.33~0.45 秒，常规 minimax 只剩很短时间（4.2 节已提到的取舍），但没有做针对性的消融实验去证实。
- **5 秒时限下新版不再明显落后，但也谈不上更强**：9×9 为 9:8:7，13×13 为 13:10:1，15×15 为 7:9，都在噪声范围内（5 秒各配置 16~24 局，其中 9×9/13×13 合并了两批不同随机开局的结果）。
- **新版平均每步更省时**：5 秒下新版约 1.5~1.9 秒，旧版约 2.9~3.4 秒；1 秒下的 K=4 小棋盘上新版只要 42~47ms（VCT 很快找到杀着直接走子）。
- 总体看，**VCT 的收益在对人类的真实对局里更明显**（3.5 节），在与同样带安全网的旧版的对拍里并不显著：两个都有硬规则托底的 AI 之间，差异很难在小样本里显现。

#### 3.6.7 裁判程序合规性测试

用课程提供的 `arena.py` 让最终版 `gomoku_ai.py` 对 `random_ai.py`，每个配置 2 局（交换先后手）：

| 配置 | 时限 | 结果 |
|---|---|---|
| 15×15, K=5（默认） | 5s | 2 胜 |
| 5×5, K=3 | 1s | 2 胜 |
| 5×5, K=5 | 1s | 2 胜 |
| 9×9, K=4 | 1s | 2 胜 |
| 12×12, K=7 | 1s | 2 胜 |
| 15×15, K=3 | 1s | 2 胜 |
| 15×15, K=15 | 1s | 1 平 + 1 平（棋盘下满，随机对手没有被逼到连不成线，K=N 时本就几乎不可能连成） |

边界配置（最小棋盘、K=3、K=N）下没有超时、异常或非法落子，协议合规。

#### 3.6.8 人类对战新旧两版AI实验（15x15, 5连）

**v1.0**
-稍微铺垫一点的双三策略可以稳胜1.0版本，因此产出了很多例子用于纠错

**V2.0**
-虽然在新旧对战中v2.0没有表现出明显优势，但是对战人类时显著提升了创造机会和扼杀机会的能力。对局人类压迫感更强。
-在与v2.0的对战中多以和棋结束，无法从人工角度提出更好的提升角度了
-推测ai对拍没有明显提升的原因是ai之间的防守能力很强

## 4. 讨论与反思

### 4.1 遇到的困难

- **只有真实对局才暴露问题**：静态审查、对 `random_ai` 的 100% 胜率都没发现 2.7 与 3.4 的问题，都是靠与人类对局复盘定位的。
- **时间管理**：同一份逻辑在 5 秒和 1 秒下表现差别很大。威胁搜索（安全网）与常规 minimax 要分享同一个时限，分配不当会让一方被饿死或让状态被破坏（3.4 节的三个问题）。
- **验证复杂搜索本身也会出错**：VCF 的漏检与独立验证脚本自己的 bug（3.3 节）说明，"两边不一致"时两边都要查。

### 4.2 现存局限

- **1 秒时限下棋力偏弱**：此时安全网会占用约 0.33~0.45 秒（预算 ≈ 0.85 秒），常规 minimax 只剩下很短时间，通常只到深度 3~4。这是一个已量化但未解决的取舍：把时间更多给安全网能保住不输给强制杀棋，但损失布局质量。5 秒时限下问题不明显。3.6.6 的新旧对拍与此一致：1 秒下新版在 13×13 上 3:13 落后于旧版，5 秒下追平（13:10）。
- **布局阶段的预判缺失**：VCT 只处理"对手已经在走冲四/活三"之后的强杀，对手还在悄悄布局时没有办法（刚加 VCT 时第一局即因此输掉，最终版虽然复盘反超，但不是靠系统性的布局预判），评估函数仍是"逐线独立打分 + 少量叉加分"的静态启发式。
- **评估权重是手工设定**：没有系统验证是否局部最优，自动调参尝试失败（3.6.5）。
- **置换表没有大小上限与淘汰策略**，超长对局可能占用较多内存。
- **实验样本偏小**：除对 `random_ai` 的 20 局外，多数对拍只有 8~20 局，只能说明趋势，不能下统计结论。

### 4.3 若继续改进

- **改善布局阶段**：不是继续放宽 VCT 的候选范围（分支因子会失控），而是在评估函数/候选排序层面提高"能同时发展多个方向、有望汇聚成活三"的着法的权重，让常规搜索更早注意多线联系。
- **更好的时间分配**：按局面复杂度动态分配安全网与常规搜索的预算，缓解 1 秒下偏弱的问题。
- **可靠的自动调参**：大幅增加每轮对局数，或用序贯检验，多次重复只接受稳定复现的改进。
- **MCTS/UCT**：作为与 minimax + VCT 的对比实验，在评估函数不精确的大棋盘/大 K 值场景下可能更稳健，也可能天然更擅长发现布局阶段的多线联系。
- **置换表淘汰策略**与**通用的开局启发**（如避免过早在边角落子，仍非查表式固定应答）。

## 5. 参考资料

本项目没有拷贝任何外部代码，下面是实现中用到的思想的来源，均按课程讲义/教材的伪代码或论文思路自行实现：

- 课程第 4 章讲义与教材 Russell & Norvig, *Artificial Intelligence: A Modern Approach*：MiniMax、Alpha-Beta 剪枝、迭代加深、评估函数、深度截断。
- A. L. Zobrist, "A new hashing method with application to game playing", 1970：Zobrist 哈希（3.1 节置换表）。
- J. Schaeffer, "The history heuristic and alpha-beta search enhancements in practice", 1989：历史启发（3.2 节）。
- L. V. Allis, H. J. van den Herik, M. P. H. Huntjens, "Go-Moku and Threat-Space Search", 1993：威胁空间搜索，VCF/VCT 的思想来源（3.3 节）。

## 6. AI 使用声明

本项目的代码实现、调试与本报告写作过程中使用了 AI 编程助手（Claude Code）协助编码、复盘对局日志与撰写文档；所有算法设计决策、bug 定位与修复方案均经过人工核对确认。

## 附录：2.7.2 节三次失利的完整对局记录

以下是 2.7.2 节分析的三局真实人机对局（GUI 模式，15×15，K=5，AI 每步时限 5 秒，人类执黑先手，均获胜），落子记录格式为 `(row, col)`。

### 附录 A：第一局（`(2,6)` / `(11,10)`）

```
You -> (7, 7)                    basic-alphabeta -> (5, 7)   4.85s
You -> (5, 8)                    basic-alphabeta -> (6, 6)   4.85s
You -> (7, 5)                    basic-alphabeta -> (7, 6)   4.85s
You -> (8, 6)                    basic-alphabeta -> (6, 5)   4.85s
You -> (6, 4)                    basic-alphabeta -> (5, 3)   0.00s
You -> (5, 4)                    basic-alphabeta -> (6, 8)   4.85s
You -> (6, 9)                    basic-alphabeta -> (7, 9)   4.85s
You -> (4, 6)                    basic-alphabeta -> (8, 10)  4.85s
You -> (9, 11)                   basic-alphabeta -> (7, 10)  4.85s
You -> (7, 11)                   basic-alphabeta -> (6, 10)  4.85s
You -> (5, 10)                   basic-alphabeta -> (9, 7)   4.85s
You -> (8, 8)                    basic-alphabeta -> (8, 9)   4.85s
You -> (9, 8)                    basic-alphabeta -> (9, 10)  4.85s
You -> (10, 10)                  basic-alphabeta -> (7, 8)   4.85s
You -> (10, 11)                  basic-alphabeta -> (8, 11)  0.00s
You -> (8, 12)                   basic-alphabeta -> (11, 9)  0.00s
You -> (7, 13)                   basic-alphabeta -> (6, 14)  0.00s
You -> (10, 9)                   basic-alphabeta -> (10, 8)  0.00s
You -> (13, 11)                  basic-alphabeta -> (5, 6)   4.85s
You -> (6, 7)                    basic-alphabeta -> (7, 4)   4.85s
You -> (4, 7)                    basic-alphabeta -> (6, 3)   4.85s
You -> (8, 3)                    basic-alphabeta -> (8, 5)   4.85s
You -> (9, 6)                    basic-alphabeta -> (5, 2)   4.85s
You -> (4, 1)                    basic-alphabeta -> (4, 3)   4.85s
You -> (3, 3)                    basic-alphabeta -> (3, 4)   4.85s
You -> (2, 5)                    basic-alphabeta -> (3, 6)   0.00s
You -> (3, 7)                    basic-alphabeta -> (5, 5)   0.00s
You -> (4, 8)                    basic-alphabeta -> (4, 5)   0.00s
You -> (4, 9)                    basic-alphabeta -> (4, 10)  0.00s
You -> (3, 10)                   basic-alphabeta -> (2, 11)  0.00s
You -> (6, 11)                   basic-alphabeta -> (7, 12)  0.00s
You -> (12, 11)                  basic-alphabeta -> (11, 11) 0.00s
You -> (2, 7)                    basic-alphabeta -> (3, 8)   0.00s
You -> (1, 7)                    basic-alphabeta -> (0, 7)   0.00s
You -> (2, 8)                    basic-alphabeta -> (11, 10) 0.00s
You -> (2, 6)                    basic-alphabeta -> (2, 4)   0.00s
You -> (2, 9)   [黑胜，横向五连 (2,5)-(2,9)]
```

终局棋盘（73 手）：

```
     0  1  2  3  4  5  6  7  8  9 10 11 12 13 14
  0  .  .  .  .  .  .  .  O  .  .  .  .  .  .  .
  1  .  .  .  .  .  .  .  X  .  .  .  .  .  .  .
  2  .  .  .  .  O  X  X  X  X  X  .  O  .  .  .
  3  .  .  .  X  O  .  O  X  O  .  X  .  .  .  .
  4  .  X  .  O  .  O  X  X  X  X  O  .  .  .  .
  5  .  .  O  O  X  O  O  O  X  .  X  .  .  .  .
  6  .  .  .  O  X  O  O  X  O  X  O  X  .  .  O
  7  .  .  .  .  O  X  O  X  O  O  O  X  O  X  .
  8  .  .  .  X  .  O  X  .  X  O  O  O  X  .  .
  9  .  .  .  .  .  .  X  O  X  .  O  X  .  .  .
 10  .  .  .  .  .  .  .  .  O  X  X  X  .  .  .
 11  .  .  .  .  .  .  .  .  .  O  O  O  .  .  .
 12  .  .  .  .  .  .  .  .  .  .  .  X  .  .  .
 13  .  .  .  .  .  .  .  .  .  .  .  X  .  .  .
 14  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .
```

### 附录 B：第二局（`(12,10)` / `(11,7)` / `(11,11)`）

```
You -> (7, 7)                    basic-alphabeta -> (5, 7)   4.85s
You -> (6, 8)                    basic-alphabeta -> (5, 9)   4.85s
You -> (5, 10)                   basic-alphabeta -> (6, 10)  4.85s
You -> (4, 8)                    basic-alphabeta -> (5, 8)   4.85s
You -> (5, 5)                    basic-alphabeta -> (7, 9)   4.85s
You -> (6, 9)                    basic-alphabeta -> (8, 8)   4.85s
You -> (5, 11)                   basic-alphabeta -> (9, 7)   4.85s
You -> (10, 6)                   basic-alphabeta -> (8, 9)   4.85s
You -> (8, 11)                   basic-alphabeta -> (7, 8)   4.85s
You -> (9, 10)                   basic-alphabeta -> (8, 6)   4.85s
You -> (8, 7)                    basic-alphabeta -> (10, 8)  4.85s
You -> (11, 9)                   basic-alphabeta -> (6, 4)   4.85s
You -> (7, 5)                    basic-alphabeta -> (9, 8)   4.85s
You -> (11, 8)                   basic-alphabeta -> (10, 9)  0.00s
You -> (10, 10)                  basic-alphabeta -> (7, 10)  4.85s
You -> (6, 11)                   basic-alphabeta -> (7, 11)  0.00s
You -> (7, 12)                   basic-alphabeta -> (4, 9)   0.00s
You -> (8, 13)                   basic-alphabeta -> (9, 14)  0.00s
You -> (6, 13)                   basic-alphabeta -> (5, 14)  0.00s
You -> (11, 10)                  basic-alphabeta -> (11, 7)  0.00s
You -> (12, 10)                  basic-alphabeta -> (8, 10)  0.00s
You -> (13, 10)   [黑胜，纵向五连 (9,10)-(13,10)]
```

终局棋盘（43 手）：

```
     0  1  2  3  4  5  6  7  8  9 10 11 12 13 14
  0  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .
  1  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .
  2  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .
  3  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .
  4  .  .  .  .  .  .  .  .  X  O  .  .  .  .  .
  5  .  .  .  .  .  X  .  O  O  O  X  X  .  .  O
  6  .  .  .  .  O  .  .  .  X  X  O  X  .  X  .
  7  .  .  .  .  .  X  .  X  O  O  O  O  X  .  .
  8  .  .  .  .  .  .  O  X  O  O  O  X  .  X  .
  9  .  .  .  .  .  .  .  O  O  .  X  .  .  .  O
 10  .  .  .  .  .  .  X  .  O  O  X  .  .  .  .
 11  .  .  .  .  .  .  .  O  X  X  X  .  .  .  .
 12  .  .  .  .  .  .  .  .  .  .  X  .  .  .  .
 13  .  .  .  .  .  .  .  .  .  .  X  .  .  .  .
 14  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .
```

### 附录 C：第三局（`(5,10)` / `(4,12)`）

```
You -> (7, 7)                    basic-alphabeta -> (5, 7)   4.85s
You -> (7, 5)                    basic-alphabeta -> (6, 8)   4.85s
You -> (7, 9)                    basic-alphabeta -> (5, 8)   4.85s
You -> (7, 8)                    basic-alphabeta -> (7, 6)   0.00s
You -> (7, 10)                   basic-alphabeta -> (7, 11)  0.00s
You -> (5, 9)                    basic-alphabeta -> (6, 7)   4.85s
You -> (4, 9)                    basic-alphabeta -> (6, 9)   0.00s
You -> (6, 6)                    basic-alphabeta -> (6, 11)  4.85s
You -> (6, 10)                   basic-alphabeta -> (5, 11)  4.85s
You -> (4, 11)                   basic-alphabeta -> (8, 5)   4.85s
You -> (9, 4)                    basic-alphabeta -> (8, 10)  4.85s
You -> (9, 11)                   basic-alphabeta -> (9, 9)   4.85s
You -> (6, 12)                   basic-alphabeta -> (4, 7)   4.85s
You -> (2, 7)                    basic-alphabeta -> (10, 8)  4.85s
You -> (11, 7)                   basic-alphabeta -> (3, 8)   4.85s
You -> (2, 9)                    basic-alphabeta -> (3, 6)   4.85s
You -> (2, 5)                    basic-alphabeta -> (2, 8)   4.85s
You -> (4, 8)                    basic-alphabeta -> (3, 7)   4.85s
You -> (3, 9)                    basic-alphabeta -> (1, 9)   0.00s
You -> (4, 6)                    basic-alphabeta -> (9, 8)   4.85s
You -> (3, 10)                   basic-alphabeta -> (1, 8)   0.00s
You -> (4, 10)                   basic-alphabeta -> (4, 12)  0.00s
You -> (5, 10)   [黑胜，纵向五连 (3,10)-(7,10)，补齐间断棋型]
```

终局棋盘（45 手）：

```
     0  1  2  3  4  5  6  7  8  9 10 11 12 13 14
  0  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .
  1  .  .  .  .  .  .  .  .  O  O  .  .  .  .  .
  2  .  .  .  .  .  X  .  X  O  X  .  .  .  .  .
  3  .  .  .  .  .  .  O  O  O  X  X  .  .  .  .
  4  .  .  .  .  .  .  X  O  X  X  X  X  O  .  .
  5  .  .  .  .  .  .  .  O  O  X  X  O  .  .  .
  6  .  .  .  .  .  .  X  O  O  O  X  O  X  .  .
  7  .  .  .  .  .  X  O  X  X  X  X  O  .  .  .
  8  .  .  .  .  .  O  .  .  .  .  O  .  .  .  .
  9  .  .  .  .  X  .  .  .  O  O  .  X  .  .  .
 10  .  .  .  .  .  .  .  .  O  .  .  .  .  .  .
 11  .  .  .  .  .  .  .  X  .  .  .  .  .  .  .
 12  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .
 13  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .
 14  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .
```

三局记录均已用 `gomoku_game.py` 重放校验（全程合法落子、终局判定与上文描述一致），也是 3.5 节复盘验证所使用的原始数据。
