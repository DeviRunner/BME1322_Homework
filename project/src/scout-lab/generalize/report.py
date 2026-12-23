"""Build a self-contained Chinese research report from the sealed subject-level records."""
import collections,json,base64
from . import ART,WORK,OUT,ROOT,HERE
from .study import verify,LOCK,DONE
from .collect import sha,read
from .cohort import participants
from .gallery import FOLDER
from . import gallery
DEST=ROOT.parent/"Atlas-MRI-C2.html"
DEVICES={"SNSX":"7T · MP2RAGE","Guys":"Philips 1.5T","HH":"Philips 3T","IOP":"GE 1.5T","UCLA":"Siemens 3T × 2"}
LABELS={"SNSX":"SNSX","Guys":"IXI · Guy’s","HH":"IXI · Hammersmith","IOP":"IXI · IOP","UCLA":"UCLA"}
def explanation(s):
    lh=s["LHSCPD"];sn=s["SNSX"]
    old=lh["C"]["passed"];new=lh["C2"]["passed"]
    effect="增加" if new>old else ("减少" if new<old else "没有变化")
    extra=f" {abs(new-old)} 人" if new!=old else ""
    ret=f"外部 1.5T 的 40 人中，C2 的通过人数{effect}{extra}。原 7T 留出组通过人数由 {sn['C']['passed']} 人变为 {sn['C2']['passed']} 人。"
    ret+="扫描框的重复性改善，海马中心误差略有增加。"
    ret+=("本机新方案默认使用 C2。" if s["preferred"]=="C2" else "演示默认保留旧 C。")
    if lh["joint"]["exact_p"]>=.05:ret+="外部通过率差异尚无充分统计证据。"
    return ret
def details(stats):
    training=read(ART/"training.json")
    used={k for v in training["sites"] for k in v['ids']}
    new=[r for r in participants(split="train") if r["id"] in used]
    assert len(new)==80
    F=sum(r["sex"]=="F" for r in new)
    age=[r["age"] for r in new]
    meta=read(HERE/"cohort.json")
    cols=[]
    for item in training["sites"]:
        k=item['site']
        counts={s['split']:s['n'] for s in meta["counts"] if s["site"]==k}
        cols.append([LABELS[k],DEVICES[k],counts["train"],item["n"],counts.get("valid",0),counts.get("test",20),"20%"])
    rationale=f"""
<p>新增 80 名入选者年龄为 {min(age)}–{max(age)} 岁，女性 {F} 人，男性 {len(new)-F} 人。UCLA 的分层抽样覆盖四组人群和两台设备，IXI 每个中心按压缩包顺序取首批符合条件的 36 人，再按年龄和性别分组。抽样和训练质控可能带来选择偏差。</p>
<p>16 名训练候选未通过质控。特别是 Hammersmith 的 24 人仅保留 11 人。检查包含可见脑组织、局部相似度、不同模板间的姿态差及多起点稳定性。标记表示自动对齐不够稳定，不能据此断定原始影像有问题。被标记的测试受试者不会从通过率分母删除。</p>
<p>数据划分在生成定位像前完成，按受试者编号和原始文件 SHA-256 检查，训练、验证、留出及已有测试文件无重复。哈希匹配不能排除不同发行版的同一人。主测试在评分前锁定了 161 组三片预测，对应 109 名受试者。训练与选型之外的人工标签只用于评分。</p>
<p>推理仅输入 3 张 161 × 161 的 T1 模拟定位像及其像素坐标矩阵。原点固定在扫描坐标 (0,0,0)，像素 1.5 mm，层厚 5 mm。主实验平移向量的模小于 0.95 mm，旋转 1°–5°。没有把颅脑居中，未模拟真实 GRE 序列的物理过程、层间运动或更大摆位误差。</p>
<p>配准阶段估计三个平移和三个旋转参数，求逆后将图谱规划送入模拟扫描空间。完整 T1 仅用于训练时对齐、仿真和事后自动参考。推理不读被试编号、诊断、场强、已知扰动、全脑体积或人工标注。固定 FOV 的重复性和多脑区小样本属于补充分析。</p>
<p>演示切换条件为 LHSCPD 通过人数严格增加，SNSX 通过人数减少不超过 1 人，Chu 双侧海马质心误差中位数增加不超过 0.5 mm。当前默认模型为 {stats["preferred"]}，旧版回放保持 C。课程仿真不连接扫描设备。</p>
<p>模型与方案锁定文件的 SHA-256 为 <code>{sha(LOCK)}</code>。预测清单的 SHA-256 为 <code>{sha(DONE)}</code>。</p>"""
    return cols,rationale

