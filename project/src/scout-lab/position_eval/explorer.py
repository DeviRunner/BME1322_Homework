"""Embed first-pose participant pairs into a self-contained local research appendix."""
import csv
import json
from . import HERE, RES, GROUP, VIEWS


def read(name):
    with (RES/(name+'.csv')).open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


def name_of(kind,j,original):
    if kind!='point':
        return ('左' if j%2 else '右')+['尾状核','壳核','丘脑','海马'][(j-1)//2]
    return {1:'前连合 AC',2:'后连合 PC',4:'脑桥延髓交界 PMJ',
            10:'小脑蚓丘',11:'乳头体间沟',12:'右乳头体',13:'左乳头体',14:'松果体',
            15:'右侧脑室 · AC 层',16:'左侧脑室 · AC 层',17:'右侧脑室 · PC 层',
            18:'左侧脑室 · PC 层',19:'胼胝体膝部',20:'胼胝体压部',
            29:'右枕角腹侧',30:'左枕角腹侧'}.get(j,original)


def collect(kind,file):
    records = {}
    for r in read(file):
        if r['pose']!='1' or r['method']=='standard':
            continue
        k = (r['cohort'],r['view'],int(r['target']))
        leaf = records.setdefault(k,{'label':name_of(kind,k[2],r['name']),'source':r['name'],'data':{}})
        p = leaf['data'].setdefault(r['person'],{})
        p[r['method']]=r
    out = {}
    for (cohort,view,j),row in sorted(records.items()):
        target = dict(number=j,label=row['label'],source=row['source'],n=len(row['data']),points=[])
        for person,p in sorted(row['data'].items()):
            fixed,adaptive = p['fixed'],p['adaptive']
            assert bool(fixed['u_pct'])==bool(adaptive['u_pct'])
            if not fixed['u_pct']:
                continue
            if kind=='section':
                assert fixed['voxels']==adaptive['voxels'] and fixed['clipped']==adaptive['clipped']=='0'
                z = None
            else:
                assert fixed['z_mm']==adaptive['z_mm']
                z = round(float(fixed['z_mm']),5)
            values = [round(float(r[key]),7) for r in (fixed,adaptive) for key in ('u_pct','v_pct')]
            target['points'].append([person.split('-')[-1],*values,z])
        out.setdefault(cohort,{}).setdefault(view,[]).append(target)
    assert len(out)==2 and all(set(g)==set(VIEWS) for g in out.values())
    return out


def main():
    data = {k:collect(k,f) for k,f in [('point','positions'),('volume','unc_positions'),('section','unc_sections')]}
    assert set(data['point'])==set(GROUP.values())
    src = (HERE/'explorer.template.html').read_text(encoding='utf-8')
    assert src.count('__RESEARCH_DATA__')==1
    payload = json.dumps(data,separators=(',',':'),ensure_ascii=False,allow_nan=False).replace('<',r'\u003c')
    (RES/'explore.html').write_text(src.replace('__RESEARCH_DATA__',payload),encoding='utf-8',newline='\n')
    print('Saved offline comparison',len(payload),'characters')

if __name__=='__main__':
    main()
