# 源码与实验复现

[返回项目](../README.md) · [数据准备](../data.md) · [报告](../report.md) · [统计复核](../results/README.md)

## 从请求到切片

[prepare_demo.py](scout-lab/prepare_demo.py) 是课程版入口。它检查输入和随附资源，首次运行时生成配准缓存，随后启动只监听本机的服务。浏览器端和 Python 服务共用同一份协议与图谱资源，移动目录时请保留层级。

| 环节 | 主要实现 | 输出给下一步的内容 |
| --- | --- | --- |
| 本地语义 | [切面分类](atlas-agent/intent.js)、[语言入口](scout-lab/scan_agent/web/language.js)、[方向推荐](scout-lab/scan_agent/web/recommend.js) | 目标、侧别、方向和显式约束。需要暂停或补充时返回提示。 |
| 可选在线解析与协议选择 | [在线解析](scout-lab/scan_agent/openai_intent.py)、[检索与规则](scout-lab/scan_agent/protocols.py)、[18 条记录](scout-lab/scan_agent/protocols.json) | 结构化意图、可选定位基线、采用的协议及出处 |
| 图谱规划 | [图谱几何](atlas-agent/planner.js)、[间接定位](scout-lab/scan_agent/indirect.py)、[定位基线](scout-lab/scan_agent/web/protocol-plan.js) | MNI 坐标下的中心、法向、覆盖范围和推荐层 |
| 模拟采集 | [服务](scout-lab/scan_agent/app.py)、[会话](scout-lab/scan_agent/scanner.py)、[成像模拟](scout-lab/simulate.py) | 保持同一受试者和同一随机头位，按扫描原点生成三张定位像及其空间几何 |
| 配准 B | [网络推理](scout-lab/abc_eval/portable.py)、[配准优化](scout-lab/abc_eval/engine.py)、[多尺度模板](scout-lab/abc_eval/pyramid.py) | 对比度、图谱到扫描空间的刚体变换和复核信息 |
| 规划 C 与正式模拟 | [目标搜索](scout-lab/targeting/regions.py)、[流程与导出](scout-lab/scan_agent/web/workflow.js) | 根据三张定位像调整层组。证据不足时保留迁移位置。模拟器再用完整体数据重采样并导出层组。 |

离线语音、图谱和图标的来源见 [CREDITS](atlas-agent/CREDITS.md)。GUI 推理用 [NumPy 权重](scout-lab/abc_eval/models/cnn/portable.npz) 和三种聚合外观模板。无需另行下载 CNN 权重，也无需提供测试标志点。

## 报告结果的来源

[verify_final_results.py](verify_final_results.py) 是提交版的统一统计入口。验证过程只读，加入 `--write` 可重建结果总表，详见 [结果说明](../results/README.md)。下表是研究代码索引。重新采集预测、下载外部影像或重新分割的依赖与复核统计不同。

| 正文 | 代码与材料 |
| --- | --- |
| 4.1 语义 | [分组题库](scout-lab/proposal_eval/data/prompts.csv)、[在线语义对照](scout-lab/sol_eval/)、[逐题复核材料](../results/evidence/questions.csv) |
| 4.2 协议及实采层面 | [双语任务](scout-lab/protocol_eval/tasks.tsv)、[协议实验](scout-lab/protocol_eval/)、[影像与人工标注处理](scout-lab/targeting/) |
| 4.3 配准 | [样本划分](scout-lab/abc_eval/cohorts.py)、[摆位模拟](scout-lab/abc_eval/motion.py)、[三种配准](scout-lab/abc_eval/register.py)、[重复性](scout-lab/abc_eval/consistency.py) |
| 4.4 选层 | [三种规划](scout-lab/abc_eval/plan_agent.py)、[预测](scout-lab/abc_eval/plan_runner.py)、[评分](scout-lab/abc_eval/plan_scores.py) |
| 4.5 跨人构图 | [NFBS](scout-lab/acquired_eval/)、[IXI](scout-lab/ixi_fov/)、[位置与几何](scout-lab/position_eval/)、[评分点](../results/evidence/points.csv) |
| 4.6 论文回放 | [研究问题与图窗](scout-lab/paper_eval/studies.py)、[匹配与评分](scout-lab/paper_eval/score.py) |
| 5.1 失败案例 | [回放代码](scout-lab/transfer_audit/)、[原始结果与回放](../results/evidence/replay.csv) |

