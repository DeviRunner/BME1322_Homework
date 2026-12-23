"""Post-seal contrasts of scanner-origin convention and paired field/protocol. No model selection."""
from . import MAN,HERE,OUT,ROOT,load,save,sha,sign,verify_files
from .field_runner import GUARD,LOCK,DST,verify_design,key,prediction,cases
from .field_source import SOURCE,SETUPS,ORIGINS,CONTRAST,config
from .motion import params,movement
from .reg_scores import M,equiv,agreement,GEO,EQUIV,COMMON
from .stats import report,paired,csvfile
from itertools import product
from geometry import points
import numpy as np

def measured(rows):
    events=[];packets=[];matrices=[];movements={}
    for r in rows:
        for frame in ORIGINS:
            name=key(r,frame)
            pred=load(prediction(r,frame))
            seq=pred['results']
            F,adjust=config(r,frame)
            np.testing.assert_allclose(adjust,pred['origin_from_native'])
            for i,f in enumerate(cases(r,frame)):
                move=movement('reg',r['id'],i)
                pm=params(move)
                assert np.max(abs(move[:3,3]))<10 and pm['rotation_deg']<10
                movements.setdefault(r['id'],{})[str(i)]=pm
                vox=points(np.linalg.inv(move@F),np.zeros(3))
                p=dict(id=r['id'],scan=name,source=r['source'],contrast=r['contrast'],protocol=r['protocol'],field_T=r['field_T'],
                    trial=i,origin=frame,header_offset_mm=r['header_offset_mm'],
                    zero_inside_source=int(np.all(vox>=-.5) and np.all(vox<np.array(r['shape'])-.5)),
                    tx_mm=move[0,3],ty_mm=move[1,3],tz_mm=move[2,3],move_norm_mm=pm['translation_norm_mm'],move_deg=pm['rotation_deg'])
                packets.append(dict(**p,sha=sha(f),packet='inputs/'+name+'/'+str(i)+'.npz'))
                ref=seq['C'][i];C=M(ref)
                e=equiv(ref,seq['C'][0],move)
                unstable=bool(C is None or e.get('movement_deg',100.)>5 or e.get('movement_anchor_mm',100.)>5 or
                          ref.get('diagnostics',{}).get('flags'))
                for m in 'ABC':
                    o=seq[m][i];d=o.get('diagnostics',{});P=M(o)
                    if P is not None:
                        matrices.append(dict(**p,method=m,**{f'm{a}{b}':P[a,b] for a in range(4) for b in range(4)}))
                    if i==0:continue
                    a=dict(**p,method=m,failed=int(P is None),ref_flag=int(unstable),review=int(d.get('review',True)),
                       flags='|'.join(d.get('flags',[])),route=d.get('contrast_route',''),seconds=o['seconds'],reason=o.get('reason',''))
                    a.update(equiv(o,seq[m][0],move))
                    if m!='C':a.update(agreement(P,C))
                    events.append(a)
    assert len(packets)==792 and len(events)==1782
    return events,packets,matrices,movements

def groups(events):
    def pick(name,rr):
        if not rr:return None
        p=dict(people=len({r['id'] for r in rr}),volumes=len({r['scan'] for r in rr}),n=len(rr)//3,
               ref_flag=sum(r['ref_flag'] for r in rr if r['method']=='C'),methods={})
        for m in 'ABC':
            p['methods'][m]=report([r for r in rr if r['method']==m],COMMON+EQUIV+('zero_inside_source',)+(() if m=='C' else GEO))
        p['B-A']=paired(rr,GEO+EQUIV,('A','B'))
        for m in 'AB':p['C-'+m]=paired(rr,EQUIV,(m,'C'))
        return p
    for frame in ORIGINS:
        group=[r for r in events if r['origin']==frame]
        for protocol in list(SETUPS)+['all']:
            sample=[r for r in group if protocol=='all' or r['protocol']==protocol]
            for c in list(CONTRAST)+['all','T1T2']:
                rr=[r for r in sample if c=='all' or r['contrast']==c or (c=='T1T2' and r['contrast'] in ['T1','T2'])]
                name='/'.join((frame,protocol,c))
                yield name,pick(name,rr)
                if c=='all':
                    st=[r for r in rr if r['ref_flag']==0]
                    if st:yield name+'/stable',pick(name,st)
def pair_blocks(events):
    results={}
    def apply(name,data,key,levels,duplicate):
        for m in 'ABC':
            subset=[r for r in data if r['method']==m and r[key] in levels]
            assert len(subset)==66
            delta=paired(subset,EQUIV+(() if m=='C' else GEO),levels,
                         pair_keys=('id','trial',duplicate),method_key=key)
            results[name+'/'+m]=delta
    for frame,c in product(ORIGINS,CONTRAST):
        data=[r for r in events if r['origin']==frame and r['contrast']==c]
        for dest in ('lf','hr'):apply(frame+'/'+c+'/'+dest+'-lr',data,'protocol',('lr',dest),'origin')
    for p,c in product(SETUPS,CONTRAST):
        data=[r for r in events if r['protocol']==p and r['contrast']==c]
        apply(p+'/'+c+'/grid-header',data,'origin',('header','grid'),'protocol')
    return results
def main():
    verify_design()
    guard=load(GUARD)
    assert guard['protocol']==sha(LOCK)
    verify_files(guard['files'])
    rows=load(SOURCE)
    events,packets,mats,motion=measured(rows)
    summary=dict(groups(events))
    pair=pair_blocks(events)
    long=[]
    for name,z in summary.items():
        for c,values in {**z['methods'],**{k:z[k] for k in ('B-A','C-A','C-B')}}.items():
            for k,v in values.items():
                interval=v.get('ci') or [None,None]
                long.append(dict(group=name,method=c,metric=k,people=v['n'],draws=z['n'],
                           mean=v['mean'],median=v['median'],p90=v['p90'],lo=interval[0],hi=interval[1]))
    diffs=[]
    for group,metrics in pair.items():
        for k,v in metrics.items():
            low,high=v['ci'] or [None,None]
            diffs.append(dict(comparison=group,metric=k,people=v['n'],mean=v['mean'],lo=low,hi=high,positive=v['positive'],negative=v['negative'],equal=v['equal']))
    for k,rr in (('estimates',mats),('trials',events),('packets',packets),('metrics',long),('paired',diffs),
         ('C',[r for r in mats if r['method']=='C'])):csvfile(DST/(k+'.csv'),rr)
    save(DST/'summary.json',summary)
    save(DST/'paired.json',pair)
    save(DST/'motion.json',motion)
    files=[DST/k for k in ['summary.json','paired.json','motion.json','trials.csv','packets.csv','metrics.csv','paired.csv','estimates.csv','C.csv']]
    save(MAN/'field_results.json',dict(protocol=sha(LOCK),guard=sha(GUARD),files=sign(files)),True)
    for frame,p in product(ORIGINS,SETUPS):
        for c in CONTRAST:
            g=frame+'/'+p+'/'+c
            q=summary[g]
            print(g,'flag',q['ref_flag'],*(round(v['pass']['mean']*100,2) for m,v in q['methods'].items() if m!='C'),
                 'rel',*(round(v['movement_deg']['mean'],2) if v['movement_deg']['n'] else None for v in q['methods'].values()))
    print(len(mats),'transforms',len(events),'paired rows')
if __name__=='__main__':main()
