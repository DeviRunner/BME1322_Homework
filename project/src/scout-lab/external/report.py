"""Produce one self-contained, printable Chinese report from the verified evidence tables."""
import csv,json
from html import escape
from pathlib import Path
from html.parser import HTMLParser

BASE=Path(__file__).resolve().parent
OUT=BASE/"results"
REPORT=BASE.parent.parent/"Atlas-MRI-C-audit.html"

def get(key):
    return json.loads((OUT/(key+".json")).read_text(encoding="utf-8"))

def rows(key):
    with (OUT/(key+".csv")).open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))

def pct(x):
    return f"{100*x:.1f}".removesuffix(".0")+"%"

def count(z):
    return f'{z["joint_pass"]}/{z["n"]}'

def ci(z):
    return "–".join(pct(v) for v in z["wilson95"])

def median(z,m):
    return f'{z[m]["median"]:.2f}' if m in z else "—"

def simple_table(titles,records,caption):
    tr=lambda cells:"<tr>"+"".join(f"<td>{s}</td>" for s in cells)+"</tr>"
    heads="".join(f'<th scope="col">{t}</th>' for t in titles)
    return (f'<div class="scroll"><table><caption>{caption}</caption><thead><tr>{heads}</tr></thead><tbody>'
            +"".join(tr(r) for r in records)+"</tbody></table></div>")

def chart(group,title):
    parts=[]
    for name in ("A","C"):
        z=group["methods"][name]
        l,h=[x*100 for x in z["wilson95"]]
        parts.append(f'''<div class="series {name}"><strong>{name}</strong>
          <div><div class="track" aria-hidden="true"><i style="width:{100*z['rate']:.4f}%"></i>
          <b style="left:{l:.4f}%;width:{h-l:.4f}%"></b></div>
          <small>95% 区间 {ci(z)}</small></div>
          <span>{pct(z['rate'])}<small>{count(z)} 人</small></span></div>''')
    pair=group["contrasts"]["A_minus_C"]
    return f'''<div class="panel"><h3>{title}</h3>{"".join(parts)}
    <p class="paired">只看同一个人，{len(pair["newly_passed"])} 人仅 C 达标，{len(pair["lost_pass"])} 人仅 A 达标。
    两者都达标 {len(pair["both_pass"])} 人，都未达标 {len(pair["both_fail"])} 人。</p></div>'''

def diffstr(group,m,unit):
    pair=group["contrasts"]["A_minus_C"]
    if m not in pair:return "—"
    d=pair[m]
    x,y=d["median_ci95"]
    return f'{d["median"]:+.2f}{unit} [{x:+.2f}, {y:+.2f}]'

def participant_table(group):
    index={(r["subject"],r["method"]):r for r in rows("external")}
    def metrics(r):
        if r["valid"]=="False":return ["—","—","无解"]
        mark="达标" if r["joint_pass"]=="True" else '<span class="miss">未达标</span>'
        return [f'{float(r["angle_deg"]):.2f}',f'{float(r["normal_offset_mm"]):.2f}',mark]
    output=[]
    for s in group["participants"]:
        a,c=(index[s,k] for k in ("A","C"))
        output.append([escape(s),*metrics(a),*metrics(c),"是" if c["review"]=="True" else "否"])
    return simple_table(["受试者","A 角度","A 偏移","A 结果","C 角度","C 偏移","C 结果","C 提示复核"],output,
        "40 人逐例数据 · 角度用度，偏移用毫米。判定采用未舍入值。")

