"""Print companion to the paired-field study. Fixed illustration selected by ID and trial only."""
from .brief import at,cap,ci,doi,headline,h,img,load,note,num,pct,rate,sv,table
from .field_view import check
from .field_source import ORIGINS,SETUPS,CONTRAST,SOURCE
from .field_runner import DST,cases
from .render import scout_images
from estimator import load_scout
import numpy as np

NAMES={'lf':'64 mT','lr':'3T lowres','hr':'3T highres'}
def extra():
    check()
    summary=load(DST/'summary.json')
    first={r['protocol']:r for r in load(SOURCE) if r['contrast']=='T1' and r['id']=='LUMC0011'}
    main=headline('06　/　补充实验','对照 64 mT 与 3T，也要核对定位原点',
      '新增 11 人、99 份配对影像。固定模型和头动，比较两种原点下的三片定位。')
    main+=h('先看同一头动下的矢状定位像','LUMC0011 · T1w · 第 2 次扰动')
    figures=[]
    for p in SETUPS:
        for o in ORIGINS:
            im=scout_images(load_scout(cases(first[p],o)[2])[0])[2]
            figures.append(img(im,NAMES[p],'文件原点' if o=='header' else '网格中心'))
    main+='<div class="dark"><div class="col6">'+''.join(figures)+'</div></div>'
    offsets=[first[p]['header_offset_mm'] for p in SETUPS]
    main+=cap(f"每对左图沿用文件原点，右图将网格中心移至原点再加扰。两者相距 {'、'.join(num(v,1) for v in offsets)} mm。")
    main+=h('相对全脑 C 的 AC-PC 达标率','每行每个原点 11 人 · 33 次扰动')
    rows=[]
    for c in CONTRAST:
        for p in SETUPS:
            f,g=[summary[f'{o}/{p}/{c}'] for o in ORIGINS]
            rows.append([dict(T1='T1w',T2='T2w',FLAIR='FLAIR')[c]+'　'+NAMES[p],
                         rate(f,'A'),rate(f,'B'),rate(g,'A'),rate(g,'B'),str(f['ref_flag'])+' / '+str(g['ref_flag'])])
    main+=table(['序列与协议','文件 A','文件 B','网格 A','网格 B','C 复核次数（文件 / 网格）'],rows,'dense')
    main+=cap('保留 C 需复核试次，无解计未达标。3T 名称沿用原标签。64 mT 取首次访视第一组。')
    main+=h('旋转恢复误差有多大？','三种对比度 · 受试者等权')
    rows=[]
    for p in SETUPS:
        c0,c1=[summary[f'{o}/{p}/all'] for o in ORIGINS]
        rows.append([NAMES[p]]+[num(at(s,m,'movement_deg'))+'°' if at(s,m,'movement_deg') is not None else '无结果' for s in (c0,c1) for m in 'ABC'])
    main+=table(['协议','文件 A','文件 B','文件 C','网格 A','网格 B','网格 C'],rows,'dense')
    support=load(DST/'support.json')
    low=support['header/lf']
    main+=cap('每格 99 次扰动，仅原姿态和扰动后均有解时计算误差。64 mT 文件原点下，A 仅 4 人的 10 次有效。居中 3T lowres T1w 全选 PD 模板，B 初始和精配准后均只有 2 / 33 达标。')
    main+=note(f'<b>先确认原点。</b>　64 mT 的 {low["at_corner_volumes"]} 份文件原点都在角落，三片仅 {pct(low["scout_grid_pct"])} 的像素在原图内，C 也仅覆盖约 {pct(low["C_source_box_pct"])} 的原网格。网格中心不能证明磁体等中心，场强和设备等因素也会共同变化。',True)
    main+=cap(doi('10.5281/zenodo.15862148','van den Broek、Lena 与 Webb，莱顿大学医学中心')+'，MIT 许可。模拟重切。64 mT 与 FLAIR 均未参与训练。')
    return main
