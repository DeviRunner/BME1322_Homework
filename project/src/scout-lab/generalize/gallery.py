"""Post-commit, local-only teaching views. No appearance/plan parameters are learned here."""
from dataclasses import replace
from itertools import combinations
import numpy as np
from geometry import read_json,write_json,Stack,array,require_rigid,compare
from simulate import perturbation,Scanner,native_file
from targeting.graphics import uri,gray
from . import HERE,ROOT,WORK,ART,OUT,DATA
from .study import packets,verify,stored,DONE,EXT
from .collect import sha,read
from .evaluation import MANUAL,NEW,PLAN,human,auto,result

FOLDER=WORK/"gallery"
LAYER=[9,17,25]
def source_file(site,k):
    if site=="SNSX":return native_file(k)
    if site=="LHSCPD":return EXT/"data/images"/(k+".nii.gz")
    return DATA/"T1"/(k+".nii.gz")
def truth(site,k):
    return human(site,k)[1] if site in MANUAL else auto(site,k)[0]
def replay_data(site,k,path,selected):
    dest=FOLDER/(k+".json")
    ref=truth(site,k)
    record=result(site,k,1)
    states={"C":record["models"]["C"],"C2":record["models"][selected],"Ref":{"scanner_from_atlas":ref}}
    f=source_file(site,k)
    if site in MANUAL:
        g="original" if site=="SNSX" else "external"
        expected=read(EXT/"results/predictions"/g/(k+".json"))["geometry"]["sha256"]
    else:expected=read(WORK/"alignment/test"/(k+".json"))["source_sha"]
    assert sha(f)==expected
    with np.load(path,allow_pickle=False) as obj:
        images=obj["images"];mats=obj["pixel_to_scanner"]
    assert images.shape==(3,161,161)
    # All 3 scouts remain unaltered model inputs. Shared display window across planes.
    scouts=[uri(x,quality=93) for x in gray(images)]
    # A second, post-commit acquisition. Three real 5 mm slices at fixed layer numbers
    # from the 33-layer plan. They never serve as registration inputs.
    scanner=Scanner.from_file(f,perturbation(k,1))
    stacks={}
    shots={}
    for tag,r in states.items():
        if "error" in r:continue
        plan=PLAN.transform(require_rigid(r["scanner_from_atlas"]))
        stacks[tag]=dict(n=plan.n,u=plan.u,v=plan.v,center=plan.center)
        frames=[]
        for no in LAYER:
            sample=replace(plan,center=plan.centers()[no-1],count=1,preview=1)
            vol,geo=scanner.scan(sample,pixel_mm=1.)
            np.testing.assert_allclose(geo[:3,3],plan.pixel_grid(1.)[1][:3,3]+(no-1)*plan.thickness*plan.n,atol=1e-6)
            frames.append(vol[:,:,0].T)
        shots[tag]=np.stack(frames)
    display=gray(np.stack(list(shots.values())),percentiles=(.4,99.8))
    for i,t in enumerate(shots):stacks[t]["scans"]=[uri(x,quality=92) for x in display[i]]
    write_json(dest,dict(id=k,site=site,stacks=stacks,scouts=scouts,mats=mats))
def consistency(selected):
    # Supplementary finite-FOV reproducibility. Not an endpoint for model selection.
    from .evaluation import csvout,paired_delta,med
    rows=[]
    for site,k,j,p in packets():
        if j!=1 or site not in NEW:continue
        for key,idx in (("C","C"),("C2",selected)):
            stacks=[]
            for pose in range(3):
                q=result(site,k,pose)["models"][idx]
                if "error" in q:break
                M=np.linalg.inv(perturbation(k,pose))@require_rigid(q["scanner_from_atlas"])
                stacks.append(PLAN.transform(M))
            row=dict(site=site,id=k,model=key,valid=int(len(stacks)==3))
            if len(stacks)==3:
                pairs=[compare(a,b) for a,b in combinations(stacks,2)]
                for metric in ("center_mm","angle_deg","corner_rms_mm","layer_rms_mm","inplane_deg"):
                    row[metric]=med([z[metric] for z in pairs])
            rows.append(row)
    stats={}
    for m in ("C","C2"):
        w=[r for r in rows if r["model"]==m and r["valid"]]
        stats[m]=dict(n=len(w),**{key:med([z[key] for z in w]) for key in ("center_mm","angle_deg","corner_rms_mm","layer_rms_mm","inplane_deg")})
    stats["paired"]={k:paired_delta(rows,k) for k in ("corner_rms_mm","center_mm","angle_deg")}
    csvout("repeatability.csv",rows)
    write_json(OUT/"repeatability.json",stats)
    print("Repeatability",stats["C"],stats["C2"],flush=True)
def make():
    freeze=verify()
    FOLDER.mkdir(exist_ok=True,parents=True)
    consistency(freeze["selected"])
    n=0
    for site,k,j,p in packets():
        if site not in MANUAL+NEW or j!=1:continue
        replay_data(site,k,p,freeze["selected"])
        n+=1
        if n%10==0:print(n,"replay cases",flush=True)
    assert n==86
    write_json(FOLDER/"manifest.json",dict(input=sha(DONE),source=sha(__file__),
        files={k:sha(FOLDER/(k+".json")) for s,k,j,p in packets() if s in MANUAL+NEW and j==1}))
if __name__=="__main__":make()