STYLE="""
*{box-sizing:border-box}body{margin:0;background:#eef3f5;color:#173443;font-family:system-ui,"Microsoft YaHei","PingFang SC",sans-serif;line-height:1.68;font-size:16px;font-variant-numeric:tabular-nums}
main{max-width:1090px;margin:28px auto;background:white;border:1px solid #dbe5e9;border-radius:20px;overflow:hidden}
header{background:#103344;color:#f5fcff;padding:38px 5% 32px}header div{color:#8fe5d6;font-weight:600;font-size:.85rem;letter-spacing:.12em}
h1{font-size:clamp(1.6rem,3.3vw,2.4rem);line-height:1.32;margin:16px 0}header p{margin:0;max-width:56em;color:#d7e7eb;font-size:1.04rem}header b{color:white}
section,footer{padding:28px 5%;border-top:1px solid #dfe9ee}section p{margin:10px 0}h2,h3{line-height:1.4;margin:0 0 13px}h2{font-size:1.36rem}h3{font-size:1.03rem}
.eyebrow{font-size:.82rem;color:#076c65;font-weight:700;letter-spacing:.08em;margin-bottom:6px}
.panels{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-top:16px}.panel{border:1px solid #d6e4e8;border-radius:13px;padding:20px}
.series{display:grid;grid-template-columns:1.4rem 1fr 4.2rem;align-items:start;margin:18px 0;gap:6px}.series strong,.series span{font-size:1.12rem;line-height:1.15;font-weight:700}
.series span{text-align:right}.series small{display:block;font-size:.81rem;font-weight:400;color:#536977;margin-top:7px}
.track{height:15px;background:#ebf0f3;position:relative;border-radius:4px;overflow:hidden;margin-top:3px}.track i{display:block;height:100%;background:#9db8cb}.C .track i{background:#47c6b3}.track b{display:block;position:absolute;top:3px;height:9px;border-inline:2px solid #123140}.track b:after{content:"";height:2px;top:3.5px;background:#123140;position:absolute;width:100%}
.C strong,.C span{color:#056c63}.paired{padding-top:12px;border-top:1px solid #e6edef;margin:0;font-size:.91rem}
.scroll{overflow:auto;margin:14px 0 10px}table{border-collapse:collapse;width:100%;font-size:.92rem;white-space:nowrap;line-height:1.45}caption{text-align:left;white-space:normal;color:#486370;font-weight:600;padding:0 0 .55rem}
td,th{padding:10px 12px;text-align:right;border-bottom:1px solid #e2eaef}td:first-child,th:first-child{text-align:left}th{background:#ecf3f6;color:#274b60}tbody tr:hover{background:#f2faf9}
.note,footer,details{font-size:.89rem;color:#455e6e}ul{margin:10px 0 0;padding-left:1.45em}li{margin-bottom:7px}a{color:#016a70;text-underline-offset:3px}
.callout{background:#eef9f6;border-left:4px solid #079182;padding:13px 18px;margin:16px 0 0;border-radius:0 8px 8px 0}
.miss{color:#a3451c;font-weight:600}details{margin:14px 0}summary{cursor:pointer;color:#086a66;font-weight:600}footer{background:#f4f8f9}footer p{margin:6px 0}
@media(max-width:760px){main{margin:0;border-radius:0}section,footer,header{padding:22px 4.3%}.panels{grid-template-columns:1fr}.panel{padding:14px}td,th{padding:8px}}
@media print{@page{size:A4;margin:12mm}body,main{background:white;max-width:none;border:0;margin:0;font-size:10pt}header,section,footer{padding:12px 0 14px}header,header p,header b,header div{color:#123140;background:white}h1{font-size:19pt}.panels{grid-template-columns:1fr 1fr}.panel{padding:12px}td,th{padding:6px}.track,.track i{print-color-adjust:exact}.panel,table,li,h2,.callout{break-inside:avoid}h2,h3{break-after:avoid}.scroll{overflow:visible}details{display:none}}
"""

