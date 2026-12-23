"""Publish an allow-listed, self-contained, auditable local results bundle. No API access."""
from . import *
from .audit_bundle import check
import re
from zipfile import ZipFile,ZIP_DEFLATED,ZIP_STORED
from pathlib import PurePosixPath

def make():
    if not __debug__: raise SystemExit('Run without -O')
    checkseal()
    pack=PROJECT/'Atlas-MRI-paper-scans.zip'
    lock=read(OUT/'scans_sealed.json')
    files={}
    def add(name,source):
        assert name not in files and source.is_file(),name
        assert not PurePosixPath(name).is_absolute() and '..'not in PurePosixPath(name).parts and '\\'not in name
        if source.suffix in ['.csv','.json','.jsonl','.md','.html']:
            b=source.read_bytes()
            assert not re.search(rb'(?i)(?:\b[A-Z]:[\\/]|OPENAI_API_KEY|BEARER\s|sk-[a-zA-Z0-9_-]{36,}|file://)',b),name
        files[name]=source
    add('report.pdf',PDF)
    add('view.html',WEB)
    add('references.html',PROJECT/'Atlas-MRI-paper-inputs.html')
    add('comparison.png',FIG/'01b_comparison.png')
    add('audit_bundle.py',D/'audit_bundle.py')
    for name in ('blind.json','queue.json','atlas.json','replies.jsonl'):add('inputs/'+name,WORK/name)
    for name in ('anatomy','anatomy_summary','local_ncc','scores','semantics','summary','trials'):
        for ext in ('.csv','.json'):add('results/'+name+ext,OUT/(name+ext))
    for name in ('validation_set.csv','windows.csv','panels.json','studies.json','signals.json','totals.json','protocol.json','intersections.json','scans_sealed.json','decisions_sealed.json','appearance_check.json'):
        add('results/'+name,OUT/name)
    for run in lock['results']:
        for f in ('plan.json','stack.nii.gz','recommended.png','done.json'):add('scans/'+run+'/'+f,scanpath(run)/f)
    for k in lock['simulators']:
        for f in ('input.npz','simulator.json','scout1.png','scout2.png','scout3.png'):add('scouts/'+k+'/'+f,WORK/'scouts'/k/f)
    assert len(lock['results'])==24 and len(lock['simulators'])==15
    notes="""# Atlas MRI · 验证 09  从论文研究目的到推荐层

请先解压。研究输入与原图在 [references.html](references.html)，可翻层的离线图集在 [view.html](view.html)，10 页结果见 [report.pdf](report.pdf)。[comparison.png](comparison.png) 将主测试有输出的四个案例并排展示。仅限课程研究模拟，不能向设备下发。

## 文件及坐标

- [inputs/blind.json](inputs/blind.json) 保存 12 条实际输入。EN 是主测试原句，ZH 是补充结构题。inputs/replies.jsonl 为 11 次结构化返回，另有 1 次本地预检停止。inputs/atlas.json 为图谱规划记录。
- [results/trials.csv](results/trials.csv) 是索引。以列 run 查找 scans 下的目录，以 volume 加 -p 和 trial 的组合查找 scouts。例如 CH-EN-CH7-p1 对应 CH7-p1。未启动的计划仅有状态记录。只有完成扫描的任务才有 NIfTI。
- scans/ 下各含 stack.nii.gz、recommended.png、plan.json 和 done.json。前两项是原始模拟层组及实际预览，后两项是规划与数据校验信息。第 3 轴为层序，preview 从 1 开始编号，读取数组时减 1。仿射将体素映射至虚拟扫描仪 RAS+ 毫米空间。显示图方向与三维查看器自动重排方向可能不同。
- scouts/ 下各有 3 张定位像 PNG 及输入 input.npz，后者只含 images 和 pixel_to_scanner。simulator.json 仅供复核，motion 从原始 RAS+ 映射到虚拟扫描空间。不同输入可复用同一摆位。
- [results/scores.csv](results/scores.csv) 通过 run 和 window 对应每个论文图窗及推荐层。验证脚本 audit_bundle.py 仅使用 Python 3 标准库，可在解压后运行 python audit_bundle.py 离线检查文件指纹、NIfTI 和几何。无需 API、训练模型或原始全脑数据。
- 本地研究资料包没有打包原始 MRI 全卷、论文全文或模型权重。研究图版和数据来源列在 [results/studies.json](results/studies.json)，原图裁示沿用原署名和许可。使用衍生扫描数据请遵守各来源的数据使用条款。

"""
    doc=(OUT/'README.md').read_text(encoding='utf8')
    section=doc[doc.index('## 英文原句'):doc.index('在本项目根目录执行')]
    section=re.sub(r'\]\(([\w_.-]+\.(?:csv|json))\)',r'](results/\1)',section)
    notes+=section+doc[doc.index('本次按原图可追溯性'):]
    extra={'README.md':notes.encode('utf8')}
    hashes={k:sha(v) for k,v in files.items()}
    hashes.update({k:hashlib.sha256(v).hexdigest()for k,v in extra.items()})
    extra['manifest.json']=json.dumps({'version':'paper-1','sha256':hashes},indent=2,sort_keys=True).encode()
    tmp=pack.with_suffix('.partial.zip')
    with ZipFile(tmp,'w',compression=ZIP_DEFLATED,compresslevel=5,allowZip64=True) as z:
        for name,b in extra.items():z.writestr(name,b)
        for name,f in files.items():
            z.write(f,name,compress_type=ZIP_STORED if f.suffix in ['.png','.gz','.npz']else ZIP_DEFLATED)
    with ZipFile(tmp) as z:
        names=z.namelist()
        assert len(names)==len(set(names)) and z.testzip() is None
        assert set(names)==set(hashes)|{'manifest.json'}
        assert sum(n.endswith('/stack.nii.gz')for n in names)==24
        assert sum(n.startswith('scouts/')and n.endswith('.png')for n in names)==45
        assert not any('..'in PurePosixPath(n).parts or PurePosixPath(n).is_absolute() for n in names)
        txt=z.read('README.md').decode()
        for m in re.findall(r'\]\(([^)]+)\)',txt):assert m.startswith('https://')or m in names,m
        check(z.read)
    tmp.replace(pack)
    write(OUT/'delivery.json',{'files':{f.name:{'sha256':sha(f),'bytes':f.stat().st_size}for f in (pack,WEB,PDF,PROJECT/'Atlas-MRI-paper-inputs.html',FIG/'01b_comparison.png')},'verified_entries':len(names)})
    print(pack.name,pack.stat().st_size,sha(pack))
if __name__=='__main__':make()
