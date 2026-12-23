"""Immutable availability snapshot. Redirect only output paths, never change selection, masks or predictions."""
from . import WORK,MAN,sha,save,load,verify_files
from . import planning_data as data,ed_roi as ed,plan_protocol as protocol,plan_runner as runner,plan_scores as score
from datetime import datetime,timezone

SNAP=WORK/'first_available'
def snapshot():
    protocol.checked()
    assert not protocol.GUARD.exists()
    manifest=SNAP/'manifests'
    data.OUT=SNAP/'results'
    ed.QC=manifest/'ed_alignment.json'
    data.ROSTER=runner.ROSTER=score.ROSTER=manifest/'plan_subjects.json'
    runner.MAN=score.MAN=manifest
    runner.GUARD=score.GUARD=manifest/'planning_ready.json'
    score.DST=data.OUT/'planning'
    if not data.ROSTER.exists():
        data.build(ed=True,available=True)
    cases=load(data.ROSTER)['rows']
    runner.seal(cases)
    print('Missing complete sources',load(runner.GUARD)['unavailable'],flush=True)
    score.main()
    verify_files(load(manifest/'planning_results.json')['files'])
    print('Frozen availability analysis',sha(manifest/'planning_results.json'))

def compare():
    import csv
    def read(path):
        with path.open(encoding='utf-8-sig',newline='') as infile:
            return {tuple(r[k] for k in ('scan','trial','task','method')):r for r in csv.DictReader(infile)}
    verify_files(load(MAN/'planning_results.json')['files'])
    old=SNAP/'manifests'
    verify_files(load(old/'planning_results.json')['files'])
    verify_files(load(old/'planning_ready.json')['files'])
    earlier=read(SNAP/'results/planning/trials.csv')
    later=read(score.DST/'trials.csv')
    assert earlier.keys()<=later.keys() and all(later[k]==v for k,v in earlier.items())
    assert load(old/'planning_ready.json')['protocol']==load(runner.GUARD)['protocol']
    record=dict(protocol=sha(protocol.LOCK),initial_seal=sha(old/'planning_ready.json'),initial_utc=load(old/'planning_ready.json')['utc'],
        initial_unavailable=load(old/'planning_ready.json')['unavailable'],final_unavailable=load(runner.GUARD)['unavailable'],
        initial_rows=len(earlier),final_rows=len(later),all_shared_scores_equal=True)
    print(record)
    save(MAN/'availability_audit.json',record,True)
if __name__=='__main__':
    import sys
    if '--compare' in sys.argv:compare()
    else:snapshot()