def build():
    orig,ext,grid=[get(s) for s in ("original","external","grid_center")]
    qa=get("verification")
    diagnosis=get("posthoc-similarity")
    dc=diagnosis["external"]["C"]
    do=diagnosis["original"]["C"]
    overlap=qa["original_agreement"]
    example=overlap["both_missed"]["sub-C032"]
    head=qa["header_check"]
    split=get("split-audit")
    refit=split["reconstruction_from_development_only"]
    stable=get("template-stability")
    replays=[get(k+"-replay") for k in ("original","external")]
    cases=sum(r["matched_matrices"] for r in replays)
    rejections=sum(r["same_rejections"] for r in replays)
    noinput=sum(r["no_input"] for r in replays)
    oa,oc=orig["methods"]["A"],orig["methods"]["C"]
    ea,ec=ext["methods"]["A"],ext["methods"]["C"]
    ga,gc=grid["methods"]["A"],grid["methods"]["C"]
    sensitivity=qa["header_sensitivity"]["C"]
    paired=ext["contrasts"]["A_minus_C"]
    delta=ec["rate"]-oc["rate"]
    drop=f'低 {abs(delta)*100:g}' if delta<0 else f'高 {delta*100:g}'
    qc=len(ec["unflagged_failures"])
    cohorts=[("SNSX",orig),("LHSCPD",ext)]
    primary_table=simple_table(["队列与方法","达标","角度 °","法向偏移 mm","中心距离 mm","有效输出","提示复核","未达标且无提示"],
        [[f"{name} · {m}",count(z),median(z,"angle_deg"),median(z,"normal_offset_mm"),median(z,"center_mm"),
          str(z["n_valid"]),str(z["n_flagged"]),str(len(z["unflagged_failures"]))]
         for name,q in cohorts for m in ("A","C") for z in [q["methods"][m]]],"每人一个预定姿态 · 连续误差取有效结果的中位数")
    pairing=simple_table(["队列","配对人数","角度差 ° [95% 区间]","法向偏移差 mm [95% 区间]","中心距离差 mm [95% 区间]"],
        [[name,str(q["contrasts"]["A_minus_C"]["jointly_valid"]),*[diffstr(q,m,"") for m in ("angle_deg","normal_offset_mm","center_mm")]]
        for name,q in cohorts],"逐人计算 A 的绝对误差减去 C 的绝对误差，再取中位数")
    cross=simple_table(["配准模板","空间权重","SNSX 达标","LHSCPD 达标","外部角度 °","外部法向偏移 mm"],
        [[label,w,count(orig["methods"][m]),count(ext["methods"][m]),median(ext["methods"][m],"angle_deg"),median(ext["methods"][m],"normal_offset_mm")]
         for m,label,w in (("A","MNI","窄 · A"),("MNI_wide","MNI","宽"),("Mix_narrow","混合模板","窄"),("C","混合模板","宽 · C"))],
         "固定优化器和切片规划，交叉替换模板与权重 · 仅作探索")
    alt=simple_table(["外部队列的虚拟零点","A 达标","C 达标","C 角度 °","C 法向偏移 mm","C 中心距离 mm"],
        [[title,count(a),count(c),median(c,"angle_deg"),median(c,"normal_offset_mm"),median(c,"center_mm")]
        for title,a,c in (("原始影像 RAS 原点 · 主分析",ea,ec),("体素网格几何中心 · 敏感性分析",ga,gc))],
        "同一批 40 人，随机运动参数与噪声种子相同")
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>三片定位像的模板校准能否泛化？ · Atlas MRI</title><style>{STYLE}</style></head><body>
<main><header><div>ATLAS MRI　 /　 BME1332　 /　 2026.12.15</div>
<h1>三片定位像的模板校准能否泛化？</h1>
<p><b>没有发现 C 直接使用测试受试者或其人工标志的证据。</b>模型保持不变时，C 在原队列的留出集有 {count(oc)} 人达标，换到另一批人后有 {count(ec)} 人达标。
两个队列同时改变了人群、采集协议和图像几何，不能把全部差异归因于校准模板。</p></header>
<section><div class="eyebrow">01　/　跨队列测试</div><h2>同一组参数，换一批受试者</h2>
<p>A 直接匹配通用 MNI 图谱。C 将 12 名开发受试者的平均图像按 75% 权重与 25% MNI 混合，并扩大配准时参与匹配的空间范围。两者都只接收三张定位像和像素坐标矩阵，估计六自由度刚体变换，再把同一套全脑 AC–PC 横断位规划映射到虚拟扫描空间。</p>
<p><strong>达标条件</strong>为平面夹角 ≤5°，且层组中心沿人工参考平面法向的偏移 ≤3 mm。人工参考由 32 个解剖标志推导。课程阈值只衡量这两项几何误差，临床可用性和 FOV 覆盖仍需单独验证。</p>
<div class="panels">{chart(orig,"原队列　SNSX · 7 T")}{chart(ext,"外部队列　LHSCPD · 1.5 T")}</div>
<p class="note">色条从 0 到 100% 表示达标率，黑线标注 Wilson 95% 置信区间。SNSX 有 12 人用于拟合，另 20 人用于评估。外部 40 人全部纳入，未用于拟合或调参。每位受试者只计一次。</p>
{primary_table}
<p class="callout">C 的外部达标率比原队列{drop} 个百分点。外部 {paired["jointly_valid"]} 对有效结果中，C 的平面角度误差比 A 小的有 {paired.get("angle_deg",{}).get("lower_error_second",0)} 人，法向偏移更小的有 {paired.get("normal_offset_mm",{}).get("lower_error_second",0)} 人。两个条件需在同一人身上同时满足。仅凭外部两种方法相差 3 人，无法判定哪一种普遍更好。</p>
<p class="note">外部有 1 人的物理零点落在原始图像范围外。其三片上的可见解剖结构不足，A 与 C 均拒绝输出，计入未达标及需复核。C 在外部共提示 {ec["n_flagged"]} 人复核，仍有 {qc} 人未达标且未触发提示。</p>
{pairing}
<p class="note">正值表示 C 的误差较小。区间由受试者配对重采样 10,000 次获得。先逐人计算差值再取中位数，与直接相减两种方法的中位数可能不同。复核提示保留在分析中，无解按未达标计。</p>
<details><summary>展开外部队列全部 40 人的判定</summary>{participant_table(ext)}</details>
</section>
<section><div class="eyebrow">02　/　信息隔离</div><h2>哪些证据能排查泄露？</h2>
<ul>
<li><b>按人划分。</b>开发 12 人与留出 20 人编号无交集。核验了 60 个原始姿态包及其协议指纹。两个队列的 72 份压缩影像哈希均不同。文件哈希可排除文件级重复，不能单独证明身份永不重合。</li>
<li><b>仅用开发数据重建。</b>12 人的 T1 和人工标志按 AC–PC 与正中面对齐后，逐体素去掉最高和最低值再平均。重建模板与原文件的 SHA-256 相同，{refit["voxel_count"]:,} 个体素中有 {refit["different_voxel_count"]} 个不同。</li>
<li><b>匿名重跑。</b>将受试者编号替换、打乱顺序，在仅有求解器、图谱、固定模板和三片输入的工作副本中重跑 C。共 {cases} 份变换矩阵复现，{rejections} 份一致拒绝，{noinput} 份缺输入。像素几何矩阵组内一致。该检查验证输入依赖，无法追溯此前所有人工调参决策。</li>
<li><b>区分两种参考。</b>B 读取完整体数据做三维互信息配准，与 C 共享 12 人模板。原队列中 C 与 B 有 {overlap["C_vs_B"]}/20 人符合一致性阈值，B 对人工参考为 {overlap["B_vs_manual"]}/20，C 为 {count(oc)}。C032 的 B、C 只相差 {example["C_vs_B"]:.2f}°，对人工参考却分别偏 {example["B"]:.2f}° 和 {example["C"]:.2f}°。</li>
</ul>
<p class="note">本次分析是在已知原队列结果后发起的。外部评分前固定了推理代码、模型、名单、种子和阈值。用测试成绩选择版本或反复调参，会使这批测试数据实际承担开发集的作用。</p>
</section>
<section><div class="eyebrow">03　/　稳健性</div><h2>更换模板、训练样本和定位原点各有什么影响？</h2>
{cross}
<p>保持窄权重时，换用混合模板在原队列从 {count(oa)} 变为 {count(orig["methods"]["Mix_narrow"])}，在外部从 {count(ea)} 变为 {count(ext["methods"]["Mix_narrow"])}。保持宽权重时，混合模板在外部比纯 MNI 多达标 {ec["joint_pass"]-ext["methods"]["MNI_wide"]["joint_pass"]} 人。效果随模板和权重的组合而变，不能仅凭 A 与 C 的差距断定训练模板有害。</p>
<p class="note">较窄权重的高斯标准差为 22、36、19 mm，较宽权重为 35、48、30 mm，另加 0.035 的权重下限。交叉组合只用于解释误差来源，不据此选择最终参数。</p>
<p><b>逐人剔除开发样本。</b>每次保留 11 人重建模板，在原来的 20 人上重复评估。12 次重建每次有 {stable["min_passes"]}–{stable["max_passes"]} 人达标。只有 {len(stable["changed"])} 人的达标状态发生过变化。各人相对原 C 的最大中心变化取中位数为 {stable["max_center_change_mm"]["median"]:.2f} mm。这项检查只反映对个别开发样本的敏感性，样本量仍为 20。</p>
{alt}
<p>外部原始网格几何中心到 RAS 零点的距离中位数为 {head["grid_midpoint_distance_mm"][1]:.1f} mm，最大为 {head["grid_midpoint_distance_mm"][2]:.1f} mm。改变虚拟原点后，C 有 {sensitivity["gained"]} 人从未达标变为达标，{sensitivity["lost"]} 人反向变化。几何中心仅由网格尺寸和仿射矩阵计算，未使用人工标志。这个实验改变了取片位置，不能当作新增样本或自动校正方案。</p>
<p class="callout"><b>图像相似度高，切面也可能偏离目标。</b>完成评分后，我用同一套加权归一化互相关指标，分别计算 C 输出姿态和人工参考姿态的图像相似度。外部有 {dc["miss_with_estimate"]} 人得到输出但未达标，其中 {dc["n_higher_similarity_despite_miss"]} 人在 C 输出的姿态下反而得分更高。单靠提高这项相似度，无法保证 AC–PC 定位更准。</p>
<p class="note">这是一项事后诊断。C 在人工参考姿态下的相似度中位数从原队列的 {do["median_wncc_at_reference"]:.3f} 降至外部的 {dc["median_wncc_at_reference"]:.3f}。人工姿态只用于评分，没有提供给优化器。个体解剖差异、取片位置与影像对比度均可能影响该指标。</p>
</section>
<section><div class="eyebrow">04　/　适用范围</div><h2>这项实验能支持什么结论？</h2>
<p>该实验评估固定规划在两批影像上的坐标迁移。原点使用公开 NIfTI 的物理坐标零点，不能保证与设备当时的磁体等中心一致。虚拟定位像由 T1 加入层厚、模糊、强度变化和噪声产生，未采集真实 GRE scout。几何参考采用人工 AC、PC 与中线标志，其余规划偏移和 FOV 沿用相同规则，缺少独立技师划定的层组及覆盖范围。</p>
<p><b>课程展示建议</b>保留通用图谱 A 作为基线，把 C 标明为使用特定队列模板的校准版本。将二者对人工参考的结果分开报告。B 与 C 的一致性只作补充。</p>
<p><b>下一次独立测试</b>应固定算法和阈值，用新中心的原始三向定位像及独立人工规划，按中心留出整批受试者，另报角度、法向偏移、覆盖率及未触发提示的错误。若用本轮外部数据调参，应另留全新测试集。</p>
<details><summary>查看几何与数据核查记录</summary>
<p>每人一次 1–5° 的随机旋转与模长小于 0.95 mm 的平移。每张三向定位像为 161 × 161，像素间距 1.5 mm，层厚 5 mm。主分析保持原始物理坐标。</p>
<p>外部 84 个文件通过大小及 MD5 核验。{head["zero_in_volume"]}/40 份的物理原点在体数据范围内，{head["all_32_fiducials_in_volume"]}/40 份的 32 个参考标志全部位于体数据内。AC 到 PC 的距离范围为 {head["ac_pc_length_mm"][0]:.1f}–{head["ac_pc_length_mm"][2]:.1f} mm。使用原生空间协方差矩阵特征向量独立复算几何参考，逐人核对阈值及汇总表。</p>
</details>
</section>
<footer><h3>数据与方法来源</h3>
<p>原队列来自 <a href="https://doi.org/10.18112/openneuro.ds004470.v1.0.1">OpenNeuro SNSX</a>，健康参与者的 7 T MP2RAGE 数据见 <a href="https://pmc.ncbi.nlm.nih.gov/articles/PMC7555067/">Lau 等，2020</a>。</p>
<p>外部队列来自 <a href="https://doi.org/10.18112/openneuro.ds004471.v1.0.1">OpenNeuro LHSCPD</a>，包含帕金森病患者术前 1.5 T 增强 T1。参见<a href="https://github.com/OpenNeuroDatasets/ds004471#readme">采集说明</a>和 <a href="https://doi.org/10.1007/s00429-021-02408-3">Abbass 等，2022</a>。</p>
<p>两队列的人工解剖标志协议见 <a href="https://pmc.ncbi.nlm.nih.gov/articles/PMC10338502/">Taha 等，2023</a>及<a href="https://doi.org/10.1101/2022.11.21.516173">指定预印本</a>。两者具有共同的研究机构背景，当前证据限于跨队列测试。按受试者划分的报告原则参见 <a href="https://github.com/RSNA/CLAIM/blob/main/claim_full.md">RSNA CLAIM</a>。</p>
<p>仅供课程研究与仿真。所有性能数字由本项目本地实验计算。</p></footer></main></body></html>'''

class Check(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack=[]
        self.tally={}
    def handle_starttag(self,tag,attrs):
        if tag not in ("meta","br","hr","img","input","link"):self.stack.append(tag)
        self.tally[tag]=self.tally.get(tag,0)+1
        if tag=="a":assert dict(attrs)["href"].startswith("https://")
    def handle_endtag(self,tag):
        assert self.stack.pop()==tag

if __name__=="__main__":
    txt=build()
    p=Check()
    p.feed(txt)
    p.close()
    assert not p.stack and p.tally["table"]==5 and p.tally["tr"]==57 and p.tally["a"]==8
    assert "NaN" not in txt and "None" not in txt
    REPORT.write_text(txt,encoding="utf-8")
    print(REPORT,REPORT.stat().st_size)
