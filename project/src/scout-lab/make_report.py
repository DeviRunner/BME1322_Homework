"""Render the local, printable results report from the evaluation artifacts."""
import csv
from string import Template
from geometry import ROOT, read_json

E=ROOT/"results/held_out/evaluation"
T=ROOT/"results/translation_only/evaluation"
REPORT=ROOT/"report.html"
KEYS=["A_vs_B","C_vs_B","A_vs_manual","C_vs_manual","B_vs_manual","identity_vs_manual"]
NAMES={"A":"A 三片 MNI","B":"B 全脑 3D","C":"C 三片校准","manual":"人工参照","identity":"不配准"}


def stats(v,c):
    s=v[c]
    return f"{s['median']:.2f}"


def label(key):
    return " 与 ".join(NAMES[k] for k in key.split("_vs_"))


def table(headers,rows):
    head="".join("<th>"+h+"</th>" for h in headers)
    body="".join("<tr>"+"".join("<td>"+str(c)+"</td>" for c in row)+"</tr>" for row in rows)
    return '<div class="scroll"><table><thead><tr>'+head+'</tr></thead><tbody>'+body+'</tbody></table></div>'


def row(k,v):
    return [k,stats(v,"angle_deg")+"°",stats(v,"normal_offset_mm"),stats(v,"center_mm"),
            stats(v,"corner_rms_mm"),f'<b>{v["joint_pass"]} / {v["n"]}</b>']


def main_table(d):
    return table(["比较","夹角","法向偏移","中心距离","角点 RMS","两项均满足"],[row(label(k),d[k]) for k in KEYS])


def get_ci(stats,field):
    a,b=stats[field]["median_ci95"]
    return f"{a:.2f} 至 {b:.2f}"


def details_table(primary):
    keys=["A_vs_manual","C_vs_manual","B_vs_manual"]
    return table(["方案","夹角 95% 区间 (°)","法向 95% 区间 (mm)","AC–PC 偏离","32 点平均误差"],
        [[NAMES[k[0]],get_ci(primary[k],"angle_deg"),get_ci(primary[k],"normal_offset_mm"),
          stats(primary[k],"anchor_plane_mae_mm"),stats(primary[k],"tre32_mean")] for k in keys])


def paired(q):
    items=[("法向偏移 (mm)","normal_offset_mm"),("三维中心距离 (mm)","center_mm"),("法向夹角 (°)","angle_deg")]
    return table(["相对人工参照","C 误差更小","配对差中位数 A − C","配对差 95% 区间"],
       [[k,str(q[field]["lower_under_C"])+" / "+str(q[field]["n"]),stats(q,field),get_ci(q,field)] for k,field in items])


def stable(d):
    return table(["方法","法向夹角","法向偏移","三维中心距离","角点 RMS"],
        [row(NAMES[k],d[k])[:-1] for k in ("A","C","B","identity")])


def main():
    R=read_json(E/"summary.json")
    assert not R["missing"] and len(R["tested"])==20
    Q=read_json(E/"paired-analysis.json")
    V=read_json(E/"verification.json")
    S=read_json(T/"summary.json")
    P=R["primary"]
    with (E/"paired.csv").open(encoding="utf-8-sig") as stream:
        raw=list(csv.DictReader(stream))
    rows={(r["subject"],r["comparison"]):r for r in raw}
    a=R["tested"][0]
    plan=read_json(E.parent/a/"pose-1/A/plan.json")
    fmt=lambda v:", ".join(f"{x:.3f}" for x in v)
    spread=lambda key:f'{min(float(v[key]) for v in raw):.3f}–{max(float(v[key]) for v in raw):.3f}'
    four=[("AC–PC 横断","whole-acpc"),("胼胝体前后缘横断","whole-callosal"),
          ("脑干基线冠状","whole-stem"),("大脑纵裂矢状","whole-midline")]
    ext=table(["图谱规则","法向夹角","法向偏移","中心距离","角点 RMS","两项均满足"],
              [row(k,R["secondary"][v]) for k,v in four])
    worst=max(R["tested"],key=lambda s:float(rows[s,"A_vs_manual"]["angle_deg"]))
    k=P["A_vs_B"]
    def cases(method):
        return "、".join(i[4:] for i in Q["qc_against_derived_frame"][method]["failed"])
    def val(subject,comparison,key):
        return "%.2f"%float(rows[subject,comparison][key])
    def miss(m):
        d=Q["qc_against_derived_frame"][m]
        return f'{len(d["failed"])-len(d["unflagged_misses"])}/{len(d["failed"])}'
    text=Template((ROOT/"ui/report.template.html").read_text(encoding="utf-8"))
    result=text.substitute(primary=main_table(P),paired=paired(Q["A_minus_C"]),tr=main_table(S["primary"]),
        nA=P["A_vs_manual"]["joint_pass"],nB=P["B_vs_manual"]["joint_pass"],nC=P["C_vs_manual"]["joint_pass"],
        pm=k["joint_pass"],pt=S["primary"]["A_vs_B"]["joint_pass"],m1=stats(k,"angle_deg"),
        m2=stats(k,"normal_offset_mm"),m3=stats(k,"center_mm"),r1=stats(k,"corner_rms_mm"),
        c1=get_ci(k,"angle_deg"),c2=get_ci(k,"normal_offset_mm"),
        imA=stats(k,"image_ncc"),imC=stats(P["C_vs_B"],"image_ncc"),
        shift=spread("shift_mm"),motion=spread("motion_deg"),
        center=fmt(plan["centerRAS"]),normal=fmt(plan["sliceDirection"]),
        alternatives=ext,stability=stable(R["stability"]),extra=details_table(P),
        maxCase=worst,failA=cases("A"),failC=cases("C"),qcA=miss("A"),qcC=miss("C"),
        exampleA=val(worst,"A_vs_manual","angle_deg"),exampleO=val(worst,"A_vs_manual","normal_offset_mm"),
        exampleC=val(worst,"C_vs_manual","angle_deg"),exampleCO=val(worst,"C_vs_manual","normal_offset_mm"),
        ab=val("sub-C032","C_vs_B","angle_deg"),cm=val("sub-C032","C_vs_manual","angle_deg"),
        bm=val("sub-C032","B_vs_manual","angle_deg"),count=V["counts"]["layers"],
        px=f'{V["browser_vs_python"]["max"]:.5f}',mm=f'{V["max_affine_vs_layer_mm"]:.6f}')
    REPORT.write_text(result,encoding="utf-8")
    print(REPORT)


if __name__=="__main__":
    main()

