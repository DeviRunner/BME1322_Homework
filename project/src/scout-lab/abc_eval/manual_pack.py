"""Distribute the separate retrospective human-reference audit with its independent verifier."""
from .manual_run import verify_design,GUARD,LOCK,ROSTER,DST,inputs,key,predictions
import json
from . import ROOT,HERE,MAN,OUT,save,load,verify_files,sha
from .release import DIST,Archive,COMMON
from .recheck_manual import verify
RETRO=DIST/'06-retrospective-afids.zip'
CREDIT="""历史数据来源及引用

SNSX，Lau 等。OpenNeuro ds004470 v1.0.1。https://doi.org/10.18112/openneuro.ds004470.v1.0.1
LHSCPD，Abbass 等。OpenNeuro ds004471 v1.0.1。https://doi.org/10.18112/openneuro.ds004471.v1.0.1
保留两套数据发布者的署名与许可信息，见 reference 目录的 dataset_description.json 和许可证。
两项 OpenNeuro 的数据说明中均列 CC0。AFIDs 标注另按作者要求署名，参见 https://github.com/afids/afids-data 和 https://creativecommons.org/licenses/by/4.0/
坐标转换至 RAS+，重采样并加入仿真头动及噪声。仅使用发布的标注汇总位置。未更改原始文件。
点击参考 DOI 或按以下文献检索原始资料与方法。
Lau J.C. et al. Direct visualization and characterization of the human zona incerta and surrounding structures. Human Brain Mapping 41, 4500-4517 (2020). https://pmc.ncbi.nlm.nih.gov/articles/PMC7555067/
Abbass M. et al. Application of the anatomical fiducials framework to a clinical dataset of patients with Parkinson’s disease. Brain Structure and Function 227, 393-405 (2022). https://doi.org/10.1007/s00429-021-02408-3
Taha A. et al. Magnetic resonance imaging datasets with anatomical fiducials for quality control and registration. https://doi.org/10.1101/2022.11.21.516173 (2022) and https://doi.org/10.1038/s41597-023-02330-9 (2023).
图谱标志 https://github.com/afids/tpl-MNI152NLin6Asym
"""
def check():
    verify_design()
    sig=load(MAN/'manual_results.json')
    assert sig['guard']==sha(GUARD) and sig['protocol']==sha(LOCK)
    assert load(GUARD)['protocol']==sha(LOCK)
    verify_files(load(GUARD)['files']);verify_files(sig['files'])
def pack():
    check()
    a=Archive(RETRO,"""06　人工解剖标志回顾性核查

这是对全脑 C 可靠性的独立计算检查。60 位受试者在项目旧版本中用过，不能作为本次全新独立测试的额外人数。
两组人员与本轮训练、验证、配准主测试、规划测试以及莱顿补充组没有交叉。SNSX 使用未参与训练的 20 人，另有 LHSCPD 的 40 人。两组始终分开报告。
每人 1 份 T1w。按原文件空间原点生成 1 份零扰动和 3 份随机扰动。使用冻结的本轮 A、B、C。评分只用 3 份扰动，计 540 行。
reference/afids.json 是原空间人工标志及已知运动。原始 AFIDs 取发布版本的手工标注汇总值。使用 1、2 号定义 AC-PC 方向及中点，用 10 个中线标志和 11 对双侧标志的中点拟合正中面。以此建立参考坐标系，迁移和主测相同的 AC-PC 中心面。并没有专家单独标整块 FOV。
results/trials.csv 中 pass、angle_deg、normal_offset_mm 均相对这个人工参考系。c_pass 等为 A/B 相对全脑 C 的一致性。c_pass_manual_miss 表示与 C 达标但相对人工参考未达标，c_miss_manual_pass 为反向情况。达标要求夹角不超过 5°，法向偏移不超过 3 mm。
results/failures.json 列出 5 个刚性 A 可见解剖范围不足的试次，其中 1 个是零扰动。其余 4 个全部按未达标计入分母。连续误差只对有效输出汇总。
另外报告图谱 AFIDs 19、20 的连线方向和中点误差。其定义与项目胼胝体前后外缘参考线不同，不能用来证明外缘标点准确。
只需 Python 与 NumPy。解压取出 recheck_manual.py，在压缩包旁运行
python recheck_manual.py 06-retrospective-afids.zip --out check06.json
"""+CREDIT+COMMON)
    a.add('AFID-CITATIONS.txt',CREDIT)
    a.add('recheck_manual.py',HERE/'recheck_manual.py')
    failures=[]
    for r in load(ROSTER):
        for f in inputs(r):a.add('inputs/'+key(r)+'/'+f.name,f)
        for m,seq in load(predictions(r))['results'].items():
            for o in seq:
                if o['status']!='ok':failures.append(dict(id=r['id'],trial=o['trial'],method=m,reason=o['reason']))
    assert len(failures)==5 and sum(f['trial']!=0 for f in failures)==4
    a.add('results/failures.json',json.dumps(failures,indent=2))
    for k,f in [('reference/afids.json',DST/'reference.json'),('reference/index.csv',DST/'inputs.csv'),
        ('reference/protocol.json',LOCK),('reference/subjects.json',ROSTER)]:a.add(k,f)
    for group,d in [('SNSX',ROOT/'data/ds004470'),('LHSCPD',ROOT/'external/data')]:
        for k in ('LICENSE','README','dataset_description.json'):a.add('reference/'+group+'/'+k,d/k)
    for k in ('trials.csv','estimates.csv','metrics.csv','summary.json'):a.add('results/'+k,DST/k)
    a.finish()
    res=verify(RETRO)
    save(DST/'rescore.json',dict(archive_sha=sha(RETRO),checker=sha(HERE/'recheck_manual.py'),**res))
    print('Validated',res['trials'],'rows independently. Maximum error',res['max_abs'])
if __name__=='__main__':pack()
