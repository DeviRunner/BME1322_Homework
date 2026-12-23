"""One independent unit per person. This module can only score sealed predictions."""
import csv,itertools
from functools import lru_cache
import numpy as np
from scipy.stats import binomtest
from geometry import points,require_rigid,Stack,compare,write_json,array
from simulate import perturbation
from references import landmarks,acpc_transform,metrics
from . import ROOT,HERE,WORK,OUT,ART
from .collect import sha,read
from .study import verify,stored,packets,EXT,TGT,DONE,LOCK

PLAN=Stack.from_plan(read(ROOT/"plans/whole-acpc.json"))
MANUAL=("LHSCPD","SNSX")
NEW=("Guys","HH","IOP","UCLA")
PAIR=("C","C2")
REG_KEYS=("angle_deg","normal_offset_mm","center_mm","acpc_mid_mm","ac_deg","tre32_mean","corner_rms_mm")
REPEAT_KEYS=("repeat_deg","repeat_center_mm","repeat_offset_mm")
ROI_KEYS=("center_mm","normal_abs_mm","slab9_pct","volume_pct","area_pct")
SEED=1332
def take(rows,**match):
    return [r for r in rows if all(r.get(k)==v for k,v in match.items())]
def med(x):return float(np.median(x)) if len(x) else None
def csvout(name,rows):
    keys=list(dict.fromkeys(k for r in rows for k in r))
    with (OUT/name).open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)

@lru_cache(None)
def result(site,k,j):
    assert DONE.is_file()
    return read(stored(site,k,j))
def check_old(ref,r):
    if "error" in ref or "error" in r:
        assert ref.get("error")==r.get("error")
        return None
    x=abs(array(ref["scanner_from_atlas"])-array(r["scanner_from_atlas"])).max()
    return float(x)
def detail(k,site,m,r):
    row=dict(id=k,site=site,model=m,valid=int("error" not in r),error=r.get("error",""),
        flags="|".join(r.get("diagnostics",{}).get("flags",[])))
    row["review"]=int(bool(row["flags"] or row["error"]))
    return row
def paired_delta(rows,key):
    groups={m:{r["id"]:r[key] for r in take(rows,model=m) if r.get(key) is not None} for m in PAIR}
    overlap=sorted(set(groups["C"]) & set(groups["C2"]))
    d=array([groups["C2"][i]-groups["C"][i] for i in overlap])
    n=len(d)
    if not n:return {"n":0}
    # Same indices across variables on the same participants; median of paired differences.
    boots=np.random.default_rng(SEED).integers(n,size=(10000,n))
    ci=np.percentile(np.median(d[boots],axis=1),[2.5,97.5])
    return dict(n=n,median=med(d),ci95=list(ci),mean=d.mean(),
                lower=int((d< -1e-6).sum()),higher=int((d>1e-6).sum()))
def cross(rows):
    old={r['id']:r["joint"] for r in take(rows,model="C")}
    new={r['id']:r["joint"] for r in take(rows,model="C2")}
    assert set(old)==set(new) and len(old)==len(take(rows,model="C"))
    win=sorted(k for k in old if not old[k] and new[k])
    loss=sorted(k for k in old if old[k] and not new[k])
    n=len(win)+len(loss)
    p=float(binomtest(len(win),n,p=.5,alternative="two-sided").pvalue) if n else 1.
    return dict(gained=win,lost=loss,both=sum(bool(old[k] and new[k]) for k in old),
                neither=sum(not old[k] and not new[k] for k in old),n=len(old),exact_p=p)
def summarize(rows,reg=True):
    ks=REG_KEYS+REPEAT_KEYS if reg else ROI_KEYS
    out={}
    for m in dict.fromkeys(r["model"] for r in rows):
        sub=take(rows,model=m)
        assert len(sub)==len({r["id"] for r in sub})
        w=take(sub,valid=1)
        stats=dict(n=len(sub),valid=len(w),failed=[r["id"] for r in sub if not r["valid"]],
                   review=sum(r["review"] for r in sub))
        for k in ks:
            vals=[r[k] for r in w if r.get(k) is not None]
            if vals:
                stats[k]=dict(median=med(vals),p90=float(np.percentile(vals,90)),
                    worst=float(min(vals) if k.endswith("_pct") else max(vals)),n=len(vals))
        if reg:
            stats.update(passed=sum(r["joint"] for r in sub),pass_angle=sum(r["angle_deg"]<=5 for r in w),
                pass_offset=sum(r["normal_offset_mm"]<=3 for r in w),missed=sum(not r["joint"] and not r["review"] for r in sub))
        out[m]=stats
    out["paired"]={k:paired_delta(rows,k) for k in ks if any(k in r for r in rows)}
    if reg:out["joint"]=cross(rows)
    return out
