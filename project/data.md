# 基于自然语言的脑 MRI 自动扫描助手｜数据说明

本项目用公开的三维脑 MRI 模拟摆位、定位像和正式扫描。**提交包不含受试者原始影像**。以下命令均在 `src/scout-lab/` 下运行，数据路径也以此为基准。若按项目首页创建了虚拟环境，请在 PowerShell 中把下文命令开头的 `python` 换成 `& $py`。同级图谱程序位于 `src/atlas-agent/`。

## 按用途准备数据

| 用途 | 所需材料 |
| --- | --- |
| 查看报告或核对统计结果 | 直接使用 [结果总表](results/results.csv)、[计算依据](results/evidence/) 和 [图中比较](results/figures/comparisons.csv)。从已保存的预测或测量值复算统计量，无需下载影像或调用在线模型。 |
| 离线演示 | 按 [README](README.md) 使用 `python prepare_demo.py --atlas-demo`，以随包 MNI 模板模拟受试者。该演示只检查流程，不计入报告主测。也可通过 `--image` 指定一份有权使用的三维 T1 加权 NIfTI，单位为 mm，物理原点应位于脑中心附近。 |
| 恢复原演示样本池 | 从下表的 IXI、Leipzig 获取 36 和 22 份 T1 加权像。按 `scan_agent/inputs.json` 的 `location` 放置，逐文件核对 `sha256`。已有原开发树时可使用 `--source-root`。 |
| 从影像重跑实验或重训 | 按实验下载相应队列和参考标注。完整重跑还需生成中间配准、分割和模拟结果。原开发机的缓存、训练环境和在线服务凭据未打包。 |

## 配准与模拟扫描

按受试者划分，保留来源 NIfTI 的体素间距、方向与仿射矩阵。重摆位时，各轴平移幅度小于 10 mm，总旋转角小于 10°。模拟器在扫描坐标原点取三张正交定位像。配准 B 只接收定位像及其几何信息。原始体数据还用于生成正式切片和全脑配准 C 的参考结果。

| 划分 | 受试者 | 影像及模拟次数 |
| --- | --- | --- |
| 训练 | 92 人，IXI 57、UCLA 23、SNSX 12 | 92 份 T1、56 份 T2、56 份 PD，各 36 次，共 7,344 组 |
| 验证与轮次选择 | 26 人，IXI 18、UCLA 8 | 26 份 T1、18 份 T2、18 份 PD，各 3 次，共 186 组 |
| 独立配准主测 | 58 人，IXI 36、Leipzig 22 | 58 份 T1、36 份 T2、36 份 PD，各 3 次，共 390 组 |

主测中的 7 T T1 加权像与定量 T1 图分开记录。清单中另有 22 份 `T1map`，未计入上表。一次摆位对应一组三片，同一人的重复摆位不增加受试者数。

