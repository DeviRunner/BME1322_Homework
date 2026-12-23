"""Independent audit, no imports from the production evaluation or analysis.

Use coordinate residuals and a Student probability via the incomplete beta
function. Also checks the paper tables when run beside the original data.
"""
from pathlib import Path
from collections import defaultdict, Counter
from statistics import fmean, stdev
import csv, hashlib, json, math
from scipy.special import betainc, betaincinv

ROOT=Path(__file__).resolve().parent
R=ROOT/"results"
I=ROOT/"inputs"

def data(p):
    with p.open("r",encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))
def load(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))
def eq(x,y):
    assert math.isclose(float(x),float(y),rel_tol=2.e-9,abs_tol=1.e-10),(x,y)
def exact_p(x,y):
    assert math.isclose(float(x),float(y),rel_tol=2.e-8,abs_tol=1.e-30),(x,y)
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def run():
    if not __debug__:raise RuntimeError("Enable assertions")
    manifest=load(I/"provenance.json")
    for name,row in manifest["inputs"].items():
        assert sha(I/name)==row["sha256"]
    full=(ROOT.parent/"indirect_eval/results/trials.csv").exists()
    frozen={}
    old={}
    if full:
        for path,h in manifest["verified_sources"].items():assert sha(ROOT.parent/path)==h
        for row in manifest["inputs"].values():assert sha(ROOT.parent/row["path"])==row["sha256"]
        for r in data(ROOT.parent/"indirect_eval/results/trials.csv"):
            point=lambda key:[float(r[key+"_"+x]) for x in "RAS"]
            tre=math.dist(point("prediction"),point("truth"))
            eq(r["tre"],tre)
            eq(r["within5"],int(tre<=5))
            key=(r["target"],r["cohort"],r["id"],r["method"],int(r["trial"]))
            assert key not in frozen
            frozen[key]=tre
        assert len(frozen)==1800
        old={(r["cohort"],r["id"],r["trial"]):int(r["pass"]) for r in
               data(ROOT.parent/"abc_eval/results/manual/trials.csv") if r["method"]=="B"}
    cells=defaultdict(dict)
    for r in data(I/"people.csv"):
        k,g,m,s=r["target"],r["cohort"],r["method"],r["id"]
        if full:
            z=[frozen[k,g,s,m,t] for t in (1,2,3)]
            eq(fmean(z),r["tre"])
            eq(fmean(int(q<=5) for q in z),r["within5"])
        for stat,scale in (("tre",1),("within5",100)):
            cells["methods",g,k+"_"+stat,m][s]=float(r[stat])*scale
    agg=defaultdict(list)
    for r in data(I/"paired.csv"):
        g,s=r["cohort"],r["id"]
        cond=r["run"]+"_"+r["setting"]
        if cond=="old_t1":continue
        eq(int(float(r["angle_deg"])<=5 and float(r["normal_mm"])<=3),r["acpc_pass"])
        if cond=="old_auto" and full:eq(old[g,s,r["trial"]],r["acpc_pass"])
        fields={"acpc_pass":100*int(r["acpc_pass"]),"pineal_tre":float(r["pineal_agent"])}
        if cond!="old_auto":
            fields["pmj_tre"]=float(r["pmj_agent"])
            for key in ("pineal","pmj"):
                fields[key+"_within5"]=100*int(fields[key+"_tre"]<=5.)
                eq(fields[key+"_within5"],100*int(r[key+"_within5"]))
                if cond=="new_auto" and full:eq(fields[key+"_tre"],frozen[key,g,s,"agent",int(r["trial"])])
        for signal,x in fields.items():
            if cond!="old_auto":agg["controls",g,signal,cond,s].append(x)
            if cond in ("old_auto","new_auto") and signal in ("acpc_pass","pineal_tre"):
                agg["history",g,signal,cond,s].append(x)
    for key,x in agg.items():
        assert len(x)==3
        cells[key[:-1]][key[-1]]=fmean(x)
    assert len(cells)==88
    subjects=data(R/"subject_values.csv")
    bars=data(R/"bar_means.csv")
    tests=data(R/"tests.csv")
    json_result=load(R/"summary.json")
    assert len(bars)==len(json_result["bars"])==88
    assert len(tests)==len(json_result["tests"])==76
    assert len(subjects)==sum(map(len,cells.values()))
    for q in subjects:
        eq(cells[q["scene"],q["cohort"],q["outcome"],q["method"]][q["id"]],q["value"])
    for b,ref in zip(bars,json_result["bars"]):
        for k,x in ref.items():assert b[k]==("" if x is None else str(x))
        x=cells[b["scene"],b["cohort"],b["outcome"],b["method"]]
        assert len(x)==int(b["n"])
        eq(fmean(x.values()),b["mean"])
        eq(stdev(x.values()),b["sd"])
        if b["successes"]:eq(sum(x.values())*.03,b["successes"])
    diffs={(r["key"],r["id"]):r for r in data(R/"paired_differences.csv")}
    assert len(diffs)==2580
    for r,ref in zip(tests,json_result["tests"]):
        for k,x in ref.items():assert r[k]==("" if x is None else str(x))
        group=(r["scene"],r["cohort"],r["outcome"])
        def read(s):
            if "-" not in s:return cells[group+(s,)]
            first,second=s.split("-")
            a,b=read(first),read(second)
            assert a.keys()==b.keys()
            return {k:a[k]-b[k] for k in a}
        a,b=read(r["left"]),read(r["right"])
        assert a.keys()==b.keys()
        d=[]
        for i in a:
            obs=diffs[r["key"],i]
            eq(a[i],obs["left_value"])
            eq(b[i],obs["right_value"])
            d.append(a[i]-b[i])
            eq(d[-1],obs["difference"])
        assert int(r["n"])==len(d)
        df=len(d)-1
        eq(r["df"],df)
        eq(fmean(d),r["delta"])
        eq(stdev(d),r["sd_delta"])
        if stdev(d)<1.e-12:
            assert r["p_raw"]==r["t"]==r["p_holm"]==""
            continue
        se=stdev(d)/math.sqrt(len(d))
        stat=fmean(d)/se
        eq(stat,r["t"])
        eq(stat/math.sqrt(len(d)),r["cohen_dz"])
        exact_p(betainc(df/2,.5,df/(df+stat**2)),r["p_raw"])
        z=betaincinv(df/2,.5,.05)
        width=se*math.sqrt(df*(1/z-1))
        eq(fmean(d)-width,r["ci_t_low"])
        eq(fmean(d)+width,r["ci_t_high"])
    for fam,size in {"P":4,"E":28,"C":40,"H":4,"all":76}.items():
        same=[r for r in tests if r["family"]==fam or fam=="all"]
        assert len(same)==size
        for r in same:
            if not r["p_raw"]:continue
            ps=[float(q["p_raw"]) for q in same if q["p_raw"]]
            p=min(1.,max(v*(size-sum(u<v for u in ps)) for v in ps if v<=float(r["p_raw"])))
            exact_p(p,r["p_holm_all" if fam=="all" else "p_holm"])
    assert len([r for r in tests if not r["p_raw"]])==2
    result=dict(trials_from_coordinates=len(frozen),historical_acpc_trials=len(old),
                native_replay_records=1080,subject_values=len(subjects),paired_differences=len(diffs),
                bars=len(bars),contrasts=len(tests),valid_tests=sum(bool(r["t"]) for r in tests),
                not_estimable=[r["key"] for r in tests if not r["p_raw"]],
                families=dict(Counter(r["family"] for r in tests)),tests_sha256=sha(R/"tests.csv"))
    (R/("audit.json" if full else "portable-check.json")).write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
    print(json.dumps(result))

if __name__=="__main__":run()