def prior(site,k):
    group="original" if site=="SNSX" else "external"
    f=read(EXT/"results/predictions"/group/(k+".json"))
    assert f["id"]==k and f["packet_sha256"]==result(site,k,1)["input_sha"]
    np.testing.assert_allclose(perturbation(k,1),f["geometry"]["scanner_from_native"],atol=1e-7)
    return f["models"]
def human(site,k):
    f=ROOT/"data/ds004470"/(k+"_afids.fcsv") if site=="SNSX" else EXT/"data/reference"/(k+".fcsv")
    actual=points(perturbation(k,1),landmarks(f))
    return actual,acpc_transform(actual)
def auto(site,k):
    f=read(WORK/"alignment/test"/(k+".json"))
    assert f["site"]==site and f["split"]=="test" and f["diagnostics"]["kind"]=="full3D_MI_mni"
    assert f["teacher_sha"]==sha(HERE/"teacher.py")
    return perturbation(k,1)@require_rigid(f["native_from_atlas"]),f['flags']
def repeat(site,k,tag):
    ts=[]
    for j in range(3):
        z=result(site,k,j)["models"][tag]
        if "error" in z:return {"repeat_valid":0}
        ts.append(PLAN.transform(np.linalg.inv(perturbation(k,j))@require_rigid(z["scanner_from_atlas"])))
    pairs=[compare(u,v) for u,v in itertools.combinations(ts,2)]
    return dict(repeat_valid=1,repeat_deg=med([p["angle_deg"] for p in pairs]),
                repeat_center_mm=med([p["center_mm"] for p in pairs]),repeat_offset_mm=med([p["normal_offset_mm"] for p in pairs]))
def alignment(site,k,chosen):
    raw=result(site,k,1)["models"]
    methods={"C":"C","C2-T":"T","C2":chosen}
    if site in MANUAL:
        prev=prior(site,k)
        legacy=check_old(prev["C"],raw["C"])
        methods={"A":"A",**methods}
        actual,ref=human(site,k)
        bad=[]
    else:
        actual=None
        ref,bad=auto(site,k)
    rows=[]
    for m,tag in methods.items():
        r=prev["A"] if tag=="A" else raw[tag]
        a=detail(k,site,m,r)
        a.update(joint=0,reference="AFIDs" if actual is not None else "MNI-3D-MI",reference_flags="|".join(bad))
        if m=="C" and site in MANUAL:a["old_max_matrix_delta"]=legacy
        if a["valid"]:
            M=require_rigid(r["scanner_from_atlas"])
            a.update(compare(PLAN.transform(M),PLAN.transform(ref)))
            a["joint"]=int(a["angle_deg"]<=5 and a["normal_offset_mm"]<=3)
            if actual is not None:a.update(metrics(M,actual,ref))
        if site in NEW:a.update(repeat(site,k,tag))
        rows.append(a)
    return rows