`scout-lab/` 保留数据获取、训练、评估与实验工具代码。`slice-planning/` 保留较早的切面几何演示。`src/results/` 保存前期统计和绘图脚本，其中部分依赖开发时的中间表、原始数据或历史目录。`project/results/` 存放报告最终采用的结果。历史实验程序带有冻结检查，缺少完整输入时不应把旧程序的输出当成本次复核结果。

## 可选的离线测试

以下命令使用[项目首页](../README.md)创建的 `$py`。另需 Node.js，测试时使用 v24.24.0。这组测试不使用真实 API 凭据。

```powershell
Push-Location .\src\scout-lab
try {
    node scan_agent/tests/meaning.cjs
    & $py -B -m unittest scan_agent.tests.test_protocols scan_agent.tests.test_indirect scan_agent.tests.test_openai
} finally {
    Pop-Location
}
```

若 58 份影像已按 [数据说明](../data.md) 放入 `src/scout-lab/abc_eval/data/`，可先在 `src/scout-lab/` 运行 `& $py -B prepare_demo.py --source-root . --check`，再运行 `& $py -B -m scan_agent.tests.smoke --all`。后者检查各样本的扫描流程和输出契约，不测语义准确率。开发环境一次完整检查约 315 秒。

## 可选的配准网络重训

**先重建三片和标签。** 本步骤仅在已取得开发影像时需要。输入为训练和验证的 266 份影像，以及[开发集参考变换](scout-lab/abc_eval/manifests/training_references.json)。参考变换来自原实验的全脑对齐或人工标志处理。保留这些开发集变换可在不重跑参考配准的情况下，复现原始训练监督。测试影像和测试标志点不进入训练。

在 `project/` 执行以下命令。`$data` 指向按[数据说明](../data.md)准备好的目录。如果影像已在源码下就位，可直接使用示例的相对路径。`$run` 必须是尚不存在的本地目录，包含训练张量，请勿提交。

```powershell
$data = (Resolve-Path .\src\scout-lab).Path
$run = Join-Path (Get-Location).Path 'local-training'
& $py -B .\src\scout-lab\rebuild_training.py --source-root $data
& $py -B .\src\scout-lab\rebuild_training.py --source-root $data --output $run --workers 3
```

第一条 Python 命令检查 266 个影像指纹和受试者划分。第二条先按原随机种子生成三片和位姿标签，再调用 [build.py](scout-lab/abc_eval/build.py) 的打包逻辑。每组数据有三张 161 × 161 的定位像。成功时会显示 `All four training-array hashes match`。本机三进程重建约 137 秒，产出 7,344 组训练和 186 组验证样本。磁盘需预留生成中间文件的空间。跨平台或依赖版本差异可能导致逐字节检查失败。

**再训练网络。** 新目录只包含训练用程序、聚合元数据和四个训练或验证数组。它与冻结的 GUI 模型隔离。原训练环境为 Python 3.11、PyTorch 2.2.1 和 CUDA。下面给出独立环境的命令。若没有可用的 CUDA，脚本自动使用 CPU，耗时会增加。

```powershell
Push-Location $run
try {
    py -3.11 -m venv .train-env
    $train = (Resolve-Path .\.train-env\Scripts\python.exe).Path
    & $train -m pip install "numpy==1.26.4" "torch==2.2.1"
    & $train -B -m abc_eval.train --seed 1332 --epochs 36 --batch 24
} finally {
    Pop-Location
}
```

[训练脚本](scout-lab/abc_eval/train.py) 采用 AdamW，以验证集的受试者平均误差选择权重。输出在 `local-training/abc_eval/models/cnn/`，包括 `model.pt`、`portable.npz`、`history.json` 和 `cnn.json`。原始 [36 轮记录](scout-lab/abc_eval/models/cnn/history.json) 耗时约 411 秒，选中第 32 轮。不同硬件和软件环境可能产生不同权重。上述流程只重训 CNN，沿用原实验的参考变换，不重新构建外观模板或执行整套论文实验。
