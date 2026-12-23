"""Participant-level partition. The two independent test sets never contribute to fitting."""
import argparse,hashlib
from collections import Counter
from . import DATA,HERE,ROOT,MAN,WORK,load,save,sha
from . import ixi,leipzig
from generalize.cohort import participants as old_subjects,path as old_file
from generalize import HERE as PRIOR,WORK as OLD
import nibabel as nib,numpy as np
FIELDS={"SNSX":7,"UCLA":3,"Guys":1.5,"HH":3,"IOP":1.5,"LEI":7}
TRAIN=MAN/"development_people.json"
ALL=MAN/"subjects.json"
def order(s):return hashlib.sha256(("BME1332-A-B-C-v3.0/"+s).encode()).digest()
def detail(k,site,split,c,origin):
    return dict(id=k,site=site,field_T=FIELDS[site],split=split,contrast=c,origin=origin)
def rowpath(d):
    k,c=d["id"],d["contrast"]
    if d["origin"]=="prior":return old_file(d)
    if d["origin"]=="ixi":return ixi.file(k,c)
    if d["origin"]=="leipzig":return leipzig.file(k,c)
    raise ValueError("Unknown participant source")
def label(d):return d["id"]+"_"+d["contrast"]
def prior():
    fit=load(PRIOR/"models/training.json")
    good={k for v in fit["sites"] for k in v["ids"]}
    rows=old_subjects(("snsx","ixi","ucla"))
    out=[detail(x["id"],x["site"],x["split"],"T1","prior") for x in rows if x["split"]=="valid" or x["id"] in good]
    assert Counter(x["split"] for x in out)=={"train":92,"valid":26}
    for x in out:
        a=load(OLD/"alignment"/x["split"]/(x["id"]+".json"))
        assert a["split"]==x["split"] and sha(rowpath(x))==a["source_sha"]
    save(TRAIN,out,True)
    print("Prior development",len(out),flush=True)
def split():
    people=load(TRAIN)
    history=load(PRIOR/"cohort.json")
    protected={z["id"] for z in history["records"]}
    protected|=set(load(ROOT/"protocol.json")["held_out"])
    protected|=set(load(ROOT/"external/frozen.json")["external_ids"])
    protected|=set("chu-%02d"%i for i in range(1,21))|set("cobra-"+str(i) for i in range(1,6))|{"prisma-01"}
    contents={c:ixi.cat(c)[:465] for c in ixi.TAR}
    assert all(len(x)==465 for x in contents.values())
    idx={c:{r["id"]:r["site"] for r in x} for c,x in contents.items()}
    assert all(len(idx[c])==len(contents[c]) for c in contents)
    matched={i:s for i,s in idx["T1"].items() if all(j.get(i)==s for j in idx.values())}
    cases=people.copy()
    for r in people:
        if r["id"] in matched:
            cases.extend(detail(r["id"],r["site"],r["split"],c,"ixi") for c in ("T2","PD"))
    for site in ixi.SITES:
        pool=sorted((i for i,s in matched.items() if s==site and i not in protected),key=order)
        print(site,len(pool),"unseen, all three contrasts")
        assert len(pool)>=12
        for k in pool[:12]:cases.extend(detail(k,site,"reg",c,"ixi") for c in ("T1","T2","PD"))
    for u in leipzig.setup():
        cases.append(detail(u["id"],"LEI","reg",u["contrast"],"leipzig"))
    ids={s:{a["id"] for a in cases if a["split"]==s} for s in ("train","valid","reg")}
    assert len(ids["reg"])==58 and not ids["reg"]&protected
    assert set.union(*ids.values())==set(a["id"] for a in cases)
    assert len(set.union(*ids.values()))==sum(len(t) for t in ids.values())
    assert len(set(label(r) for r in cases))==len(cases)
    save(ALL,dict(inputs=cases,participants={k:sorted(v) for k,v in ids.items()},historical_protected=sorted(protected),
        ixi_index={c:sha(ixi.index_path(c)) for c in contents},note="No training or development subject may enter either test. Within IXI sample 12 previously unused people per center from complete T1/T2/PD pairs, fixed hash order."),True)
    print(Counter((q['split'],q['contrast']) for q in cases))
def records(split,only_t1=False):
    rows=load(TRAIN) if only_t1 else load(ALL)["inputs"]
    return [x for x in rows if x["split"]==split]
def input_array(d):
    f=rowpath(d);obj=nib.load(f)
    if d["origin"]!="prior":assert sha(f)==load(f.with_suffix(".sha.json"))["sha"]
    if len(obj.shape)!=3 or obj.header.get_xyzt_units()[0]!="mm":raise ValueError("Check scan geometry "+label(d))
    v=np.asanyarray(obj.dataobj,dtype=np.float32)
    if not np.isfinite(v).all() or v.max()<=0:raise ValueError("Check intensity "+label(d))
    return v,obj.affine
def audit():
    sigs={z["sha"] for z in load(PRIOR/"cohort.json")["records"]}
    sigs|=set(load(ROOT/"external/results/split-audit.json")["sha256_by_subject"].values())
    sigs|={load(f)["geometry"]["sha256"] for f in (ROOT/"external/results/predictions/external").glob("sub-*.json")}
    sigs|=set(load(ROOT/"targeting/extension_predict_sources.json").values())
    sigs|=set(load(ROOT/"targeting/public_inputs.json")["sha256"].values())
    sigs.add(load(PRIOR/"results/real_scout.json")["check"]["native_T1_sha256"])
    logs=[]
    for r in load(ALL)["inputs"]:
        p=rowpath(r)
        s=sha(p)
        if r['origin']!='prior':assert s==load(p.with_suffix(".sha.json"))["sha"]
        if r["split"]=="reg":assert s not in sigs
        im=nib.load(p)
        assert im.header.get_xyzt_units()[0]=="mm" and len(im.shape)==3
        logs.append(dict(**r,sha=s,shape=list(im.shape),pitch=np.linalg.norm(im.affine[:3,:3],axis=0),native_affine=im.affine))
    assert len(logs)==len(set(t['sha'] for t in logs))
    save(MAN/"images.json",logs,True)
    print("Audit",len(logs),"unique images. No overlaps with earlier releases in the registration test.")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("op",choices=("prior","split","audit"));args=p.parse_args()
    {"prior":prior,"split":split,"audit":audit}[args.op]()
