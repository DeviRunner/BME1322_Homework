"""Build self-contained held-out packets with physically separate references and a portable estimator."""
from . import MAN,HERE,ROOT,DATA,WORK,OUT,MODELS,load,save,sha,sign,verify_files
from .reg_scores import BASES
from .protocol import GUARD,FROZEN,verify,packet
from .cohorts import records,label
from .motion import params,movement
from .render import csvrows
from .stats import csvfile
from .planning_data import ROSTER,LABELS,label_volume,real_plane
from .plan_runner import key,casepath
from .plan_protocol import GUARD as PG,checked
from .panel_defs import dataset
import numpy as np,nibabel as nib
from pathlib import Path
import argparse,zipfile,json,io,hashlib,shutil,time
DIST=HERE/'release'
REG=DIST/'01-registration-test.zip'
PLAN=DIST/'02-planning-test.zip'
MODEL=DIST/'03-trained-model.zip'
PAP=OUT/'paper_planes'
RIGHTS="""来源与使用范围

这些文件用于 BME1332 课程离线模拟。请保留原作者署名和许可。不得把重切结果用作受试者的临床扫描处方。
数据划分依据公开研究的受试者标识及文件摘要。不得尝试复识受试者。

配准测试和训练资料
IXI Dataset，EPSRC GR/S21533/02。IXI 衍生定位像和模板遵循 CC BY-SA 3.0。
https://brain-development.org/ixi-dataset/
https://creativecommons.org/licenses/by-sa/3.0/
Leipzig 7T，Gorgolewski 等，OpenNeuro ds001168 v1.0.1，CC0。https://doi.org/10.18112/openneuro.ds001168.v1.0.1
SNSX，OpenNeuro ds004470 v1.0.1，CC0。https://doi.org/10.18112/openneuro.ds004470.v1.0.1
UCLA CNP，Poldrack 等，OpenNeuro ds000030 v1.0.0，CC0。https://doi.org/10.18112/openneuro.ds000030.v1.0.0
MNI152NLin6Asym，TemplateFlow，MNI 许可，参见 MNI-LICENSE.txt。图谱标签来源与鸣谢见项目 atlas-agent/README.md。

规划测试
Chen 等，Scientific Data 2023，图 1。图像数据 CC0。https://doi.org/10.1038/s41597-023-02400-y 和 https://doi.org/10.6084/m9.figshare.23706033.v2
Saranathan 等，Scientific Data 2021，图 1。手工丘脑标注与影像 CC BY 4.0。https://doi.org/10.1038/s41597-021-01062-y 和 https://doi.org/10.5281/zenodo.5044472
Mikhael 等，Scientific Data 2019，图 5。Bastin, Wardlaw, Pernet & Mikhael，Edinburgh_NIH10，爱丁堡大学，CC BY 4.0。https://doi.org/10.1038/sdata.2019.1 和 https://doi.org/10.7488/ds/2239
28andHe，OpenNeuro ds005115 v1.2.0，CC0。https://doi.org/10.18112/openneuro.ds005115.v1.2.0
论文图注来源均按 CC BY 4.0 署名，图像做了面板裁切和缩放。切面索引由本项目检索，经过原始体数据重采样，未获原作者逐层核准。
https://creativecommons.org/licenses/by/4.0/
https://creativecommons.org/publicdomain/zero/1.0/
"""
COMMON="""
目录 inputs 仅放置匿名模型输入。每个 .npz 只含 images 和 pixel_to_scanner，可用 numpy.load(path, allow_pickle=False) 打开。
images 为 float32，形状 3×161×161，顺序为横断、冠状、矢状。三张图均通过扫描原点，面内 1.5 mm，层厚 5 mm。
pixel_to_scanner 为 3×4×4，作用于零起算的列、行、层、1 组成的列向量。坐标均为 RAS+ mm。
0.npz 为零扰动，1 至 3 每轴随机平移小于 10 mm，绕空间原点合成旋转小于 10°。
各对比度共用同一人的头动。HE01 为同一人的多次扫描，每次扫描有各自的姿态。
推理接口不得读取文件名中的受试者、序列或分组信息。reference 和 results 仅作事后评价，不能放入训练或选择模型。
完整原始全脑像保存在原项目本地。下载来源和使用条件见 SOURCES.txt。
"""
def arrayfile(**items):
    f=io.BytesIO();np.savez_compressed(f,**items);return f.getvalue()