def targets(site,k,chosen):
    from targeting.regions import groups
    from targeting.score_roi import inclusion
    from targeting.compact import same_rank
    from targeting.extension_score import reference,slab9
    from targeting import reference_roi
    plans=read(TGT/"results/template_plans.json")
    raw=result(site,k,1)
    if site=="Chu":
        old=read(TGT/"work/validation_v1"/k/"C.json")
        assert old["scout_sha"]==raw["input_sha"]
        legacy=check_old(old["registration"],raw["models"]["C"])
        meta,frames,centroids,voxels=reference(k,read(TGT/"extension_score_sources.json"))
        true=points(frames["primary"],centroids)
        xyz=points(frames["primary"],voxels)
        tasks=["hippocampus"]
    else:
        old=read(TGT/"work/virtual"/k/"simulator.json")
        assert site=="CoBrA" and old["packet_sha256"]==raw["input_sha"]
        tasks=list(plans)
    rows=[]
    for key in tasks:
        if site=="CoBrA":
            g=reference_roi.reference(k,key)
            F,ok=reference_roi.ref_geometry(k,g)
            xyz=points(F,g["ijk"][ok])
            true=np.vstack([xyz[g["side"][ok]==j].mean(0) for j in (0,1)])
        tmpl=plans[key]
        parts=groups(tmpl)
        assert len(parts)==2
        for m,tag in {"C":"C","C2-T":"T","C2":chosen}.items():
            r=raw["models"][tag]
            z=detail(k,site,m,r)
            z["target"]=key
            if site=="Chu" and m=="C":z["old_max_matrix_delta"]=legacy
            if z["valid"]:
                M=require_rigid(r["scanner_from_atlas"])
                stack=Stack.from_plan(tmpl).transform(M)
                assert stack.thickness==1 and stack.gap==0 and stack.count>=9
                estim=np.vstack([points(M,a.mean(0)) for a in parts])
                residual=true-estim
                errors=np.linalg.norm(residual,axis=1)
                # Pick the slice on the projected template alone. Labels only enter scoring.
                i=same_rank(stack,[points(M,p) for p in parts])
                hist=inclusion(stack,xyz)[0]
                z.update(center_mm=errors.mean(),left_mm=errors[0],right_mm=errors[1],
                         normal_abs_mm=np.mean(abs(residual@stack.n)),volume_pct=100*hist.sum()/len(xyz),
                         preview=i+1,slab9_pct=slab9(hist,i,len(xyz)),area_pct=100*hist[i]/max(hist.max(),1))
            rows.append(z)
    return rows
def score():
    frozen=verify()
    selected=frozen["selected"]
    reg,roi=[],[]
    for site,k,j,_ in packets():
        if j!=1:continue
        if site in MANUAL+NEW:
            reg+=alignment(site,k,selected)
        else:roi+=targets(site,k,selected)
    assert len(reg)==60*4+26*3 and len(roi)==(18+25)*3
    summary={"version":frozen["version"],"selected":selected,"freeze":sha(LOCK),"committed":sha(DONE)}
    summary.update({site:summarize(take(reg,site=site)) for site in MANUAL+NEW})
    news=[r for r in reg if r["site"] in NEW]
    summary["IXI_UCLA"]=summarize(news)
    summary["pseudo_reference_qc"]=[r["id"] for r in news if r["reference_flags"] and r["model"]=="C"]
    summary["Chu"]=summarize(take(roi,site="Chu"),False)
    cobra=take(roi,site="CoBrA")
    summary["CoBrA"]={k:summarize(take(cobra,target=k),False) for k in sorted({r["target"] for r in cobra})}
    summary["replay_matrix_max"]=max(r["old_max_matrix_delta"] for r in reg+roi if r.get("old_max_matrix_delta") is not None)
    assert summary["SNSX"]["C"]["passed"]==17 and summary["LHSCPD"]["C"]["passed"]==8
    assert summary["SNSX"]["A"]["passed"]==11 and summary["LHSCPD"]["A"]["passed"]==11
    assert summary["replay_matrix_max"]<.001
    assert abs(summary["Chu"]["C"]["center_mm"]["median"]-3.0910)<.005
    assert abs(summary["Chu"]["C"]["slab9_pct"]["median"]-32.2509)<.005
    criteria={"external_gain":summary["LHSCPD"]["C2"]["passed"]>summary["LHSCPD"]["C"]["passed"],
              "SNSX_drop_at_most_one":summary["SNSX"]["C2"]["passed"]>=summary["SNSX"]["C"]["passed"]-1,
              "Chu_increase_at_most_half_mm":summary["Chu"]["C2"]["center_mm"]["median"]<=summary["Chu"]["C"]["center_mm"]["median"]+.5}
    summary.update(criteria=criteria,preferred="C2" if all(criteria.values()) else "C")
    csvout("alignment.csv",reg)
    csvout("targets.csv",roi)
    write_json(OUT/"individual.json",dict(registration=reg,targets=roi))
    write_json(OUT/"summary.json",summary)
    for k in ("LHSCPD","SNSX","IXI_UCLA",*NEW):
        t=summary[k]
        print(k,[(m,t[m]["passed"],round(t[m]["angle_deg"]["median"],3),round(t[m]["normal_offset_mm"]["median"],3)) for m in ("A","C","C2-T","C2") if m in t])
    for k in PAIR:
        print("Chu",k,summary["Chu"][k]["center_mm"],summary["Chu"][k]["slab9_pct"])
    print("Demo preference",summary["preferred"],criteria)
if __name__=="__main__":score()
