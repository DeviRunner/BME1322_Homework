"""Determine the split from public table fields alone, without inspecting a T1."""
import argparse,csv,hashlib,collections,math
from .collect import DATA,CAT,HERE,read,dump,sha,SITES
def order(x):
    return hashlib.sha256(("BME1332-C2-fixed-1/"+x).encode()).digest()
def ucla():
    path=DATA/"participants.tsv"
    assert read(DATA/"dataset_description.json")["License"]=="CC0"
    data=list(csv.DictReader(path.open(encoding="utf-8-sig"),delimiter="\t"))
    groups=collections.defaultdict(list)
    for v in data:
        if v["T1w"]!="1" or v["ghost_NoGhost"]!="No_ghost":continue
        if int(v["age"])<18:continue
        groups[v["diagnosis"],v["gender"],v["ScannerSerialNumber"]].append(v)
    result=[]
    for d in ("CONTROL","ADHD","SCHZ","BIPOLAR"):
        for g in ("M","F"):
            for j,serial in enumerate(("35343.0","35426.0")):
                large=(g=="M")==(j==0)
                splits=["train","train","valid"] if large else ["train","test"]
                # Alternate the split of the one held-out participant across strata.
                if (g=="F")^(d in ("ADHD","SCHZ")):
                    splits[-1]="test" if large else "valid"
                a=sorted(groups[d,g,serial],key=lambda r:order(r["participant_id"]))
                assert len(a)>=len(splits)
                for v,split in zip(a,splits):
                    sub=v["participant_id"]
                    result.append(dict(id="ucla-"+sub[4:],site="UCLA",name=f"{sub}/anat/{sub}_T1w.nii.gz",
                        split=split,age=int(v["age"]),sex=g,group=d,device=serial.split('.')[0]))
    assert len(result)==40
    return result
def ixi():
    import xlrd
    t=xlrd.open_workbook(str(DATA/"IXI.xls")).sheet_by_name("Table")
    tags=collections.defaultdict(set)
    for i in range(1,t.nrows):
        r=t.row_values(i)
        sex={1:"M",2:"F"}.get(r[1])
        if not isinstance(r[0],(int,float)) or not r[0] or not sex:continue
        key="IXI%03d"%int(r[0])
        age=math.floor(r[11]) if isinstance(r[11],(float,int)) else None
        if age and 18<=age<100:tags[key].add((sex,age))
    result=[]
    seen=set()
    for site in SITES:
        eligible=[]
        for r in read(CAT):
            if r["site"]!=site or len(tags[r["id"]])!=1 or r["id"] in seen:continue
            seen.add(r["id"])
            sex,age=next(iter(tags[r["id"]]))
            eligible.append(dict(**r,age=age,sex=sex,group="IXI",device=site))
            if len(eligible)==36:break
        if len(eligible)<36:raise ValueError(f"More IXI headers required for {site} ({len(eligible)}/36)")
        eligible.sort(key=lambda r:(r["sex"],r["age"],order(r["id"])))
        for k in range(0,36,6):
            chunk=sorted(eligible[k:k+6],key=lambda v:order(v["id"]))
            for v,split in zip(chunk,["valid","test"]+["train"]*4):
                result.append(dict(**v,split=split))
    assert len(result)==108 and len(seen)==108
    return result
def make(group):
    data={"ucla":ucla,"ixi":ixi}[group]()
    data=sorted(data,key=lambda x:(x['split']!='train',x['split']=='test',x['id']))
    dest=HERE/f"selection_{group}.json"
    if dest.is_file() and read(dest)!=data:raise RuntimeError("Previously frozen sampling plan differs")
    dump(dest,data)
    for site in sorted({v["site"] for v in data}):
        for split in ("train","valid","test"):
            a=[v for v in data if v["split"]==split and v["site"]==site]
            print(site,split,len(a),(min(v['age'] for v in a),max(v['age'] for v in a)),collections.Counter(v["sex"] for v in a),collections.Counter(v["device"] for v in a))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("group",choices=["ucla","ixi"])
    make(p.parse_args().group)
