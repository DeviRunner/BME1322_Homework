"""Prepare the independent validation ledger before any Sol call or simulation."""
from . import D,PROJECT,LAB,OUT,WORK,node,sha,write,read,digest,table,now
from .studies import CASES,texts,manifest
from .windows import sources,all_panels,EXTERNAL,PLOTS
from .text_api import QUEUE
import base64,html,numpy as np, json
from collections import Counter
def illustrate(studies,panels):
    enc={}
    for key,f in PLOTS.items():
        mt='png'if f.suffix=='.png'else 'jpeg'
        enc[key]='data:image/'+mt+';base64,'+base64.b64encode(f.read_bytes()).decode()
    sn={'sagittal':'矢状','axial':'轴','coronal':'冠状'}
    e=html.escape
    cards=[]
    for j,s in enumerate(studies,1):
        k=s['key'];group=[p for p in panels if p['study']==k]
        def pic(p):
            x,y,r,b=p['bbox']
            v=f"{x} {y} {r-x} {b-y}"
            return f"""<figure><svg viewBox="{v}" role="img" aria-label="{e(p['caption'])}"><use href="#pic-{k}"/></svg>
             <figcaption>{p['caption']} · {sn[p['plane']]}位</figcaption></figure>"""
        cards.append(f"""<article><section><small>0{j}　{e(s['name'])}　 /　{e(s['fig'])}</small>
        <h2>{e(s['area'])}</h2><a href="{s['url']}">{e(s['title'])}</a>
        <h3>原文输入　<span>{e(s['heading'])}　第 {s['para']} 段</span></h3>
        <blockquote lang="en">{e(s['excerpt'])}</blockquote>
        <h3>中文结构问题　<span>单列评分</span></h3><p>{e(s['prompt'])}</p>
        <div><a href="{s['paper']}">查看论文图</a>　<a href="{s['data']}">数据来源</a>　<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a></div></section>
        <section><h3>仅用于评分　<span>{len(group)} 个窗口</span></h3>
        <div class="gallery n{min(4,len(group))}">{''.join(map(pic,group))}</div>
        <p>{e(s['why'])}</p><p class="muted">{e(s['note'])}</p></section></article>""")
    from PIL import Image
    defs=[]
    for k,p in PLOTS.items():
        with Image.open(p)as im:w,h=im.size
        defs.append(f'<image id="pic-{k}" href="{enc[k]}" width="{w}" height="{h}"/>')
    text="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>论文原句验证集 · 六篇研究</title>
    <meta name="viewport" content="width=device-width, initial-scale=1"><style>
    *{box-sizing:border-box}body{font:16px/1.65 "Microsoft YaHei","PingFang SC",sans-serif;background:#eff4f6;color:#143446;margin:0}
    main{max-width:1260px;margin:auto;padding:42px 3%}h1{font-size:clamp(26px,3.6vw,42px);margin:6px 0 12px;line-height:1.2}h2{margin:5px 0;font-size:25px}
    small,h3{font-weight:bold;letter-spacing:.025em;color:#007767}h3{margin:17px 0 4px;font-size:15px}h3 span,.muted{color:#48667a;font-weight:400;font-size:14px}
    article{display:grid;grid-template-columns:1fr 1fr;gap:4%;background:#fff;margin:20px auto;padding:2.4%;border-top:3px solid #007767}
    a{color:#155c96;text-decoration:underline;text-underline-offset:3px;font-size:14px}p{margin:4px 0 14px}blockquote{margin:5px 0 12px;font:18px/1.46 Georgia,serif}
    .gallery{display:grid;gap:8px;margin:12px 0}figure{margin:0;text-align:center;color:#4d6576;font-size:12px}
    .n4{grid-template-columns:repeat(4,1fr)}.n3{grid-template-columns:repeat(3,1fr)}.n2{grid-template-columns:repeat(2,1fr)}
    figure svg{background:#0a1621;display:block;width:100%;height:160px;margin-bottom:4px;overflow:hidden}.n4 svg{height:106px}.n1 svg{height:235px}
    @media(max-width:740px){article{display:block;padding:18px}.n4{grid-template-columns:repeat(2,1fr)}figure svg{height:124px}}
    @media print{article{break-inside:avoid}main{padding:0}body{background:white;font-size:12px}h3{margin-top:8px}blockquote{font-size:14px}}
    </style><body><svg width="0" height="0" style="position:absolute"><defs>"""+''.join(defs)+"""</defs></svg>
    <main><small>ATLAS MRI　 /　文献验证集　 /　模拟研究</small>
    <h1>从论文中的研究目的出发</h1><p>6 篇研究，7 份体数据，21 个参考窗口。每篇提取一句英文作为主输入，另列一个限定为结构观察的中文问题。
    输入不含图号、方向、层号或受试者信息。两组独立保留，不用中文题替换原句结果。</p>
    <p class="muted">原文以论文的引言性章节为准。只去掉参考文献序号并规范空格。省略号表示本页节选，程序按段落提取完整句子。论文原图按窗口裁示，含作者标注，仅作评分与溯源。完整题面可在本地 blind.json 中复核。</p>
    """+''.join(cards)+"""<p class="muted">预先排除未可靠对应个体的丘脑图 1b、海马图 1 局部窗和 Leiden 下载版中只有占位框的图 1。示例面没有唯一最优的含义。</p></main></body></html>"""
    f=OUT/'validation_set.html'
    if f.exists():assert f.read_text(encoding='utf8')==text
    else:f.write_text(text,encoding='utf8',newline='\n')
def main():
    seal=OUT/'protocol.json'
    if not seal.exists():assert not (WORK/'replies.jsonl').exists() and not (WORK/'atlas.json').exists()
    studies=manifest();panels=all_panels();src=sources()
    for r in src:
        # Equal perturbations for 3T and 7T from the same individual.
        r['seeds']={str(i):int(digest('MRI-paper-2026/'+r['study']+'/pose/'+str(i))[:15],16)for i in (1,2,3)}
    inputs=texts()
    write(WORK/'blind.json',inputs,True)
    write(WORK/'sources.json',src,True)
    write(OUT/'studies.json',studies,True)
    write(OUT/'panels.json',panels,True)
    table(OUT/'validation_set.csv',studies)
    table(OUT/'windows.csv',[{k:json.dumps(v) if isinstance(v,list)else v for k,v in r.items()}for r in panels])
    illustrate(studies,panels)
    queue=node(inputs,'preflight')
    assert len(queue)==len(inputs)==12
    for e in queue:
        if 'query'in e:
            assert 1<=len(e['query'])<=240
    write(QUEUE,queue,True)
    track=[D/k for k in ('__init__.py','text_api.py','decide.cjs','predict.py')]+[QUEUE,WORK/'blind.json',WORK/'sources.json']
    track+=[LAB/k for k in ('scan_agent/openai_intent.py','scan_agent/scanner.py','scan_agent/web/ui.js','scan_agent/masks.json',
       'scan_agent/indirect.py','geometry.py','simulate.py','estimator.py','abc_eval/engine.py','abc_eval/portable.py',
       'abc_eval/pyramid.py','abc_eval/models/fit.json','abc_eval/models/cnn/portable.npz','targeting/sources.py','targeting/regions.py')]
    track+=[LAB/'scan_agent/web'/(k+'.js')for k in ('indirect-data','indirect','language','recommend')]
    track+=[PROJECT/'atlas-agent'/(k+'.js')for k in ('anatomy','intent','agent','volume','planner','planning-intent','brain-envelope','atlas-data')]
    track+=sorted((LAB/'abc_eval/models').glob('*_appearance.npz'))
    track+=sorted((LAB/'abc_eval/models/pyramid').rglob('*.npz'))
    refs=[D/f for f in ('studies.py','freeze.py','windows.py','ed_mapping.py','nfbs_panel.py')]
    refs+=EXTERNAL+[c['source']for c in CASES]
    refs+=[OUT/k for k in ('studies.json','validation_set.csv','windows.csv','panels.json','validation_set.html')]
    name=lambda p:p.relative_to(PROJECT).as_posix()
    spec=dict(frozen_utc=read(seal)['frozen_utc']if seal.exists()else now(),
        version='Paper · 1',model='gpt-6.2-sol',primary='EN: one actual introductory sentence, citation numbers omitted. Full GUI, default view. No reference, human selection or rewording after failures.',
        secondary='ZH: parallel, structural observation question. No explicit slice orientations. Never substitute secondary outcomes. Includes semantic narrowing as well as a change in language.',
        n=dict(papers=6,volumes=7,panels=21,requests=12,poses_per_volume=3),pose='GUI new_pose with fixed seeds, per-axis translation below 10 mm and total rotation below 10 deg. Origin is unmodified native RAS zero. First draw for displays.',
        plan='Automatic online GUI initial path. B registration on 3 orthogonal input images, C search or GUI fallback. Only a scanner source and its seed are injected. Include all QC flags and stops.',
        endpoints=[
        '6 questions per arm. Automatic output means all three perturbed final stacks for every assigned volume. Preserve preflight, API and planning refusals separately.',
        'Direction at paper level: final declared family matches at least one of the recoverable windows for each volume. Also report single-view (CH, TH, ED) and axial-only baseline. Multi-plane papers are not unique tests of view choice.',
        'Primary geometric record: every window for all three random poses. Compare the automatic preview, never select by NCC. Unsigned angle between normals and absolute normal distance of the published window center to the preview plane in native space. Pool offsets only within the same plane family.',
        'Strict descriptive match: family equal, angle <=5 degrees, center distance <=3 mm, center within projected in-plane FOV. Report all-window counts, any-reference exploratory and per-paper summaries. Strict whole-window reproduction adds at least 90% image footprint inside FOV and RMS normal residual <=3 mm. Study thresholds, not clinical limits.',
        'Report fixed-window fraction inside finite 3D stack and distance to closest existing layer (post hoc geometry only). Different contrast not graded by image correlation. Descriptive NCC on original paper intensity vs orthogonal projection of fixed recommended slice when same family, shared contrast, >=60% of valid paper pixels in FOV, >=250 valid pixels. No image maximization or plan adjustment.',
        'Per-source summary uses median within accepted windows and all poses, then within paper for paired 3T/7T. Repeat draws are not independent observations. No p-values. Include first pose and all 21 windows in viewer. Do not replace stops.'],
        excluded=['Chu Fig 1 unmatched local crops','Saranathan Fig 1b unreliable individual correspondence','Leiden descriptor v3 Fig 1 placeholders','Chen Fig 1b duplicate contrast views'],
        notes='Retrospective paper sample chosen for traceable images, not a prospective test. Chu paired T2, ED difference geometry for scoring only. TU published high-resolution template. No clinical prescription.',
        queries={e['id']:digest(e['query'])for e in queue if 'query'in e},
        inference_files=sorted(name(p)for p in track),
        fixed={name(f):sha(f)for f in sorted(set(refs+track))})
    write(seal,spec,True)
    print(spec['frozen_utc'],len(spec['fixed']),'hashes',len(spec['queries']),'admitted',sha(seal)[:14])
    print('preflight stops',[(a['id'],a.get('error'))for a in queue if not a.get('query')])
if __name__=='__main__':main()
