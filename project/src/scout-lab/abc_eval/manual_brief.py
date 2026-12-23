"""Retrospective landmark validation in the print report, kept separate from both independent sets."""
from .brief import at,cap,ci,doi,headline,h,img,note,num,pct,rate,sv,table,COLORS,M
from .manual_view import build
import numpy as np

def glyph(pts,ids,color,reference):
    first,last=ids
    a,b=pts[first],pts[last]
    dash=' stroke-dasharray="6 4"' if reference else ''
    width='2.4' if reference else '2.7'
    line=f'x1="{a[0]}" x2="{b[0]}" y1="{a[1]}" y2="{b[1]}"'+dash
    out=f'<line {line} stroke="#122535" stroke-width="4.6"/><line {line} stroke="{color}" stroke-width="{width}"/>'
    for x,y,_ in [a,b]:
        if reference:
            out+=f'<circle cx="{x}" cy="{y}" r="7" stroke="#10202d" stroke-width="5" fill="none"/><circle cx="{x}" cy="{y}" r="7" stroke="{color}" stroke-width="3" fill="none"/>'
        else:out+=f'<circle cx="{x}" cy="{y}" r="4" fill="{color}" stroke="#081421" stroke-width="1"/>'
    return out

def retrospective():
    data=build();groups=data['groups'];cases=data['cases']
    names={'SNSX':'7T　SNSX','LHSCPD':'1.5T　LHSCPD'}
    main=headline('05　/　人工标志复核','全脑配准和人工参考也会有偏差',
         '使用 60 名历史留出者，检验全脑 C 作为参照的可靠性。这些图像曾用于旧版研究，与本轮训练、验证、主测试和补充场强测试均无重叠。')
    main+=h('改用人工标志后，三种方法的达标率','每人三次扰动，按人等权')
    rows=[]
    for k,label in names.items():
        g=groups[k]
        rows.append([label,g['people'],g['n'],*[rate(g,m) for m in M],ci(g['B-A']['pass'],100)])
    main+=table(['历史组','人','次','A 刚性','B 预训练','C 全脑','B 减 A 的 95% 区间（点）'],rows,'dense')
    main+=cap('AC、PC 的中点和方向确定前后轴。用 10 个中线点和 11 对双侧点的中点拟合正中面。按这个坐标系迁移同一个图谱计划，仍用 5°、3 mm 门槛。人工仅标了解剖点，没有单独标 FOV。')
    choices=[(i,t) for i in sorted(cases) for t,z in enumerate(cases[i]['trials'])
             if z['methods']['B']['c_pass'] and not z['methods']['B']['pass'] and not z['methods']['C']['pass'] and not z['methods']['A']['failed']]
    subject,trial=choices[0] if choices else (sorted(cases)[0],1)
    q=cases[subject];r=q['trials'][trial]['methods']
    main+=h('同一矢状位上投影 AC、PC 两个标志',f"{q['cohort']} · {subject} · 第 {trial+1} 次扰动")
    figs=[]
    for m,caption,color in zip(['R']+M,['人工点','A　刚性','B　预训练','C　全脑'],['#ffe996']+COLORS):
        svg=f'<svg viewBox="0 0 360 270" xmlns="http://www.w3.org/2000/svg">'
        svg+=glyph(q['pts'],[0,1],'#fff298',True)
        if m!='R':svg+=glyph(r[m]['pts'],[0,1],color,False)
        footer='AC / PC 误差（mm）' if m=='R' else f"{num(r[m]['ac_tre'])} / {num(r[m]['pc_tre'])}"
        figs.append(img(q['img'],caption,footer,svg=svg+'</svg>'))
    main+='<div class="dark man-plate"><div class="col4">'+''.join(figs)+'</div></div>'
    main+=cap(('为说明分歧，选取按编号排序首个 B 与 C 一致、但两者对人工均未达标的试次。' if choices else '')+'空心圈是人工点，实心点是图谱预测。图中左前右后，标志距离在三维计算。原始 T1 仅用于事后重切。')
    main+=h('参照切换后，有多少判断会改变？','计数单位为扰动试次')
    rows=[]
    for k,label in names.items():
        g=groups[k]
        for m in 'AB':
            a=g['counts'][m]
            rows.append([label+'　'+m,a['c_pass'],a['pass'],a['c_pass_manual_miss'],a['c_miss_manual_pass'],pct(100*a['discrepancy']/g['n'])])
    main+=table(['组别与方法','对 C 达标','对人工达标','仅对 C 达标','仅对人工达标','不一致率'],rows,'dense')
    main+=cap('不一致率为两类单侧达标的试次占比。1.5T 增强组中，刚性 A 有 4 次扰动后可见解剖范围不足，均计为未达标。两组人群和协议不同。')
    main+=note('<b>全脑 C 可以做自动参照。</b>　与 C 一致并不保证符合人工解剖标志。已知运动只能检查相对位置的变化，固定的解剖偏差可能被抵消。',True)
    main+=cap('来源为 '+doi('10.18112/openneuro.ds004470.v1.0.1','Lau 等，SNSX')+'、'+doi('10.18112/openneuro.ds004471.v1.0.1','Abbass 等，LHSCPD')+' 及 '+doi('10.1038/s41597-023-02330-9','Taha 等，AFIDs')+'。影像按 CC0 发布，标志按 CC BY 4.0 署名。点位、预测和独立复算脚本见 06 包。')
    return main
