"""Check the archived study without altering any scores, model weights or scans."""
import argparse,csv
import numpy as np
import nibabel as nib
from geometry import read_json,points,require_rigid
from fetch_data import digest
from . import HERE,agent,experiment as exp,replay
from .sources import SUBJECTS,scout_file,DATA
from .build_view import OUTPUT

def rows(stem):
    with (exp.OUT/(stem+".csv")).open(encoding="utf-8-sig",newline="") as h:
        return list(csv.DictReader(h))

def check_grid(file,plan,ref):
    vol=nib.load(file)
    assert list(vol.shape)==plan["matrixColumnsRowsSlices"] and vol.shape[-1]==ref["count"]
    assert ref["preview"]==plan["preview"]
    np.testing.assert_allclose(vol.affine,plan["voxelColumnRowLayerToScannerRAS"],atol=2e-5,rtol=0)
    w,h,n=vol.shape
    xyz=points(vol.affine,np.array([[(w-1)*.5,(h-1)*.5,k] for k in range(n)]))
    for obj in (plan,ref):
        assert obj["simulationOnly"] and [v["number"] for v in obj["slices"]]==list(range(1,n+1))
        assert 1<=obj["preview"]<=n
        np.testing.assert_allclose(xyz,[v["centerRAS"] for v in obj["slices"]],atol=3e-5,rtol=0)
        np.testing.assert_allclose(xyz*[-1,-1,1],[v["centerLPS"] for v in obj["slices"]],atol=3e-5,rtol=0)
    a=np.asarray(vol.dataobj)
    assert np.all(np.isfinite(a)) and np.ptp(a)>0
    return n

def check_archive():
    assert (exp.RUN/"freeze.json").is_file() and (HERE/"model/midline_freeze.json").is_file()
    lock=exp.freeze()
    midlock=replay.freeze()
    manifest=read_json(exp.RUN/"manifest.json")
    expected={f"{s}/{k}/prediction.json" for s in SUBJECTS for k in exp.tasks(s)}
    assert set(manifest)==expected and len(expected)==27 and len(SUBJECTS)==7
    scans=slices=0
    for s in SUBJECTS:
        f=scout_file(s)
        sim=read_json(f.with_name("simulator.json"))
        assert sim["packet_sha256"]==digest(f)
        assert np.linalg.norm(require_rigid(sim["scanner_from_file"])[:3,3])<.95
        with np.load(f,allow_pickle=False) as d:
            assert set(d.files)=={"pixel_to_scanner","images"} and d["images"].shape==(3,161,161)
            m=d["pixel_to_scanner"]
            np.testing.assert_allclose(m@np.array([80.,80.,0.,1.]),[[0.,0.,0.,1.]]*3,atol=1e-6)
            normals=m[:,:3,2]
            normals=normals/np.linalg.norm(normals,axis=1)[:,None]
            np.testing.assert_allclose(normals@normals.T,np.eye(3),atol=1e-6)
        for t in exp.tasks(s):
            rel=f"{s}/{t}/prediction.json"
            file=exp.RUN/rel
            assert digest(file)==manifest[rel]
            p=read_json(file)
            assert (p["lock"],p["id"],p["task"],p["initial_packet_sha"])==(lock,s,t,digest(f))
            assert [p[b]["observations"] for b in ("base","strict","local")]==[3,3,12]
            with np.load(file.with_name("observed.npz"),allow_pickle=False) as h:
                assert list(h["signal"].shape)==p["request"]["virtual"]["matrixColumnsRowsSlices"]
                assert np.isfinite(h["signal"]).all() and h["signal"].shape[-1]==9
            for b in ("base","strict","local"):
                q=p[b]["plan"]
                assert all(q[k]==p["base"]["plan"][k] for k in ("fov","count","thickness","gap"))
                stack=agent.stack_from_export(q)
                np.testing.assert_allclose(stack.centers(),[r["centerRAS"] for r in q["slices"]],atol=2e-5,rtol=0)
                if b=="strict":continue
                assert q==read_json(file.with_name(b+"_plan.json"))
                for name in (("T1","T2") if s.startswith("chu") else ("T1",)):
                    plan=q if name=="T1" else read_json(file.with_name(b+"_T2_plan.json"))
                    slices+=check_grid(file.with_name(b+"_"+name+".nii.gz"),plan,q)
                    scans+=1
    print("Verified",len(SUBJECTS),"isocenter scouts,",len(manifest),"locked plans,",scans,"volumes,",slices,"slice centers")
    for site,subjects in replay.SITES.items():
        for s in subjects:
            for trial in ((0,1,2) if site=="snsx" else (1,)):
                p=read_json(replay.STORE/site/s/f"pose-{trial}"/"result.json")
                assert p["lock"]==midlock and p["id"]==s and p["trial"]==trial
    print("Midline models and 100 archived pose records verified")

