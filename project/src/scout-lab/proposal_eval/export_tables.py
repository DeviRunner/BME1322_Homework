"""Explicit release allowlist. Never ships original MRI, local mask volumes or rater edits."""
from pathlib import Path
from shutil import copyfile
import hashlib
from .acquire import DATA,OUT,ROOT
BASE=Path(__file__).resolve().parent
DEST=ROOT.parent/'results/proposal'
STATS=['verify_results.py','fov_stats.py','semantic_stats.py','human_box.py','plots.py']
OUTFILES=['afid_to_plan.csv','B_seal.json','by_pose.csv','fit_seal.json','fov.csv','fov_edges.csv',
      'fov_flags.csv','fov_paired_tests.csv','fov_summary.csv','full_reference.json','language.json',
      'language_cases.csv','language_classes.csv','nfbs_verification.csv','nfbs_verification.json',
      'plans.json','plans_seal.json','reader_key.csv','reference.json','repeat.csv','repeat_summary.csv',
      'score_seal.json','semantic_predictions.csv','semantic_seal.json','support_seal.json']
DATAFILES=['split.json','acquisition.json','atlas.json','calibration.json','fov_lock.json','nfbs.json',
     'intent_lr.json','prompts.csv','semantic_lock.json','scout_support.json','shape.json']
def main():
    items=[(BASE,f) for f in STATS]+[(OUT,f) for f in OUTFILES]+[(DATA,f) for f in DATAFILES]
    for group in ['A','B']:items.extend((OUT,'blind/'+name+'_'+group+ext) for name,ext in [('fov','.csv'),('semantic','.csv'),('language','.html')])
    for source,file in items:
        p=DEST/file;p.parent.mkdir(parents=True,exist_ok=True)
        if file.startswith('blind/') and file.endswith('.csv') and p.exists():
            if p.read_bytes()!=(source/file).read_bytes():raise RuntimeError('Do not replace reader work in '+str(p))
            continue
        copyfile(source/file,p)
    manifest=[hashlib.sha256((DEST/f).read_bytes()).hexdigest()+'  '+f for _,f in items]
    (DEST/'SHA256SUMS.txt').write_text('\n'.join(sorted(manifest))+'\n',encoding='utf8',newline='\n')
    print(len(items),'reproducibility files',DEST)
if __name__=='__main__':main()
