"""Reconstruct offsets in the subject's native space. No volume or model access.

Exploratory geometric replay only. Within each pose, exchange the selected index
and/or the center of the stack between A and C. Do not fit or retune the planner.
"""
from pathlib import Path
from collections import defaultdict,Counter
from statistics import mean
import math,csv,json
root=Path(__file__).resolve().parent
def rows(name):
    with (root/name).open(encoding='utf-8-sig',newline='')as f:
        return list(csv.DictReader(f))
def key(r):return r['person'],r['field_T'],r['task']
def vec(r,field):return tuple(float(r['native_'+field+'_'+k])for k in 'RAS')
def dot(a,b):return sum(v*w for v,w in zip(a,b))
def close(a,b):assert math.isclose(a,b,rel_tol=1.e-8,abs_tol=1.e-7),(a,b)
def same(a,b):
    for x,y in zip(a,b):close(x,y)
def point(base,layer):
    # 1-based layer indices, no slice gap. Centers and normals are already
    # mapped back with the exact simulated motion, never an estimated inverse.
    assert base['count']==layer['count'] and base['thickness_mm']==layer['thickness_mm']
    idx=int(layer['preview'])
    assert 1<=idx<=int(base['count'])
    z=(idx-(int(base['count'])+1)/2)*float(base['thickness_mm'])
    return tuple(c+z*n for c,n in zip(vec(base,'stack'),vec(base,'normal')))
def distance(a,b,v,w):
    delta=[x-y for x,y in zip(point(a,v),point(b,w))]
    return (abs(dot(delta,vec(a,'normal')))+abs(dot(delta,vec(b,'normal'))))/2
def check():
    data=defaultdict(dict)
    for r in rows('offset_positions.csv'):
        data[key(r)][(int(r['pose']),r['method'])]=r
        close(dot(vec(r,'normal'),vec(r,'normal')),1)
        same(point(r,r),vec(r,'selected'))
    assert len(data)==100 and all(len(g)==9 for g in data.values())
    ref={(key(r),r['pair'],r['method']):r for r in rows('offset_reference.csv')}
    assert len(ref)==900
    applied=sum(float(r['search_apply_pct'])>0 for g in data.values()for (p,m),r in g.items()if m=='C')
    assert applied==114
    cases=[]
    for k,g in sorted(data.items()):
        for i in (1,2,3):
            a,b,c=(g[i,m]for m in 'ABC')
            same(vec(a,'normal'),vec(c,'normal'))
            same(vec(a,'normal'),vec(b,'normal'))
            same(vec(a,'stack'),vec(b,'stack'))
            if float(c['search_apply_pct'])==0:
                same(vec(a,'selected'),vec(c,'selected'))
                assert a['preview']==c['preview']
        for i,j in [(1,2),(2,3),(1,3)]:
            ai,aj,bi,bj,ci,cj=[g[p,m]for m in 'ABC'for p in [i,j]]
            count=sum(float(g[p,'C']['search_apply_pct'])>0 for p in [i,j])
            mode=('neither','one','both')[count]
            pair=f'{i}-{j}'
            r=dict(person=k[0],field_T=k[1],task=k[2],pair=pair,mode=mode)
            for m in 'ABC':
                x,y=g[i,m],g[j,m]
                r[m]=distance(x,y,x,y)
                recorded=ref[k,pair,m]
                assert recorded['search_pair']==mode
                close(r[m],float(recorded['distance_mm']))
            r['C_center_A_index']=distance(ci,cj,ai,aj)
            r['A_center_C_index']=distance(ai,aj,ci,cj)
            r['C_index_changed']=int(ci['preview']!=cj['preview'])
            assert ai['preview']==aj['preview']
            cases.append(r)
    people=sorted(set(r['person']for r in cases))
    assert len(people)==10 and len(cases)==300
    assert all(sum(r['person']==s for r in cases)==30 for s in people)
    methods=['A','B','C','C_center_A_index','A_center_C_index']
    means={(person,m):mean(r[m]for r in cases if r['person']==person) for m in methods for person in people}
    published=[r for r in rows('../report_v6/paired.csv')if r['measure']=='symmetric_offset_mm']
    assert len(published)==30
    for row in published:close(float(row['value']),means[row['person'],row['method']])
    metrics={m:mean(means[person,m]for person in people) for m in methods}
    overall=sum(x['C']-x['A']for x in cases)
    close(overall/len(cases),metrics['C']-metrics['A'])
    groups={}
    for mode in ['neither','one','both']:
        sub=[x for x in cases if x['mode']==mode]
        groups[mode]=dict(pairs=len(sub),different_indices=sum(x['C_index_changed']for x in sub),
                           mean_by_pair_mm={m:mean(x[m]for x in sub)for m in methods},
                           share_net_increase_pct=100*sum(x['C']-x['A']for x in sub)/overall)
    assert [groups[k]['pairs']for k in groups]==[153,66,81]
    assert groups['one']['different_indices']==64
    assert [round(metrics[k],2)for k in methods]==[2.01,2.01,3.40,2.35,3.24]
    assert round(groups['one']['share_net_increase_pct'],1)==83.8
    assert all(abs(x['C']-x['A'])<1.e-7 for x in cases if x['mode']=='neither')
    result=dict(people=len(people),pairs=len(cases),adopted=applied,person_means_mm=metrics,
                net_increase_mm=overall/len(cases),descriptive_groups=groups)
    print(json.dumps(result,indent=2))
    return result
if __name__=='__main__':
    check()
