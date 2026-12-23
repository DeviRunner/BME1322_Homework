"""Pack paired-field extension inputs, acquisition metadata, transforms and results."""
from . import MAN,HERE,OUT,WORK,save,load,sha,verify_files
from .release import Archive,DIST,COMMON
from .field_source import DIR,CATALOG,SOURCE,ORIGINS
from .field_runner import verify_design,LOCK,GUARD,DST,key,prediction
import json
from .render import csvrows
from .protocol import packet
FIELD=DIST/'05-cross-field-test.zip'

def pack():
    verify_design()
    results=load(MAN/'field_results.json')
    assert sha(GUARD)==results['guard'] and sha(LOCK)==results['protocol']
    verify_files(results['files']);verify_files(load(GUARD)['files'])
    archive=Archive(FIELD,"""05　跨场强补充实验

在主结果锁定后追加。三种配准方法及其超参数不变。该组不参与拟合或调整。
资料来自莱顿大学医学中心。Ruben van den Broek, Beatrice Lena, Andrew Webb.
Paired 64mT and 3T Brain MRI Scans of Healthy Subjects for Neuroimaging Research, version 3. Zenodo.
https://doi.org/10.5281/zenodo.15862148
原始数据与衍生定位像请保留随附的 MIT 许可。此包的定位像仅来自莱顿数据。SOURCES.txt 另列主项目的训练与其他独立实验来源。

全部 11 位具有两种场强的受试者。每人三种协议，每种有 T1w、T2w 和 FLAIR，合计 99 个体数据。
lf 是 64 mT 的首访第一组。lr 与 hr 分别是作者标为 lowres 和 highres 的两组 3T 序列。以 NIfTI 网格信息为准，重建后的体素尺寸与原始采集分辨率可能不同。
header 直接使用文件世界坐标原点，和主实验一致。grid 在加扰前仅将整幅图像物理几何中心移至原点。两者均不按解剖特征重新定位，不能据此推断实际磁体等中心位置。
reference/volumes.json 记录物理仿射，header_midpoint 为几何中心的 RAS+ 坐标。grid 先减去该坐标，之后按 reference/motion.json 所列变换加扰。header 直接加扰。每种约定含 396 份三片输入，含零扰动。每组按 33 次扰动逐人平均。
C.csv 中的矩阵将图谱坐标变换到当次模拟扫描坐标。C 是全脑配准参照。先在同一受试者内比较，再计算平均值和描述性区间。
results/failures.json 逐条列出包含零姿态在内的无解记录。无解不伪造位姿，达标率计为未达标，连续误差仅汇总有效结果。已知运动恢复同时要求该方法原姿态与扰动姿态有解。原点落在图像角落时全脑 C 也可能失效。
results/paired.csv 中 lf-lr、hr-lr 与 grid-header 表示带符号差值。每一项均基于同一受试者、对比度、运动的配对比较。
results/support.csv 仅按原始网格和位姿检查几何范围。scout_grid_pct 统计三个中心面像素落入可插值范围的比例。C_source_box_pct 为原始三维网格与 C 输入框的覆盖比例，按 25×25×25 等体积网格中心估计。两者均不能当作脑组织覆盖率。
不能将场强、设备、成像协议、分辨率和访视贡献完全拆开。FLAIR 和 64 mT 都没有在训练集中出现。此试验使用三张模拟定位像，未将作者的实采低场定位序列冒充三正交图像。
"""+COMMON)
    archive.add('Leiden-MIT-LICENSE.txt',DIR/'LICENSE.txt')
    failures=[]
    for r in load(SOURCE):
        for o in ORIGINS:
            for m,seq in load(prediction(r,o))['results'].items():
                for u in seq:
                    if u['status']!='ok':failures.append(dict(scan=key(r,o),trial=u['trial'],method=m,reason=u['reason']))
    assert len(failures)+len(csvrows(DST/'estimates.csv'))==2376
    archive.add('results/failures.json',json.dumps(failures,indent=2))
    rows=csvrows(DST/'packets.csv');assert len(rows)==792
    for row in rows:
        p=packet('field',row['scan'],int(row['trial']))
        assert sha(p)==row['sha']
        archive.add(row['packet'],p)
    for name,p in [('index.csv',DST/'packets.csv'),('volumes.json',SOURCE),('C.csv',DST/'C.csv'),
        ('motion.json',DST/'motion.json'),('protocol.json',LOCK),('subjects.json',CATALOG)]:
        archive.add('reference/'+name,p)
    support=load(OUT/'diagnostics/field_support.json')
    assert support['guard']==sha(GUARD)
    verify_files(support['files'])
    for f in ('estimates.csv','trials.csv','metrics.csv','summary.json','paired.json','paired.csv','support.csv','support.json'):
        archive.add('results/'+f,DST/f)
    archive.finish()
if __name__=='__main__':pack()
