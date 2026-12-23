"""Assemble an offline report with per-person points and every post-seal scan."""
from . import *
from .diagnostic import read_csv
from .score import csv_file
import base64,json
import numpy as np

DEST=ROOT.parent/"Atlas-MRI-indirect.html"


def records():
    check_seal()
    verify_files(load(OUT/"scored.json")["files"])
    data=load(OUT/"summary.json")
    diagnostic=load(OUT/"diagnostic.json")
    roster=load(ROSTER)
    people=read_csv("people.csv")
    rows=read_csv("trials.csv")
    gallery=load(OUT/"gallery.json")
    failure=load(HERE/"amendment.json")["failures"]
    assert len(gallery)==360 and len({r["uid"] for r in gallery})==360
    for row in gallery:
        row["aFailed"]=row["packet"] in failure
    points={}
    cases={}
    summaries=[]
    differences=[]
    for k in TARGETS:
        points[k]={}
        cases[k]={}
        for g in GROUPS:
            sub=data[k][g]
            pts=points[k][g]={}
            sample=cases[k][g]={}
            for m in METHODS:
                block=[r for r in people if (r["target"],r["cohort"],r["method"])==(k,g,m)]
                pts[m]=[[r["id"],float(r["tre"])] for r in block]
                values=np.array([r[1] for r in pts[m]])
                rec=sub["methods"][m]
                assert len(block)==sub["n"] and abs(values.mean()-rec["tre"]["mean"])<1.e-6
                exported="A_star" if m=="rigid" else m
                summaries.append(dict(target=k,cohort=g,method=exported,n=sub["n"],scans=sub["trials"],
                    mean_tre_mm=rec["tre"]["mean"],ci_low=rec["tre"]["ci"][0],ci_high=rec["tre"]["ci"][1],
                    median_tre_mm=rec["tre"]["median"],p95_subject_mean_mm=rec["tre"]["p95"],
                    **{a:rec[a]["mean"] for a in ("within3","within5","offset","slice1","slice5","stack","repeat")}))
                if m!="agent":
                    delta=sub["differences"][m]
                    differences.append(dict(target=k,cohort=g,contrast="agent - "+exported,
                        n=sub["n"],mean_difference_mm=delta["mean"],ci_low=delta["ci"][0],ci_high=delta["ci"][1],
                        t=delta.get("t",""),p_raw=delta.get("p",""),p_Holm=delta.get("p_holm",""),
                        improved=delta["better"],tied=delta["tie"],worse=delta["worse"]))
            mid=sub["methods"]["agent"]["tre"]["median"]
            for typ,by in [("typical",lambda v:abs(v-mid)),("worst",lambda v:-v)]:
                person,mean=min(pts["agent"],key=lambda r:(by(r[1]),r[0]))
                choices=[x for x in gallery if (x["target"],x["cohort"],x["id"])==(k,g,person)]
                item=min(choices,key=lambda x:(abs(x["tre"]-mean) if typ=="typical" else -x["tre"],x["trial"]))
                sample[typ]=item["uid"]
    csv_file(OUT/"overview.csv",summaries)
    csv_file(OUT/"comparisons.csv",differences)
    assert len(rows)==1800
    examples={}
    for r in rows:
        uid=r["packet"]+"-"+r["target"]
        rec=examples.setdefault(uid,{})
        rec[r["method"]]=float(r["tre"])
        if r["method"]=="agent":
            rec.update(angle=float(r["rotation_deg"]),translation=[float(r["translation_"+a]) for a in "RAS"],
                prediction=[float(r["prediction_"+a]) for a in "RAS"],truth=[float(r["truth_"+a]) for a in "RAS"])
    return dict(data=data,diag=diagnostic,points=points,cases=cases,examples=examples,
        roster=[{k:r[k] for k in ("id","cohort")} for r in roster],gallery=gallery,
        signatures={name:dict(sha=sha(path),time=load(path)["utc"]) for name,path in
                    [("规则和分析代码",LOCK),("三片输入",INPUT),("刚性对照补充说明",HERE/"amendment.json"),
                     ("预测封存",SEALED),("评分",OUT/"scored.json")]})


def encoded(p):
    return base64.b64encode(p.read_bytes()).decode("ascii")


def run():
    obj=records()
    base=(HERE/"view.html").read_text(encoding="utf-8")
    css=(HERE/"report.css").read_text(encoding="utf-8")
    js=(HERE/"report.js").read_text(encoding="utf-8")
    assets={p.stem:encoded(p) for p in sorted((OUT/"views").glob("*.png"))}
    assert len(assets)==900
    files={name:encoded(OUT/name) for name in ["overview.csv","comparisons.csv","people.csv","trials.csv","diagnostic.csv"]}
    page=base.replace("/*STYLE*/",css).replace("/*SCRIPT*/",js)
    for token,content in [("__DATA__",obj),("__IMAGES__",assets),("__FILES__",files)]:
        assert page.count(token)==1
        page=page.replace(token,json.dumps(content,ensure_ascii=False,separators=(",",":"),allow_nan=False).replace("</","<\\/"))
    DEST.write_text(page,encoding="utf8",newline="\n")
    print("Report",DEST,round(DEST.stat().st_size/1e6,2),"MB",flush=True)


if __name__=="__main__":run()