def references():
    def a(url,title):return f'<a href="{url}" target="_blank" rel="noopener noreferrer">{title}</a>'
    def doi(q,title):return a("https://doi.org/"+q,title)
    return (f"""<p>新增数据取自 {a("https://brain-development.org/ixi-dataset/","IXI · Information eXtraction from Images")}（EPSRC GR/S21533/02，{a("https://creativecommons.org/licenses/by-sa/3.0/","CC BY-SA 3.0")}）与 {doi("10.18112/openneuro.ds000030.v1.0.0","UCLA CNP LA5c · ds000030")}（CC0，{doi("10.1038/sdata.2016.110","Poldrack 等")}）。IXI 影像被刚性重采样、归一化、求均值或生成模拟切片，相关衍生部分沿用 CC BY-SA 3.0。</p>
<p>人工参考采用 {doi("10.18112/openneuro.ds004470.v1.0.1","SNSX · ds004470")} 与 {doi("10.18112/openneuro.ds004471.v1.0.1","LHSCPD · ds004471")}。参见 {a("https://pmc.ncbi.nlm.nih.gov/articles/PMC7555067/","Lau 等")}、{doi("10.1007/s00429-021-02408-3","Abbass 等")} 与 {a("https://pmc.ncbi.nlm.nih.gov/articles/PMC10338502/","Taha 等的 AFIDs 数据说明")}。参考图谱采用 {a("https://github.com/templateflow/tpl-MNI152NLin6Asym","MNI152NLin6Asym")} 和 {a("https://github.com/afids/tpl-MNI152NLin6Asym","配套标志点")}。</p>
<p>目标覆盖引用 {doi("10.1038/s41597-025-04586-9","Chu 等")} 的 {doi("10.25452/figshare.plus.26075713.v1","7T 配对影像与分区")}（CC BY 4.0），以及 {a("https://github.com/CoBrALab/atlases/tree/5b8f86e14e917739c6eb6a7ac84274badbb55e1e","CoBrALab 分区")}（CC BY-NC-SA 4.0）。参见 {doi("10.1016/j.neuroimage.2013.02.003","Winterburn 等")}、{a("https://pubmed.ncbi.nlm.nih.gov/24657354/","Park 等")} 与 {doi("10.1038/sdata.2018.107","Tullo 等")}。仅供非商业教学研究。</p>""")
def build():
    verify()
    s=read(OUT/"summary.json")
    assert s["freeze"]==sha(LOCK) and s["committed"]==sha(DONE)
    g=read(FOLDER/"manifest.json")
    assert sha(gallery.__file__)==g["source"] and g["input"]==sha(DONE)
    assert len(g["files"])==86
    records={}
    for k,h in g["files"].items():
        f=FOLDER/(k+".json")
        assert sha(f)==h
        records[k]=read(f)
    cols,notes=details(s)
    dat=dict(stats=s,rows=read(OUT/"individual.json"),gallery=records,repeat=read(OUT/"repeatability.json"),
             fit=cols,methods=notes,sources=references(),selection=read(ART/"selection.json"),conclusion=explanation(s),
             templates="data:image/png;base64,"+base64.b64encode((OUT/"templates.png").read_bytes()).decode("ascii"),
             csv={k:(OUT/(k+".csv")).read_text(encoding="utf-8-sig") for k in ("alignment","targets","repeatability")})
    dat["control"]=read(OUT/"single_source.json")
    dat["real"]=dict(image=read(FOLDER/"real.json"),scores=read(OUT/"real_scout.json"))
    dat["sources"]+='<p>真实定位像来自 <a href="https://github.com/dfsp-spirit/sub-01/tree/165428dea0eae88536063894af68686bea686c1c" target="_blank" rel="noopener noreferrer">dfsp-spirit/sub-01 的 CC0 DICOM 与 T1</a>。仅使用三张定位像做推理，结构 T1 用于独立对照与模拟复扫。</p>'
    dat["csv"]["single_source"]=(OUT/"single_source.csv").read_text(encoding="utf-8-sig")
    def get(suffix):return (HERE/("review."+suffix)).read_text(encoding="utf8")
    html=get("html").replace("__STYLE__",get("css")).replace("__APP__",get("js"))
    html=html.replace("__DATA__",json.dumps(dat,ensure_ascii=False,separators=(",",":"),allow_nan=False).replace("<",r"\u003c"))
    DEST.write_text(html,encoding="utf8")
    print(dat["conclusion"],DEST,DEST.stat().st_size)
if __name__=="__main__":build()
