"""Extra position-repeatability experiment. Not extra subjects or test-time averaging."""
import io
import numpy as np
from geometry import array,read_json,write_json,points,angle
from simulate import Scanner,seed_for,perturbation
from infer import solve
from . import agent,HERE,regions
from .experiment import SUBJECTS,RUN,OUT,tasks,freeze
from .sources import scanner
from .scanner import observe
from .score_midline import write_rows

ARCHIVE=HERE/"work"/"repeat"
def predict():
    plans=read_json(OUT/"template_plans.json")
    lock=freeze()
    for sub in SUBJECTS:
        dest=ARCHIVE/(sub+".json")
        if dest.is_file():
            assert read_json(dest)['lock']==lock
            continue
        raw=scanner(sub,0)
        subject={"lock":lock,"poses":{}}
        for trial in (0,2):
            sim=Scanner(raw.image,perturbation(sub,trial)@raw.voxel_to_scanner)
            first=sim.scout(seed_for(sub,trial))
            with io.BytesIO() as f:
                np.savez(f,**first)
                f.seek(0)
                reg=solve(f,model="calibrated")
            M=reg['scanner_from_atlas']=np.round(reg["scanner_from_atlas"],9)
            rec={}
            for key in tasks(sub):
                plan=plans[key]
                obs=observe(sim,agent.ask(M,plan),seed_for(sub,trial,5075))
                result=agent.prediction(reg,plan,first,obs)
                rec[key]=result
            subject["poses"][str(trial)]=rec
        write_json(dest,subject)
        print("Repeated",sub,flush=True)
        del raw,sim

def score():
    plans=read_json(OUT/"template_plans.json")
    rows=[]
    for sub in SUBJECTS:
        repeated=read_json(ARCHIVE/(sub+".json"))["poses"]
        for key in tasks(sub):
            primary=read_json(RUN/sub/key/"prediction.json")
            triplet=[repeated["0"][key],primary,repeated["2"][key]]
            coarse=np.stack([x.mean(0) for x in regions.groups(plans[key])])
            entry={"subject":sub,"region":key}
            for mode in ("base","local"):
                centroids=[];stacks=[]
                for trial,pred in enumerate(triplet):
                    inv=np.linalg.inv(perturbation(sub,trial))
                    stack=agent.stack_from_export(pred[mode]["plan"]).transform(inv)
                    estimated=(points(array(pred["registration"]["scanner_from_atlas"]),coarse) if mode=="base"
                               else array(pred[mode]["evidence"]["estimated_centroids_RAS"]))
                    centroids.append(points(inv,estimated))
                    stacks.append(stack)
                pairs=[]
                for i,j in [(0,1),(1,2),(0,2)]:
                    p,q=stacks[i],stacks[j]
                    assert np.allclose(p.fov,q.fov) and p.count==q.count and p.thickness==q.thickness
                    pairs.append([np.linalg.norm(centroids[i]-centroids[j],axis=1).mean(),
                            np.linalg.norm(p.center-q.center),angle(p.n,q.n,True),
                            np.linalg.norm(p.centers()[p.preview-1]-q.centers()[q.preview-1])])
                for k,v in zip(["target_center_mm","fov_center_mm","normal_deg","preview_center_mm"],np.median(pairs,axis=0)):
                    entry[mode+"_"+k]=v
            rows.append(entry)
    write_rows(OUT/"stability.csv",rows)
    stats={}
    for key in tasks("cobra-1"):
        obs=[x for x in rows if x["region"]==key]
        stats[key]={"subjects":len(obs)}
        for m in ("base","local"):
            stats[key][m]={n:np.median([x[m+"_"+n] for x in obs]) for n in ["target_center_mm","fov_center_mm","normal_deg","preview_center_mm"]}
        print(key,np.round([list(stats[key][m].values()) for m in ("base","local")],2))
    write_json(OUT/"stability.json",stats)
if __name__=="__main__":
    predict()
    score()