class Archive:
    def __init__(self,p,desc):
        DIST.mkdir(exist_ok=True,parents=True);self.out=p;self.temp=p.with_suffix('.zip.partial')
        self.archive=zipfile.ZipFile(self.temp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=5)
        self.used={}
        self.add('README.txt',desc);self.add('SOURCES.txt',RIGHTS)
        self.add('MNI-LICENSE.txt',ROOT/'data/atlas/LICENSE.txt')
    def add(self,name,data):
        assert name not in self.used and not name.startswith(('/','\\')) and '..' not in Path(name).parts
        if isinstance(data,Path):data=data.read_bytes()
        if isinstance(data,str):data=data.encode('utf-8')
        self.used[name]=hashlib.sha256(data).hexdigest()
        compression=zipfile.ZIP_STORED if name.endswith(('.nii.gz','.png','.jpg','portable.npz','appearance.npz')) else zipfile.ZIP_DEFLATED
        self.archive.writestr(name,data,compress_type=compression)
    def finish(self):
        self.add('SHA256SUMS.txt',''.join(h+'  '+name+'\n' for name,h in self.used.items()))
        self.archive.close()
        with zipfile.ZipFile(self.temp) as z:
            assert set(z.namelist())==set(self.used)
            for p,h in self.used.items():
                assert hashlib.sha256(z.read(p)).hexdigest()==h
        self.temp.replace(self.out)
        print(self.out.name,len(self.used),'entries',self.out.stat().st_size,'bytes',sha(self.out),flush=True)
        save(DIST/(self.out.stem+'.json'),dict(entries=len(self.used),size=self.out.stat().st_size,sha256=sha(self.out)))
def registration():
    verify();verify_files(load(GUARD)['files']);verify_files(load(MAN/'registration_results.json')['files'])
    data=OUT/'registration'
    z=Archive(REG,"""01　配准独立测试
58 人，152 个体数据。主分析 T1w、T2w、PDw 共 130 份，另有同一批 22 名 Leipzig 受试者的 22 份定量 T1 图。
主测试 390 次，定量图挑战 66 次，各有额外的零扰动用于比较真实运动恢复能力。
C 为逐姿态独立全脑配准。reference/C.csv 包含 608 个图谱到扫描空间的 4×4 变换，矩阵字段 m00 至 m33。
reference/motion.json 保存精确的扫描空间运动。不要把 C 当作独立人工真值。results 提供所有方法的逐次指标和分组区间。
"""+COMMON)
    pack=csvrows(data/'packets.csv')
    for r in pack:
        r['packet']='inputs/'+r['scan']+'/'+r['trial']+'.npz'
        p=packet('reg',r['scan'],int(r['trial']));assert sha(p)==r['sha']
        z.add(r['packet'],p)
    csvfile(data/'archive_index.csv',pack);z.add("reference/index.csv",data/'archive_index.csv')
    c=[r for r in csvrows(data/'estimates.csv') if r['method']=='C'];assert len(c)==608
    csvfile(data/'C.csv',c)
    for k in ('C.csv','motion.json'):z.add('reference/'+k,data/k)
    inputs=[q for q in load(MAN/'images.json') if q['split']=='reg']
    save(data/'source_volumes.json',inputs)
    z.add('reference/source_volumes.json',data/'source_volumes.json')
    for f in ('estimates.csv','trials.csv','metrics.csv','repeatability.csv','paired_T2_PD.csv','summary.json','repeatability.json'):
        z.add('results/'+f,data/f)
    z.add('reference/reg_frozen.json',FROZEN)
    z.finish()