def check_tables():
    items=rows("targets")
    assert len(items)==27 and len(set((p['subject'],p['structure']) for p in items))==27
    worse=[(r["subject"],r["structure"]) for r in items if float(r["local_center_mm"])>=float(r["base_center_mm"])-1e-4]
    assert worse==[("cobra-1","thalamus")]
    assert sum(int(p["strict_matched"])>0 for p in items)==8
    assert min(float(p["base_coverage"]) for p in items)>99.98 and min(float(p["local_coverage"]) for p in items)==100
    a=rows("article_windows")
    assert len(a)==18 and len({(v['mode'],v['panel']) for v in a})==18
    for r in a:
        key="hippocampus" if r["sub"]=="chu-12" else "thalamus"
        plan=read_json(exp.RUN/r["sub"]/key/(r["mode"]+"_plan.json"))
        assert plan["preview"]==int(r["preview_number"]) and int(r["planned_count"])==plan["count"]
        assert float(r["stack_support_pct"])>=99.99
        if r["panel"]=="2f" and r["mode"]=="local":
            assert (int(r["preview_number"]),int(r["nearest_number"]))==(19,18)
            assert abs(float(r["preview_center_distance_mm"])-1.30)<.005
    trials=rows("midline")
    for site,total,before,after in [("snsx",20,17,20),("lhsc",40,8,13)]:
        keep=[p for p in trials if p["site"]==site and p["trial"]=="1" and p["initial"]=="C"]
        assert len(keep)==total
        for field,count in (("base_pass",before),("local_pass",after)):
            assert sum(float(p[field] or 0) for p in keep)==count
    assert len(rows("stability"))==27 and len(rows("compact"))==243
    print("Checked denominators, paper windows, control comparisons and all reported failures")
    text=OUTPUT.read_text(encoding="utf8")
    assert text.count("__LIVE_KEY__")==1 and "__DATA__" not in text and "<script src=" not in text
    print("Offline page present with embedded data")

def check_extension(inputs):
    from .extension import ORDERED,VALIDATION,EXAMPLES,MODELS,STORE,lock
    from .rank import rerank
    from .extension_fetch import files
    from .extension_view import CACHE
    from scipy.stats import binomtest
    assert (STORE/"design.json").exists() and (STORE/"manifest.json").exists()
    signature=lock()
    hashes=read_json(STORE/"manifest.json")
    assert set(hashes)=={s+"/"+k+".json" for s in ORDERED for k in MODELS}
    assert len(VALIDATION)==18 and not set(EXAMPLES).intersection(VALIDATION)
    plans=read_json(exp.OUT/"template_plans.json")
    results=[r for r in rows("extension") if r["variant"]=="primary"]
    assert len(results)==40
    meta=rows("extension_geometry")
    assert len(meta)==20 and all(float(m["label_support_in_T2_pct"])==100. for m in meta)
    summary=read_json(exp.OUT/"extension_summary.json")
    data=read_json(CACHE)
    assert set(data["cases"])==set(VALIDATION) and data["summary"]==summary
    for s in ORDERED:
        if inputs:
            for phase in ("predict","score"):
                expected=read_json(HERE/("extension_"+phase+"_sources.json"))
                for f in files(s,phase):assert digest(f)==expected[f.name]
        for k in MODELS:
            key=s+"/"+k+".json"
            path=STORE/key
            assert digest(path)==hashes[key]
            p=read_json(path)
            assert p["design"]==signature and p["subject"]==s and p["model"]==k
            assert p["scout_sha"]==digest(path.with_name("scout.npz"))
            r=next(v for v in results if v["subject"]==s and v["model"]==k)
            base=p["base"]["plan"]
            alt=rerank(plans["hippocampus"],p["registration"],base)
            assert alt=={**base,"preview":int(r["rerank_preview"])}
            for name in ["base","local","strict"]:
                assert p[name]["plan"]["preview"]==int(r[name+"_preview"])
            if s in VALIDATION:
                entry=data["cases"][s]["views"][k]
                assert float(r["change_mm"])==entry["metrics"]["change_mm"]
                assert set(entry["images"])=={"base","rerank","local"}
    for k in MODELS:
        obs=[v for v in results if v["model"]==k and v["subject"] in VALIDATION and v["cohort"]=="validation"]
        assert len(obs)==18
        def vec(metric):return np.array([float(v[metric]) for v in obs])
        delta=vec("local_center_mm")-vec("base_center_mm")
        np.testing.assert_allclose(delta,vec("change_mm"),atol=1e-9)
        for b in ["base","local","strict"]:
            np.testing.assert_allclose(vec(b+"_center_mm"),(vec(b+"_left_mm")+vec(b+"_right_mm"))/2)
        better,worse=int(sum(delta<-.0001)),int(sum(delta>.0001))
        a=summary[k]["primary"]
        assert (better,worse)==(a["better"],a["worse"])
        assert (better,worse)==((11,7) if k=="C" else (12,3))
        assert abs(binomtest(better,better+worse).pvalue-a["exact_p"])<1e-10
        assert abs(float(np.median(delta))-a["median_change_mm"])<1e-8
        if k=="C":assert sum(vec("rerank_slab9_pct")>vec("local_slab9_pct"))==16
        else:
            assert {v["subject"] for v in obs if not float(v["local_volume_pct"])}=={"chu-06"}
            assert {v["subject"] for v in obs if not float(v["local_slab9_pct"])}=={"chu-05","chu-06"}
            assert round(float(next(v["local_volume_pct"] for v in obs if v["subject"]=="chu-05")),1)==15.5
    for r in read_json(exp.OUT/"histograms.json"):
        p=read_json(exp.RUN/r["sub"]/r["target"]/"prediction.json")
        alt=rerank(plans[r["target"]],p["registration"],p["base"]["plan"])
        assert alt["preview"]==r["rerank"] and alt["slices"]==p["base"]["plan"]["slices"]
    print("Verified 40 additional predictions, 18-person paired analyses, all 67 area rankings and failure counts")

if __name__=="__main__":
    if not __debug__:raise RuntimeError("Run without -O to check assertions")
    p=argparse.ArgumentParser()
    p.add_argument("--inputs",action="store_true",help="Also read and SHA-256 all public NIfTI, MINC and figure inputs")
    opt=p.parse_args()
    if opt.inputs:
        d=read_json(HERE/"public_inputs.json")
        for file,sig in d["sha256"].items():
            if digest(DATA/file)!=sig:raise RuntimeError("Changed study input "+file)
        print("Verified",len(d["sha256"]),"original files")
    check_archive()
    check_tables()
    check_extension(opt.inputs)
