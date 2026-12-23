"""Paper-to-scan evaluation. Separate reference recovery, inference and scoring."""
from pathlib import Path
import hashlib, csv, json, datetime, subprocess, sys, os
D=Path(__file__).resolve().parent
LAB=D.parent
PROJECT=LAB.parent
OUT=PROJECT/'results'/'paper_agent'
WORK=D/'work'
FIG=PROJECT/'figures'/'paper_agent'
PDF=PROJECT.parent/'output'/'pdf'/'Atlas-MRI-paper-agent.pdf'
WEB=PROJECT/'Atlas-MRI-paper-agent.html'
for f in [OUT,WORK,FIG,PDF.parent]:f.mkdir(parents=True,exist_ok=True)
def sha(f):
    with Path(f).open('rb')as h:return hashlib.file_digest(h,'sha256').hexdigest()
def digest(txt):return hashlib.sha256(txt.encode('utf8')).hexdigest()
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
def read(f):return json.loads(Path(f).read_text(encoding="utf-8-sig"))
def default(v):
    if hasattr(v,'tolist'):return v.tolist()
    raise TypeError(str(type(v)))
def write(f,obj,once=False):
    text=json.dumps(obj,indent=1,default=default,ensure_ascii=False,allow_nan=False)+'\n'
    p=Path(f);p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists()and once:
        if read(p)!=json.loads(text):raise RuntimeError('Frozen input has changed '+str(p))
        return
    with p.open('x'if once else 'w',encoding='utf8',newline='\n')as h:h.write(text)
def table(f,rows):
    if not rows:raise ValueError(str(f))
    names=list(dict.fromkeys(k for r in rows for k in r))
    with Path(f).open('w',encoding='utf-8-sig',newline='')as h:
        w=csv.DictWriter(h,fieldnames=names)
        w.writeheader(); w.writerows(rows)
def node(rows,mode):
    a=subprocess.run(['node',str(D/'decide.cjs'),mode],input=json.dumps(rows),capture_output=True,encoding='utf8',cwd=LAB)
    if a.returncode:raise RuntimeError(a.stderr[:500])
    return json.loads(a.stdout)
def checkseal(inference=False):
    p=read(OUT/'protocol.json')
    for f,h in p['fixed'].items():
        if inference and f not in p['inference_files']:continue
        if sha(PROJECT/f)!=h:raise RuntimeError('Input changed '+f)
    return p
def run_key(text,src,trial):return f'{text}-{src}-p{trial}'
def scanpath(key):return WORK/'scans'/key