def write_paper_plane(k,b):
    from .ed_panel import path
    if k=='ed_sa':vol=path(5)
    else:vol=dataset(b['best']['scan'],b['best']['source_index'])
    p=b['plane'];idx=p['index_0'];ax=p['axis'];F=np.asarray(p['grid_to_native'])
    ob=nib.load(vol)
    sl=[slice(None)]*3;sl[ax]=idx
    im=np.asarray(ob.dataobj[tuple(sl)]).T
    other=[q for q in range(3) if q!=ax]
    mat=F[:,other+[ax,3]].copy()
    mat[:3,3]+=idx*F[:3,ax]
    assert im.shape==(ob.shape[other[1]],ob.shape[other[0]])
    assert abs((mat[:3,3]-np.asarray(p['position_native']))@np.asarray(p['normal_native']))<1.e-5
    return arrayfile(image=im,pixel_to_native=mat,slice_index0=np.array(idx),normal_native=np.array(p['normal_native']))
def planning():
    checked();verify_files(load(PG)['files']);verify_files(load(MAN/'planning_results.json')['files'])
    verify_files(load(PAP/'display_audit.json')['files'])
    data=OUT/'planning'
    z=Archive(PLAN,"""02　规划独立测试
模型使用固定的三片配准 B。规划策略 A 直接迁移，B 只改变预览层，C 利用原三片搜索，不追加定位像。
commands.json 是任务与模板，不含个体答案。reference/roster.json 列出多次扫描和受试者的从属关系。
reference/figures 中保存已确认面板的原论文裁块、重建预览和用于测量的原网格二维强度数组。
每个面板 .npz 含 image、pixel_to_native、slice_index0、normal_native。pixel_to_native 乘以 [列,行,0,1] 的列向量得到该被试原空间毫米坐标。图像按原体素轴顺序保存，显示窗和左右方向可能与论文不同。
reference/labels 下每份标注以正值体素中心 ijk 及 index_to_native 仿射矩阵保存。不同标注口径不可混合。
reference/availability.json 记录预定的 79 份输入中哪些文件未完整取得。reference/ed_alignment.json 记录 Edinburgh 原始影像和人工边界的方向核对。
results/locked_stacks.csv 在已知答案后寻找同一层组里最接近论文切面或包含目标最多的层。仅供排查，不是模型实际推荐层。
results/paired_plans.csv 比较同一人的 3T 与 7T 目标规划，先撤销已知扰动，再按作者提供的仿射变换映到 7T 空间。该映射只用于评估。
reference/acquired 中为同一位参与者的 40 次真实海马斜冠状 T2 层组。中心层只是可复现的几何参照。
reference/motion.json 按扫描编号给出已知运动。先把参考几何变换到加扰空间，或把规划逆变换回原始空间再评分。
results/plans 提供各次模型输出，预览层号从 1 起算。论文层号从 0 起算。项目已有不确定图不作为参考答案。
"""+COMMON)
    z.add('commands.json',MAN/'commands.json');z.add('reference/roster.json',ROSTER)
    z.add("reference/planning_frozen.json",MAN/'planning_frozen.json')
    z.add('reference/availability.json',MAN/'availability_audit.json')
    z.add('reference/ed_alignment.json',MAN/'ed_alignment.json')
    verify_files(load(OUT/'diagnostics/evidence.json')['files'])
    verify_files(load(OUT/'diagnostics/paired_evidence.json')['files'])
    for suffix in ('csv','json'):
        f='paired_plans.'+suffix
        z.add('results/'+f,OUT/'diagnostics'/f)
        f='locked_stacks.'+suffix
        z.add('results/'+f,OUT/'diagnostics'/f)
    z.add('reference/planes.json',data/'references.json')
    z.add('reference/display_audit.json',PAP/'display_audit.json')
    for k,b in load(data/'references.json').items():
        if not b['used']:continue
        for name in ('paper','match'):z.add('reference/figures/'+k+'_'+name+'.png',PAP/(k+'_'+name+'.png'))
        record=write_paper_plane(k,b)
        (PAP/(k+'.npz')).write_bytes(record)
        z.add('reference/figures/'+k+'.npz',record)
    motion={};index=[]
    for r in load(ROSTER)['rows']:
        scan=r['scan'];motion[scan]={}
        for t in range(4):
            src=packet('plan',scan,t);name='inputs/'+scan+'/'+str(t)+'.npz'
            z.add(name,src);z.add('results/plans/'+scan+'/'+str(t)+'.json',casepath(scan,t))
            motion[scan][str(t)]=params(movement('plan',key(r),t))
            index.append(dict(scan=scan,id=r['id'],trial=t,packet=name,sha=sha(src),tasks='|'.join(r['tasks']),
                           field_T=r['field_T'],contrast=r['contrast'],reference=r['kind']))
        if 'mask' in r:
            from .render_plan import target_mask
            v=label_volume(r)
            for k in r['tasks']:
                m,F=target_mask(r,v,k)
                q=np.argwhere(m).astype(np.int16)
                z.add('reference/labels/'+scan+'/'+k+'.npz',arrayfile(ijk=q,index_to_native=F))
        else:
            f=ROOT/r['acquired']['path'];assert sha(f)==r['acquired']['sha']
            z.add('reference/acquired/'+scan+'_T2w.nii.gz',f)
    save(data/'motion.json',motion);csvfile(data/'archive_index.csv',index)
    z.add("reference/index.csv",data/"archive_index.csv");z.add('reference/motion.json',data/'motion.json')
    for f in ('trials.csv','metrics.csv','summary.json','paper.csv','target.csv','acquired.csv','cohort.csv'):z.add('results/'+f,data/f)
    z.finish()
