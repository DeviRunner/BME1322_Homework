"""Portable development-only archive. Verify every packed label against the original supervised transform."""
from . import WORK,MAN,HERE,MODELS,OUT,load,save,sha
from .protocol import verify
from .release import Archive,DIST
from .prepare import dest
from .motion import movement,count
from .cohorts import label
from .stats import csvfile
from .build import PACK,MID
from scipy.spatial.transform import Rotation
import numpy as np

BUNDLE=DIST/'04-training-set.zip'
def build():
    verify()
    fit=load(MODELS/'fit.json')
    trainer=load(MODELS/'cnn/cnn.json')
    assert sha(HERE/'train.py')==trainer['trainer'] and sha(MODELS/'fit.json')==trainer['source']
    assert sha(MAN/'development.json')==fit['split']
    where=OUT/'development'
    b=Archive(BUNDLE,"""04　卷积网络训练与验证数据

请将本包解压到单独的空目录。在解压根目录运行下面的命令。
python -m abc_eval.train --epochs 36 --batch 24 --seed 1332

该命令用现成训练张量和标签从头训练配准 B 的卷积网络，仅需 NumPy 和 PyTorch。原实验使用 PyTorch 2.2.1、Python 3.11 和 CUDA。
模型保存在 abc_eval/models/cnn。目录 original/ 只记录本次实验的训练曲线和原始参数摘要，供核对。外观模板、已选网络权重、刚性精配准和三种选层策略在 03-trained-model.zip 中。重训不会覆盖项目里的锁定模型。设备和软件版本变化时，数值可能略有不同。
压缩包不含两个独立测试集。按人分组，训练 92 人 / 204 份体数据 / 7344 例，验证 26 人 / 62 份体数据 / 186 例。禁止将验证集用作训练样本。

abc_eval/work/learning/ 的 train-X.npy 与 valid-X.npy 是 uint8 [N,3,161,161]。三个通道按横断、冠状、矢状排列。单个样本按第 12 与第 96 百分位归一化，截断至 0 到 1.2，乘 212.5 后取整。网络输入按 x/127.5-1 再缩放。
同名前缀 -Y.npz 的 pose 前 3 维是图谱锚点 (0,-17,7) 在扫描 RAS+ 中的毫米坐标，后 3 维为从图谱到扫描空间的旋转向量，单位为度。category 为 0=T1、1=T2、2=PD。subjects、scans 为分组标识，motion 是三轴平移，angle 是合成角。三片几何见 abc_eval/models/fit.json 的 development.*.geometry。
geometry/train.npz 和 geometry/valid.npz 按相同样本顺序另存两组完整的 4×4 刚体矩阵及三片几何。motion 把原始空间变到模拟扫描空间，scanner_from_atlas 把图谱坐标变到模拟扫描空间。几何单位为毫米。采集和标签来源见 geometry/volumes.csv。
请保留注记与来源。IXI 衍生图像按 CC BY-SA 3.0 使用。模型仅用于课程离线实验。
""")
    for py in ('__init__.py','train.py'):b.add('abc_eval/'+py,HERE/py)
    b.add('abc_eval/models/fit.json',MODELS/'fit.json')
    for f in ('cnn.json','history.json'):b.add('original/'+f,MODELS/'cnn'/f)
    logs=[];keys=set()
    for m in ('train','valid'):
        ref=fit['development'][m];n=ref['n']
        for file,md in (('X.npy','X'),('Y.npz','Y')):
            p=PACK/(m+'-'+file)
            assert sha(p)==ref[md]
            b.add('abc_eval/work/learning/'+p.name,p)
        with np.load(PACK/f'{m}-Y.npz',allow_pickle=False) as labels:
            y=labels['pose']
            scans=labels['scans']
            people=set(labels['subjects'])
            assert not people&keys
            keys|=people
            assert len(people)==ref['participants']
            motions=[];transforms=[]
            for row in load(MAN/'development.json'):
                if row['split']!=m or not row['accepted']:continue
                k=label(row)
                meta=load(dest(row)/'meta.json')
                assert sha(dest(row)/'meta.json')==row['hash']
                idx=np.nonzero(scans==k)[0]
                assert len(idx)==count(m) and idx[0]==len(motions)
                with np.load(dest(row)/'three.npz',allow_pickle=False) as data:
                    ts=data['motion'];gs=data['scanner_from_atlas']
                    np.testing.assert_allclose(ts@np.asarray(meta['native_from_atlas']),gs,atol=1e-5)
                    np.testing.assert_allclose(data['pixel_to_scanner'],ref['geometry'])
                    np.testing.assert_allclose(ts,np.stack([movement(m,row['id'],i+1) for i in range(len(idx))]),atol=1e-6)
                    motions.extend(ts);transforms.extend(gs)
                logs.append(dict(split=m,id=row['id'],scan=k,field_T=row['field_T'],site=row['site'],contrast=row['contrast'],
                     index0=idx[0],count=len(idx),source_sha256=meta['source'],supervision=meta['Qc'].get('source',''),flags='|'.join(meta['Qc']['flags'])))
            a=np.stack(motions);g=np.stack(transforms)
            np.testing.assert_allclose(g[:,:3,:3]@MID+g[:,:3,3],y[:,:3],atol=1e-5)
            np.testing.assert_allclose(Rotation.from_matrix(g[:,:3,:3]).as_rotvec(degrees=True),y[:,3:],atol=1e-5)
            np.testing.assert_allclose(labels['motion'],a[:,:3,3])
            np.testing.assert_allclose(labels['angle'],Rotation.from_matrix(a[:,:3,:3]).magnitude()*180/np.pi)
            assert len(a)==n and np.max(abs(a[:,:3,3]))<10 and np.max(labels['angle'])<10
            p=where/(m+'.npz');where.mkdir(parents=True,exist_ok=True)
            np.savez_compressed(p,motion=a,scanner_from_atlas=g,pixel_to_scanner=np.asarray(ref['geometry']))
            b.add('geometry/'+m+'.npz',p)
            print(m,len(a),'labels and transforms verified',flush=True)
    assert not keys&set(load(MAN/'subjects.json')['participants']['reg'])
    csvfile(where/'volumes.csv',logs);b.add('geometry/volumes.csv',where/'volumes.csv')
    b.finish()
if __name__=='__main__':build()
