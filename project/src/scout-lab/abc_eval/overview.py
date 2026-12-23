"""Human-readable crosswalk from the signed numerical records into a compact UTF-8 CSV."""
from . import HERE,OUT,MAN,sha,load,save,sign,verify_files
from .stats import csvfile
from .field_view import check as field_check
from .manual_pack import check as manual_check
from .plan_protocol import checked
from .report import reposition

def build():
    checked();field_check();manual_check()
    for f in [MAN/'registration_results.json',MAN/'planning_results.json',MAN/'repeatability.json',OUT/'diagnostics/paired_evidence.json']:
        verify_files(load(f)['files'])
    register=load(OUT/'registration/summary.json')
    repeat=load(OUT/'registration/repeatability.json')
    plan=load(OUT/'planning/summary.json')
    cross=load(OUT/'diagnostics/paired_plans.json')['moved']
    resp=reposition()
    afid=load(OUT/'manual/summary.json')
    field=load(OUT/'crossfield/summary.json')
    rows=[]
    def add(kind,source,g,metric,title,unit,scale=1,contrast='B-A',note=''):
        def value(m):
            v=g['methods'].get(m,{}).get(metric,{}).get('mean')
            return '' if v is None else round(v*scale,5)
        delta=g.get('differences',g).get(contrast,g['methods'].get(contrast,{})).get(metric,{})
        interval=delta.get('ci') if source!='论文切面' else None
        people=g.get('people',g.get('subjects'))
        if people<2:interval=None
        def valid_people(m):
            if value(m)=='':return ''
            metric_count=g['methods'][m][metric].get('n',people)
            if source=='实采海马':
                assert people==1 and metric_count==40
                return 1
            assert 0<metric_count<=people
            return metric_count
        row={'实验':kind,'分组':source,'独立人数':people,'试次或配对数':g.get('n',g.get('scenarios',g.get('pairs'))),'指标':title,'单位':unit,
             'A 均值':value('A'),'B 均值':value('B'),'C 均值':value('C'),'两法差值':contrast,
             '差值单位':'百分点' if unit=='%' else unit,'差值':round(delta['mean']*scale,5) if delta.get('mean') is not None else '',
             '95%下限':round(interval[0]*scale,5) if interval else '','95%上限':round(interval[1]*scale,5) if interval else '',
             'A 有效人数':valid_people('A'),'B 有效人数':valid_people('B'),'C 有效人数':valid_people('C'),
             '解释':note,'原始字段':metric}
        assert all(row[x] is not None for x in ('独立人数','试次或配对数'))
        assert row['A 均值']!='' or row['B 均值']!=''
        rows.append(row)
    for k,n in [('weighted','主测试'),('reference_stable','C 无警告子集'),('1.5T','1.5T'),('3T','3T'),('7T','7T'),('T1','T1w'),('T2','T2w'),('PD','PDw'),('T1map','定量 T1 挑战')]:
        for field_key,title,u,scale in [('pass','AC-PC 达标率','%',100),('cc_pass','胼胝体外缘达标率','%',100),('angle_deg','AC-PC 法向夹角','度',1),
             ('normal_offset_mm','绝对法向偏移','mm',1),('movement_deg','旋转恢复误差','度',1),('movement_origin_mm','原点位移恢复误差','mm',1)]:
            add('配准',n,register[k],field_key,title,u,scale,note='相对已知运动' if field_key.startswith('movement') else '相对全脑 C，参照列留空')
    add('配准','重复摆位',repeat['repeat'],'corner_rms_mm','8 角点均方根差','mm',note='同一影像的三次扰动两两比较')
    add('配准','同网格 T2w 与 PDw',repeat['paired_T2_PD'],'corner_rms_mm','8 角点均方根差','mm',note='同人同姿态')
    for k,n,metrics,note in [
       ('paper','论文切面',[('paper_rms_mm','推荐层距离','mm'),('paper_angle_deg','夹角','度'),('paper_5mm_pct','目标点进入 5 mm 窗','%')],'8 个面板、3 人，仅描述统计'),
       ('HE','实采海马',[('actual_mid_offset_mm','距实采中面','mm'),('actual_angle_deg','实采方向夹角','度')],'同一人 40 次，原始头位')]:
        for metric,t,u in metrics:
            for change in ('B-A','C-A'):add('规划',n,plan[k],metric,t,u,contrast=change,note=note)
    for g,n in [('UNC','配对 T1 自动分割'),('THA','手工左丘脑'),('ED','人工脑回边界')]:
        for metric,t in [('band_rel_pct','5 mm 窗相对含量'),('coverage_pct','整组覆盖率')]:
            for change in ('B-A','C-A'):add('规划',n,plan[g],metric,t,'%',contrast=change,note='同一配准 B 下比较策略')
    for title,g in [('同人 3T 与 7T',cross),('原影像重复摆位',resp['UNC'])]:
        for metric,n in [('corner_rms_mm','FOV 角点均方根差'),('symmetric_offset_mm','推荐层间距')]:
            add('规划重复性',title,g,metric,n,'mm',contrast='C-A',note='事后分析，越低越一致')
    for k,n in [('SNSX','7T SNSX'),('LHSCPD','1.5T 增强 LHSCPD')]:
        for metric,title,unit,s in [('pass','AC-PC 达标率','%',100),('angle_deg','法向夹角','度',1),('normal_offset_mm','绝对法向偏移','mm',1)]:
            add('历史核查',n,afid[k],metric,title,unit,s,note='相对人工标志构建的坐标系。历史数据与本轮独立组分开')
    for ori,w in [('header','文件原点'),('grid','网格中心')]:
        for p,name in [('lf','64 mT'),('lr','3T lowres'),('hr','3T highres')]:
            for mod,c in [('T1','T1w'),('T2','T2w'),('FLAIR','FLAIR')]:
                g=field[f'{ori}/{p}/{mod}']
                add('跨场强补充',w+' '+name+' '+c,g,'pass','AC-PC 达标率','%',100,note='相对 C。低场文件原点在网格角落，无解计未通过')
                add('跨场强补充',w+' '+name+' '+c,g,'movement_deg','旋转恢复误差','度',note='只含扰动前后均有解的试次')
    targets=OUT/'comparison_zh.csv'
    csvfile(targets,rows)
    save(OUT/'comparison_manifest.json',dict(rows=len(rows),files=sign([__file__,targets])))
    print('Comparison CSV',len(rows),sha(targets))
if __name__=='__main__':build()
