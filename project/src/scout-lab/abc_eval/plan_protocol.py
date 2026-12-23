"""Freeze prompts, person assignments, scoring rules, search code and published-reference matches."""
from datetime import datetime,timezone
from . import ROOT,HERE,MAN,MODELS,OUT,WORK,load,save,sha,sign,verify_files
from .protocol import FROZEN,verify
from .planning_data import ROSTER,audit,uncs,thas,hes
from .panels import INDEX
from .plan_agent import compile_prompts
LOCK=MAN/'planning_frozen.json'
GUARD=MAN/'planning_ready.json'
PROMPTS=MAN/'commands.json'
INPUTS=MAN/'intended_plan_inputs.json'
DIR=WORK/'planned'
def planned_inputs():
    from .ed_roi import INFO,CODES,ed_t2
    from .edinburgh import D,meta
    # Explicitly separate the intended inference cohort and the later availability / label audit.
    roster=[*uncs(),*thas(),*hes()]
    report=audit(roster)
    inputs=[{k:r[k] for k in ('scan','id','study','image','tasks')} for r in roster]
    for n in range(1,11):
        name=f'ED{n:02d}'
        path=ed_t2(n);row=next(r for r in load(INFO) if D/r['name']==path)
        inputs.append(dict(id=name,scan=name+'_T2',study='ED',tasks=list(CODES),
         image=dict(path=path.relative_to(ROOT).as_posix(),member=row,release_md5=meta()[2])))
    assert len(inputs)==79 and len(set(r['id'] for r in inputs))==30
    return inputs
def checked():
    verify()
    s=load(LOCK)
    assert s['registration']==sha(FROZEN)
    verify_files(s['files'])
def freeze():
    if LOCK.exists():checked();return
    assert not DIR.exists()
    verify()
    entries=planned_inputs()
    save(INPUTS,entries,True)
    assert {r['study'] for r in entries}>={'HE','THA','UNC'}
    tables=compile_prompts({k for r in entries for k in r['tasks']})
    save(PROMPTS,tables,True)
    verify_files(load(INDEX)['source'])
    paths=[MAN/k for k in ('intended_plan_inputs.json','paper_planes.json','commands.json','ds005115.json','thalamus.json',
        'unc-transforms.json','unc-T1-mask.json','unc-aligned3.json')]
    paths+=[ROOT/'targeting'/f for f in ('regions.py','rank.py','agent.py','intent.cjs','score_roi.py','observe.py')]
    paths+=[ROOT/'template_plan.cjs']
    paths+=[ROOT/'..'/'atlas-agent'/(f+'.js') for f in ('anatomy','intent','agent','volume','planner','planning-intent','atlas-data','brain-envelope')]
    paths+=[HERE/(f+'.py') for f in ('planning_data','panels','plan_agent','plan_protocol','plan_scores','plan_runner','stats','transforms')]
    if any(r['study']=='ED' for r in entries):
        from .ed_roi import FILES
        paths+=FILES
    save(LOCK,dict(utc=datetime.now(timezone.utc).isoformat(),registration=sha(FROZEN),files=sign(paths),
         registry="79 intended input scans, 30 participants. Computation may proceed on available packets before all remote members arrive. Eligibility requires a complete and verified source plus all task references. No exclusion for predictions or error values. Record missing materials before any scoring.",shared="Use frozen registration B for every strategy. The only patient input is a single 3-plane packet. No ground truth pose or labels are available to the model.",
         prompts="Region, laterality, standard plane and slice thickness only. No individual slice number, orientation value, figure, segmented target or acquisition FOV.",
         conditions="Identity plus three synthetic motions each. Same subject across paired contrasts. The 40 same-person repeat sessions have separate draws.",
         planning=dict(A="Atlas coordinates and nominal preview",B="Reselect the preview from atlas target intersections. FOV and layers unchanged.",
         C="Original three-plane local matching only. If support is insufficient retain A for that target. Correction and preview recomputed from accepted regions only."),
         paper="Only accepted explicit targeting panels. Evaluate the selected slice at the labelled region on the paper plane, screen overlays and angles. Weight tasks within panel, panels within person, no inferential CI on the small paper sample. Use perturbed runs, report identity separately.",
         labels="Per study, mean over poses, contrasts and tasks within a person, then average participants. Coverage of reference voxel centers within actual finite FOV and slab. Selected-plane band of 5 mm versus the densest unrestricted 5 mm band at the same orientation. The recommendation includes FOV clipping. Separate true manual masks, automated masks and drawn contours. Paper target error is RMS signed distance of projected reference points to the recommended plane, within a 2 mm reference band. If empty, project the whole target and flag it.",
         observed="Acquired 28andHe T2 slab midpoint and slice normal from scanner-space NIfTI. Primary descriptive same-session comparison on unperturbed images, secondary stress test. The acquisition midpoint is not a manually designated optimal layer. No cross-session independence or across-individual inference.",
         statistics="Complete paired summaries on each available endpoint with all failed/fallback and uncertain cases retained in accounting. Bootstrap intervals only for studies with multiple distinct subjects."),
         True)
    print("locked",sha(LOCK),len(entries),"images",len(tables),"commands")
if __name__=='__main__':freeze()