def model():
    verify()
    z=Archive(MODEL,"""03　离线模型与单例运行程序
解压并保留 scout-lab 和 atlas-agent 的相对位置。进入 scout-lab 目录，安装 Python 3.12 与 requirements.txt 中的依赖。
本包包含训练好的 B 网络、三种外观模板、A 的固定模板和 C 的全脑配准实现，以及 11 条离线目标指令。无需 API 或 GPU。
首次运行会从模型生成磁盘上的多分辨率模板，预留约 400 MB。输出文件请使用未占用的路径。
运行配准 A、B，同时固定 B 比较三种切片规划的示例命令
python -m abc_eval.standalone --scout example.npz --task hippocampus --output example-output.json
C 使用已经放在相应物理空间的整幅 NIfTI，示例命令
python -m abc_eval.standalone --full input.nii.gz --output full-output.json
C 在配准测试中的逐姿态结果已随 01 包提供。示例三片来自规划测试的 UNC10 7T，仅用于验证推理，禁止加入训练。
""")
    for rel in ('geometry.py','estimator.py','simulate.py','full_model.py','data/atlas/T1w.nii.gz','data/atlas/brain.nii.gz',
       'data/atlas/LICENSE.txt','plans/whole-acpc.json','plans/whole-callosal.json'):
        z.add('scout-lab/'+rel,ROOT/rel)
    for name in ('__init__','regions','agent','observe','rank','midline'):
        z.add('scout-lab/targeting/'+name+'.py',ROOT/'targeting'/(name+'.py'))
    for name in ('__init__','pyramid','portable','engine','plan_agent','standalone','train'):
        z.add('scout-lab/abc_eval/'+name+'.py',HERE/(name+'.py'))
    for name in ('reg_frozen.json','commands.json'):z.add('scout-lab/abc_eval/manifests/'+name,MAN/name)
    for name in ('atlas-data.js','README.md'):z.add('atlas-agent/'+name,ROOT.parent/'atlas-agent'/name)
    for name in ('fit.json','selection.json','T1_appearance.npz','T2_appearance.npz','PD_appearance.npz','cnn/cnn.json',
                 'cnn/export_test.json','cnn/portable.npz','cnn/model.pt','cnn/history.json'):
        z.add('scout-lab/abc_eval/models/'+name,MODELS/name)
    z.add('scout-lab/example.npz',packet('plan','UNC10_7T',2))
    z.add('scout-lab/requirements.txt','numpy==2.3.5\nscipy==1.16.3\nnibabel==5.3.2\nSimpleITK==2.5.3\n')
    z.finish()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('what',choices=['model','registration','planning','all']);a=p.parse_args()
    if a.what in ['model','all']:model()
    if a.what in ['registration','all']:registration()
    if a.what in ['planning','all']:planning()
