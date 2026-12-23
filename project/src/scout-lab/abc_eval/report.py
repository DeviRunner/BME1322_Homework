"""Compile a local single-file Chinese results explorer. All metrics come from signed measurements."""
from . import HERE,ROOT,MAN,WORK,OUT,MODELS,load,save,sha,sign,verify_files,read
from .render import media_root,image_uri
from .cohorts import label,records
from .protocol import verify,GUARD
from .plan_protocol import ROSTER,PROMPTS
from . import render_reg,render_plan
from collections import Counter
from PIL import Image
import argparse,base64,json
VIEWER=HERE/'viewer'
REPORT=ROOT.parent/'Atlas-MRI-ABC.html'
def summary():
    verify();verify_files(load(MAN/'registration_results.json')['files'])
    verify_files(load(MAN/'repeatability.json')['files'])
    verify_files(load(OUT/'diagnostics/reg_evidence.json')['files'])
    rows=[];frames=None
    token=render_reg.version()
    for r in records('reg'):
        obj=load(media_root('registration')/(label(r)+'.json'))
        assert obj['version']==token
        rows.extend(obj['rows'])
        if frames is None:frames=obj['frames']
        assert frames==obj['frames']
    assert len(rows)==456
    a=load(MODELS/'fit.json')['development']
    b=load(MODELS/'cnn/cnn.json')
    holders=Counter((r['site'],r['contrast']) for r in records('train'))
    cards=[dict(site=s,people=sum(1 for u in records('train') if u['site']==s and u['contrast']=='T1'),
                t1=holders[s,'T1'],t2=holders[s,'T2'],pd=holders[s,'PD']) for s in sorted({r['site'] for r in records('train')})]
    rows.sort(key=lambda r:(r['site'],r['id'],r['contrast'],r['trial']))
    return dict(reg=rows,frames=frames,summary=load(OUT/'registration/summary.json'),
           stability=load(OUT/'registration/repeatability.json'),regdiag=load(OUT/'diagnostics/registration.json'),training=cards,fit=a,cnn=b,
           registrationID=sha(MAN/'reg_frozen.json'),registrationSeal=sha(GUARD))
def encode(p):
    return 'data:image/png;base64,'+base64.b64encode(p.read_bytes()).decode('ascii')
def planning():
    from .plan_protocol import checked,LOCK,GUARD as PG
    checked();verify_files(load(MAN/'planning_results.json')['files'])
    verify_files(load(OUT/'paper_planes/display_audit.json')['files'])
    panels=load(OUT/'planning/references.json');views={};items=[]
    roster=load(ROSTER)
    for k,p in panels.items():
        d=OUT/'paper_planes'
        views[k]=dict(paper=encode(d/(k+'_paper.png')),matched=encode(d/(k+'_match.png')),index=p['plane']['index_0'] if p['plane'] else None,
          ncc=p['best']['score'],next=p['second_ncc'],used=p['used'],accepted=p['accepted'],scan=p['volume'],
          doi=p['doi'],figure=p['figure'],tasks=p['tasks'],gap=p['gap'])
    token=render_plan.version();scouts={};actual={}
    for r in roster['rows']:
        scan=r['scan'];obj=load(media_root('planning')/(scan+'.json'))
        assert obj['version']==token
        items.extend(obj['rows'])
        scouts[scan]=obj['scouts']
        if obj['acquired']:actual[scan]=obj['acquired']
    cmds={k:dict(text=r['command'],plane=r['plan']['plane'],basis=r['plan']['basis'],target=r['plan']['target']['name']) for k,r in load(PROMPTS).items()}
    verify_files(load(OUT/'diagnostics/evidence.json')['files'])
    verify_files(load(OUT/'diagnostics/paired_evidence.json')['files'])
    return dict(planningID=sha(LOCK),planningSeal=sha(PG),audit=roster['audit'],casebook=items,reposition=reposition(),
            post=load(OUT/'diagnostics/locked_stacks.json'),retrained=load(OUT/'development/reproduction.json'),
            consistency=load(OUT/'diagnostics/paired_plans.json'),
            planSummary=load(OUT/'planning/summary.json'),scouts=scouts,actual=actual,panels=views,commands=cmds)
def reposition():
    d=OUT/'repeat_plan'
    provenance=load(d/'audit.json')
    assert provenance['archive_sha256']==load(HERE/'release/02-planning-test.json')['sha256']
    assert provenance['source']==sha(HERE/'repeat_plan.py') and provenance['geometry']==sha(HERE/'rescore.py')
    assert provenance['pairs']==sha(d/'pairs.csv') and provenance['summary']==sha(d/'summary.json')
    return load(d/'summary.json')
def build(preview):
    data=summary()
    if not preview:data.update(planning());data['checks']=load(OUT/'checks.json')
    html=read(VIEWER/'index.html')
    include_field=not preview and (MAN/'field_results.json').exists()
    if include_field:
        from . import field_view
        data['extra']=field_view.build(data['frames'])
    if not preview and (MAN/'manual_results.json').exists():
        from . import manual_view
        data['human']=manual_view.build()
    for k in ('style.css','manual.js','field.js','app.js'):
        html=html.replace('<!--'+k+'-->',read(VIEWER/k))
    jsonblob=json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False).replace('<',r'\u003C')
    html=html.replace('<!--DATA-->',jsonblob)
    out=REPORT if not preview else WORK/'report-preview.html'
    tmp=out.with_name(out.name+'.tmp')
    tmp.write_text(html,encoding='utf-8',newline='\n');tmp.replace(out)
    print(out,out.stat().st_size,'bytes',sha(out))
    if not preview:
        save(OUT/'viewer.json',dict(report=sha(out),source=sign([__file__,HERE/'render.py',HERE/'render_plan.py',HERE/'render_reg.py',
                    VIEWER/'app.js',VIEWER/'style.css',VIEWER/'field.js',HERE/'field_view.py',VIEWER/'index.html',
                    HERE/'manual_view.py',VIEWER/'manual.js'])))
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--preview',action='store_true')
    build(parser.parse_args().preview)