| 来源及许可 | 获取与放置 |
| --- | --- |
| [IXI，Imperial College London](https://brain-development.org/ixi-dataset/)，Guy’s、Hammersmith、IOP 三中心，EPSRC GR/S21533/02，[CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) | 按对比度下载 T1、T2、PD 的 tar 包。保留内部 `.nii.gz` 原始字节，按编号改名。开发用 T1 放 `generalize/data/T1/`，其余配准影像放 `abc_eval/data/ixi/{T1,T2,PD}/`。例如主测 `T1/IXI506.nii.gz`。 |
| [UCLA CNP，ds000030 v1.0.0](https://doi.org/10.18112/openneuro.ds000030.v1.0.0)，[Poldrack 等](https://doi.org/10.1038/sdata.2016.110)，CC0 | 取 `sub-编号/anat/` 下的 T1w，按 `generalize/selection_ucla.json` 映射至 `generalize/data/T1/ucla-编号.nii.gz`。 |
| [SNSX，Lau 等，ds004470 v1.0.1](https://doi.org/10.18112/openneuro.ds004470.v1.0.1)，影像 CC0 | 取 7 T T1w 和配套 AFIDs。运行 `python fetch_data.py`，输出至 `data/ds004470/`，例如 `sub-C001_T1w.nii.gz`、`sub-C001_afids.fcsv`。C001 至 C012 参与训练，余下 20 人用于评估。 |
| [Leipzig，ds001168 v1.0.1](https://doi.org/10.18112/openneuro.ds001168.v1.0.1)，[Gorgolewski 等](https://doi.org/10.1038/sdata.2014.54)，CC0 | 取 `ses-1/anat/` 下的 T1w。运行 `python -m abc_eval.leipzig --mod T1`，输出至 `abc_eval/data/ds001168/T1/LEI编号.nii.gz`，编号保留两位。 |

划分和影像指纹见 `abc_eval/manifests/subjects.json`、`images.json`。下载脚本依赖公开站点和对应版本的索引。若站点变更，按上表从原发布页取相应版本，并以清单核对。重新压缩 NIfTI 会改变文件哈希。

若希望用原主测 T1 数据运行演示，可按顺序执行以下命令。前两步会下载影像，最后一步会打印已校验的份数。完整样本池为 58/58，只有部分文件时也能运行。

```powershell
python -m abc_eval.ixi fetch --contrast T1 --split reg
python -m abc_eval.leipzig --mod T1
python prepare_demo.py --source-root . --check
```

若要补齐开发集和主测的其他对比度，可依次运行 `python -m generalize.collect ixi`、`python -m generalize.collect ucla`、`python fetch_data.py` 和 `python -m abc_eval.ixi fetch --contrast T2 PD`。开发集下载清单还含筛选前的候选，实际训练与验证以 `abc_eval/manifests/development.json` 为准。

用于[重建训练输入](src/README.md)的 [training_references.json](src/scout-lab/abc_eval/manifests/training_references.json) 仅含开发集 204 份训练影像和 62 份验证影像的来源路径、文件指纹、图谱到原始空间的刚性参考变换及模拟三片文件指纹。它不含体素或独立测试标签。训练参考变换用于生成监督目标，GUI 不读取此清单。

## 独立评分、跨人构图与失败案例

| 实验 | 数据与来源 | 本地准备 |
| --- | --- | --- |
| 实采冠状面核对 | [Chu 等，2025](https://doi.org/10.1038/s41597-025-04586-9)，[Figshare+ v1](https://doi.org/10.25452/figshare.plus.26075713.v1)，CC BY 4.0。20 人中排除曾用于示例的 10、12 号。 | `python -m targeting.extension_fetch predict` 获取 7 T T1w，保存到 `targeting/data/chu/`。评分时另取同编号 T2w 和左右海马人工标签，文件命名见 `targeting/extension_fetch.py` 的 `names`。 |
| 单次选层与重摆位 | [Chen 等，2023](https://doi.org/10.1038/s41597-023-02400-y)，[UNC 配对影像 v2](https://doi.org/10.6084/m9.figshare.23706033.v2)，CC0。10 人各有 3 T、7 T 两份影像，5 个目标各 3 次摆位，共 300 个场景。 | `python -m abc_eval.plan_fetch UNC --steps T1 mask` 将两次采集的去面部 T1w 和对应 `aseg` 自动分割写入 `abc_eval/data/UNC/`。 |
| 跨人构图 | [NFBS，Puccio 等，2016](https://pmc.ncbi.nlm.nih.gov/articles/PMC5080782/) 的 [125 人 T1w 与脑掩膜](https://preprocessed-connectomes-project.org/NFB_skullstripped/)。原库公开下载，尚未核实独立的影像再分发许可。 | `python -m proposal_eval.nfbs` 从发布方 S3 获取压缩包并拆到 `proposal_eval/local/nfbs/{t1,mask}/`。用质检掩膜计算脑外缘与全脑质心，用 SynthSeg 计算区域质心。 |
| 跨人构图补充 | IXI Guy’s 1.5 T 另取 40 人，与训练、验证及配准主测无受试者重合。SNSX 另用上述 20 人的 32 个解剖标志。 | IXI 依 `ixi_fov/protocol.json` 的编号，从 T1 包取原文件放入 `ixi_fov/local/images/IXI编号.nii.gz`。保留跨人分析的原始头位。 |
| 间接定位回顾与失败案例 | [LHSCPD，Abbass 等，ds004471 v1.0.1](https://doi.org/10.18112/openneuro.ds004471.v1.0.1)，影像 CC0。40 例术前增强 T1 与上述 SNSX 20 例用于回顾。 | `python -m external.fetch` 分别保存 `external/data/images/sub-149.nii.gz` 和 `external/data/reference/sub-149.fcsv` 等文件。报告图 9、10 取 sub-149 第 2 次摆位，另做的中心和模板调整未计入主测。 |

人工标志采用 [Taha 等，2023](https://doi.org/10.1038/s41597-023-02330-9) 的 [AFIDs 协议及标注](https://github.com/afids/afids-data) 与 [配套 MNI 坐标](https://github.com/afids/tpl-MNI152NLin6Asym)，按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 署名。训练样本的标志可用于位姿监督。测试样本的标志仅用于评分和绘制参考层，未提供给 Agent。全脑配准 C 和自动分割均为计算参考，不能等同于技师的扫描处方。

## 语义、知识库和论文回放

- 本地切面分类的 86 条自编短句位于 `../atlas-agent/intent.js`。合成语义题取 `proposal_eval/data/prompts.csv` 中 `part=test` 的 40 条。知识库比较使用 `protocol_eval/tasks.tsv`，含 24 个规划任务和 6 个暂停任务，各有中英文指令。这些文本不含真实问诊记录。
- `scan_agent/protocols.json` 保存 18 条整理后的记录，其中 10 条用于定位，8 条供查阅。来源包括[联影](https://eshare.shanghaitech.edu.cn/sbme/yxyx/%21upload/file/20220325140903_90536.pdf)、[西门子](https://academy.siemens-healthineers.com/_/zh-cn/brain-scanning-standard-protocol-zh/)、[中华医学会专家共识](https://cmab.yiigle.com/uploads/guide_html/MRI%E6%A3%80%E6%9F%A5%E6%8A%80%E6%9C%AF%E4%B8%93%E5%AE%B6%E5%85%B1%E8%AF%86.html)和研究论文。具体版本、网址和出处见文件中的 `sources` 与 `protocols`，原厂手册按发布方条款查阅，未随包分发。
- 论文回放的取句位置和图号见 `paper_eval/studies.py`。输入为英文原句及中文改述，图窗用于事后比较。复用上表 Chu 12 号、UNC 10 号两次采集、NFBS A00057965，另取以下三组材料。论文图窗按原作者及图号署名，裁剪、缩放和叠加用于比较。图窗与原扫描视野可能不同。

| 论文与图窗 | 数据来源、许可与取用文件 |
| --- | --- |
| [Saranathan 等，2021，图 1a](https://www.nature.com/articles/s41597-021-01062-y/figures/1) | [Zenodo 5044472](https://doi.org/10.5281/zenodo.5044472)，CC BY 4.0，从 `ctrl8.tgz` 取出 `WMnMPRAGE_bias_corr.nii.gz`，放到 `abc_eval/data/THA/THA08/`。 |
| [Mikhael 等，2019，图 5a](https://www.nature.com/articles/sdata20191/figures/5) | [Edinburgh NIH10](https://doi.org/10.7488/ds/2239)，CC BY 4.0，`abc_eval/data/ED/sub-005/anat/sub-005_T1w.nii.gz`。 |
| [Tullo 等，2018，图 3](https://www.nature.com/articles/sdata2018107/figures/3) | [CoBrALab 模板与分区](https://github.com/CoBrALab/atlases/tree/5b8f86e14e917739c6eb6a7ac84274badbb55e1e/5-atlas-subcortical)，[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)。运行 `python -m targeting.fetch_cobra` 获取模板，使用 `targeting/data/cobra/brain1_t1.mnc`。报告图 8 中的论文图按 CC BY 4.0 裁示轴位窗，另加投影框和比例尺。 |

## 图谱、权重及派生材料

- 标准脑采用 [TemplateFlow MNI152NLin6Asym](https://github.com/templateflow/tpl-MNI152NLin6Asym) 1 mm T1。随包 `data/atlas/` 提供模板 `T1w.nii.gz`、同网格脑掩膜 `brain.nii.gz` 及 [AFIDs 标准脑坐标](https://github.com/afids/tpl-MNI152NLin6Asym/blob/3fe7da44a7ce069a08ec4066723ef7e6b816583c/tpl-MNI152NLin6Asym_res-01_desc-groundtruth_afids.fcsv) `afids.fcsv`。模板和掩膜保留 Louis Collins、MNI、McGill University 的版权声明及 `data/atlas/LICENSE.txt`。标志按 CC BY 4.0 署名，三份文件的来源与 SHA-256 见 `fetch_data.py` 中的 `atlas()`。
- 前端图谱 `../atlas-agent/atlas-data.js` 将模板映射到 8 位灰度。结构标签采用 [Harvard–Oxford](https://fsl.fmrib.ox.ac.uk/fsl/docs/other/datasets.html) 的 HOCPA、HOSPA 25% 阈值版本和 [Diedrichsen 等，2009](https://pubmed.ncbi.nlm.nih.gov/19457380/) 小脑分区，参见 [FSL 图谱条款](https://fsl.fmrib.ox.ac.uk/fsl/docs/license.html) 和 [SUIT 非商业许可说明](https://www.diedrichsenlab.org/imaging/propatlas.htm)。
- 配准 B 为项目自行训练。随包 `abc_eval/models/cnn/portable.npz` 用于推理，`cnn.json` 记录训练配置与哈希。三种对比度的 `*_appearance.npz` 为开发集生成的外观模板。IXI 衍生模板、重采样影像及相应测量保留 IXI 署名并沿用 CC BY-SA 3.0。
- 复算 IXI 脑掩膜时使用 [SynthStrip](https://surfer.nmr.mgh.harvard.edu/docs/synthstrip/) 的 MIT 版权重，`proposal_eval/support.py` 下载至 `proposal_eval/local/download/synthstrip.1.pt`。重做 NFBS 和 IXI 的区域分割时，按 [QSMxT 模型说明](https://huggingface.co/qsmxt/qsm-onnx-weights/blob/main/README.md) 下载 [SynthSeg 2.0 ONNX](https://huggingface.co/qsmxt/qsm-onnx-weights/resolve/main/synthseg-2.0.onnx) 至 `acquired_eval/local/synthseg-2.0.onnx`，遵循 Apache 2.0。两项权重均无需用于 GUI 演示。
- 离线语音使用 [Vosk small-cn-0.22](https://alphacephei.com/vosk/models) 与 Ciaran O’Reilly 的 [vosk-browser 0.0.8](https://www.npmjs.com/package/vosk-browser/v/0.0.8)。本项目重新打包模型并调整浏览器加载方式，Apache 2.0 许可见 `../atlas-agent/voice/LICENSE.txt`。
