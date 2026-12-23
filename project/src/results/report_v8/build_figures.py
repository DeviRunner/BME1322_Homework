"""Rebuild only the panels used in the eighth report, from frozen statistics.

A display subset never changes the test family or the adjusted p values.
"""
from pathlib import Path
import csv,json,math,shutil,sys
from xml.etree import ElementTree as ET

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'report_vertical_sem'))
import drawing as d
src=d.DEST
out=src.parent/'report_v8'
for ext in ('PNG','SVG'):
    (out/ext).mkdir(exist_ok=True,parents=True)
def read(f):
    with (src/f).open(encoding='utf-8-sig',newline='') as h:
        return list(csv.DictReader(h))
def save_csv(filename,data):
    with (out/filename).open('w',encoding='utf-8-sig',newline='') as h:
        w=csv.DictWriter(h,fieldnames=list(data[0]))
        w.writeheader()
        w.writerows(data)
def keep(t):
    key=(t['i'],t['j'])
    if t['panel']=='03a':return key in [(0,1),(0,2)]
    if t['panel']=='06a':return key==(0,2)
    return True

rows=read('values.csv')
registry=json.loads((src/'comparisons.json').read_text('utf8'))
tests=read('p_values.csv')
index={
 '01_workflow':[], '02_language':['02a'],
 '03_protocols':['03a','04a'], '04_registration':['05a','05b'],
 '05_planning':['06a','06b'],'06_relative':['07a','07b'],
 '07_acquisition':['08a'], '08_paper':[]}
reference={'01_workflow':'01_workflow','06_relative':'07_relative','08_paper':'09_paper'}
def records(code):
    return [r for r in rows if r['子图'].split('_')[0]==code]
pct=[0,25,50,75,100]
ticks={'02a':[0,.2,.4,.6,.8,1],'03a':pct,'04a':[0,5,10,15,20],
       '05a':[0,5,10,15,20,25,30],'05b':pct,'06a':pct,'06b':list(range(6)),
       '08a':[0,5,10,15,20]}
def make_panel(code):
    bars=[]
    data=records(code)
    first=data[0]
    for r in data:
        name,sub=r['柱标签'],r['横轴标签']
        if code=='03a':name+=' '+sub
        bars.append(d.Bar(name,r['值'],r['颜色'],sub=sub,label=r['图上标注']))
    kw={}
    if code=='08a':
        kw.update(legend=(('原始实采',d.AQUA),('Agent',d.PINK)),clusters=['NFBS','SNSX','IXI'])
    p=d.Panel(first['子图'].split('_',1)[1],first['指标'],'' if first['单位']=='无量纲' else first['单位'],
              ticks[code],bars,first['来源'],**kw)
    d.register(p,code)
    p.pairs=[t for t in p.pairs if keep(t)]
    p.levels=1 if p.clusters else len(p.pairs)
    for b,r in zip(p.bars,data):
        assert b.error_record['kind']==r['误差类型']
        assert math.isclose(b.error_record['err'],float(r['标准误']),abs_tol=1e-12)
        assert b.name==r['柱标签'] and b.sub==r['横轴标签']
    return p

def sheet(name,ids):
    ps=[make_panel(code)for code in ids]
    title='、'.join(p.title for p in ps)
    if len(ps)==1:
        w,h=(926,662) if ids[0]=='02a' else (1060,559)
        scene=d.Draw(w,h,title)
        d.panel(scene,ps[0],'',22,10,w-44,h-14,solo=True)
    else:
        w=1400
        levels=max(p.levels for p in ps)
        h=470+d.reserve(levels)
        scene=d.Draw(w,h,title)
        scene.line(700,14,700,h-20,d.GRID,1.5)
        for i,p in enumerate(ps):
            d.panel(scene,p,'AB'[i],24+691*i,12,658,h-14,rows=2,levels=levels)
    if ids==['02a']:
        # Give the three nested F1 comparisons space above the lower label.
        level=0
        for j,item in enumerate(scene.o):
            if item.startswith('<g class="pair"'):
                scene.o[j]=item.replace('<g class="pair"',f'<g class="pair" transform="translate(0 {-10*level})"')
                level+=1
        assert level==3
    text=scene.finish()
    if len(ps)==1:
        text=text.replace('id="panel-"','id="panel-main"').replace('id="-','id="main-')
    (out/'SVG'/(name+'.svg')).write_text(text,'utf8')

barlist=[]
plist=[]
layout=[]
for num,(name,ids) in enumerate(index.items(),1):
    if name in reference:
        for ext in ['png','svg']:
            shutil.copyfile(src/ext.upper()/(reference[name]+'.'+ext),out/ext.upper()/(name+'.'+ext))
    else:sheet(name,ids)
    tree=ET.parse(out/'SVG'/(name+'.svg'))
    actual=[g for g in tree.iter() if g.get('class')=='pair']
    expected={}
    data=[]
    for i,code in enumerate(ids):
        cur='图 '+str(num)+('AB'[i] if len(ids)>1 else '')
        data.extend(records(code))
        for r in records(code):
            barlist.append({'报告图号':cur,'文件':name,'来源面板':code,**{k:v for k,v in r.items() if k not in ('图文件','子图','面板','校正p','344项校正p')}})
        for t in registry:
            if t['panel']==code and t['show'] and keep(t):
                expected[(code,t['i'],t['j'])]=t
                match,=[r for r in tests if r['子图']==code and r['第一组']==t['first'] and r['第二组']==t['second']]
                assert float(match['校正p'])==t['p_holm'] and t['p_holm']<1.
                plist.append({'报告图号':cur,**match})
    assert len(actual)==len(expected)
    for g in actual:
        t=expected.pop((g.get('data-code'),int(g.get('data-i')),int(g.get('data-j'))))
        assert math.isclose(float(g.get('data-p')),t['p_holm'],abs_tol=1e-12)
        assert [t0.text for t0 in g if t0.get('class')=='pvalue']==[d.pv(t['p_holm'])]
    assert not expected
    bars=[e for e in tree.iter() if e.get('class')=='bar']
    error=[e for e in tree.iter() if e.get('class')=='uncertainty']
    assert len(bars)==len(error)==len(data)
    for r,b,err in zip(data,bars,error):
        assert math.isclose(float(r['值']),float(b.get('data-value')),abs_tol=1e-12)
        assert math.isclose(float(r['标准误']),float(err.get('data-se')),abs_tol=1.e-12)
        assert b.get('fill')==r['颜色']
    if data:
        assert [e.text for e in tree.iter() if e.get('class')=='letter']==(['A','B'] if len(ids)>1 else [])
        assert [e.text for e in tree.iter() if e.get('class')=='value']==[r['图上标注'] for r in data]
        assert all(e.get('class') not in ('note','detail','context','title') for e in tree.iter())
        assert all(e.get('transform')=='rotate(-90)' for e in tree.iter() if e.get('class')=='metric')
    layout.append({'file':name,'source_panels':ids,'n_bars':len(bars),'brackets':len(actual)})
    print(name,ids,len(bars),'bars',len(actual),'brackets')
assert len(barlist)==38 and len(plist)==24
save_csv('values.csv',barlist)
save_csv('p_values.csv',plist)
(out/'index.json').write_text(json.dumps(layout,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
print('Verified 38 bars, 38 standard errors, 24 unchanged adjusted comparisons.')
