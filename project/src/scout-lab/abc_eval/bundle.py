"""Portable results package. Keep the same relative download links as the local Chinese explorer.
The six ZIP archives remain byte-for-byte identical. No source volumes from data/ or work caches are included.
"""
from . import HERE,ROOT,OUT,MAN,MODELS,WORK,load,read,save,sha,verify_files
from .report import REPORT,reposition
from .brief import DEST,STEM
from .release import DIST
from pathlib import Path
import hashlib,json,re,shutil,zipfile,os
BASE=ROOT.parent
BUNDLE=BASE/'Atlas-MRI-ABC-evaluation.zip'
STAMP=OUT/'portable-bundle.json'
INTRO="""Atlas MRI  |  BME1332  |  课程仿真评估

解压后双击 Atlas-MRI-ABC.html，即可离线查看结果和逐例图像。所有统计和图像都内嵌在该文件中。
若要使用下载链接，请保留解压后的目录结构。浏览器可能需要先允许本地文件访问。
纸面阅读请打开 scout-lab/abc_eval/output/pdf/Atlas-MRI-evaluation.pdf。
术语定义、来源、样本量、建模流程和复算命令见 scout-lab/abc_eval/README.md。

scout-lab/abc_eval/release/ 中共有六份独立压缩包。
01    配准测试。对 3 张原点定位像比较 A、B，使用全脑 C 作为自动参照。
02    规划测试。固定配准 B，比较直接迁移、重选层及原三片搜索。可核对原论文面板及真实扫描几何。
03    模型及单例推理。解压至新的空目录运行，见包内的 README.txt。
04    CNN 训练与验证数据。与 03 分开解压。可用 PyTorch 从头训练。
05    11 人 64 mT / 3T 的配对补充测试，含 FLAIR 和两种原点约定。
06    60 人历史数据的人工标志回顾性核查。与其他样本分开解释。

在 scout-lab/abc_eval/ 内使用 Python 3.11+ 和 NumPy 即可直接复算，无需展开测试包。
python rescore.py release/01-registration-test.zip --out check01
python rescore.py release/02-planning-test.zip --out check02
python repeat_plan.py release/02-planning-test.zip --out repeat02
python rescore.py release/05-cross-field-test.zip --out check05
python recheck_manual.py release/06-retrospective-afids.zip --out check06.json

results/ 为原始得分、区间、核验结果。manifests/ 为划分、数据指纹和方案锁定记录。
scout-lab/abc_eval/ 下的其他项目脚本提供实现细节，部分依赖完整的原工作区和原始 MRI 下载。
独立推理和重训练请使用 03、04 自带的代码与说明。
本包保留三片输入和必要的参考资料，未包含全部原始下载体数据。
数据来源、图像修改与许可见各分包 README.txt、SOURCES.txt、附带许可文件及项目 README.md。
请保留原作者署名。仅用于课程研究，未实际连接扫描仪。全脑 C 可能有误差。结果不用于临床处方。
"""
def gather():
    files=[REPORT,HERE/'README.md',*HERE.glob('*.py')]
    for f in [OUT,MAN,HERE/'viewer',DIST,DEST]:
        for p in sorted(f.rglob('*')):
            if not p.is_file() or p==STAMP or p.suffix not in ('.py','.md','.js','.json','.html','.pdf','.csv','.png','.npz','.css','.zip'):continue
            if p.is_relative_to(OUT/'rescored') and p.parent.name not in {'verified_reg','verified_plan','crossfield'}:continue
            files.append(p)
    files.extend([MODELS/'fit.json',MODELS/'selection.json',MODELS/'cnn'/'cnn.json',MODELS/'cnn'/'export_test.json'])
    # Skip local maintenance code, keep the protocol sources and standalone programs.
    picked={p.resolve() for p in files if p!=Path(__file__).resolve()}
    assert len(picked)==len(files)-1
    assert all(p.is_file() and (p==REPORT or p.is_relative_to(HERE)) for p in picked)
    return {p.relative_to(BASE).as_posix():p for p in sorted(picked)}
def audit():
    links=[]
    files=gather()
    assert len([p for p in files if p.endswith('.zip')])==6
    assert sha(REPORT)==load(OUT/'viewer.json')['report']
    verify_files(load(OUT/'viewer.json')['source']);verify_files(load(OUT/'brief.json')['files'])
    verify_files(load(OUT/'comparison_manifest.json')['files'])
    verify_files(load(OUT/'diagnostics/field_B_audit.json')['files'])
    verify_files(load(OUT/'diagnostics/field_support.json')['files'])
    assert load(OUT/'integrity.json')['released_computations_verified']
    assert (DEST/(STEM+'.pdf')).stat().st_size>100000
    reposition()
    sources=[HERE/'viewer'/(k+'.js') for k in ('app','field','manual')]
    app='\n'.join(read(p) for p in sources)
    html=read(REPORT)
    for f in sources:assert read(f) in html
    assert all(k in html for k in ('"human":{"cases":','"extra":{"summary":','"reposition":','id="records"'))
    assert not re.search(r'<script[^>]*?\bsrc\s*=',html)
    for k in re.findall(r'href="(scout-lab/[^"]+)"',app):
        if '$' not in k:links.append((BASE,k))
    for k in re.findall(r"\['([^']+\.(?:json|csv|py))','[^']+'\]",app):
        links.append((OUT,k))
    for k in re.findall(r'\]\(([^)]+)\)',read(HERE/'README.md')):
        if not k.startswith(('https://','http://')):links.append((HERE,k.split('#')[0]))
    assert sum(1 for d,k in links if d==BASE and k.endswith('.zip'))==6
    for d,k in links:
        path=(d/k).resolve().relative_to(BASE).as_posix()
        if path not in files:raise ValueError('Missing linked member '+path)
    assert len(links)>60
    for p in DIST.glob('*.zip'):
        assert load(p.with_suffix('.json'))['sha256']==sha(p)
    print('Portable directory verified',len(files),'files',len(links),'relative links')
    return files,len(links)
def run():
    files,nlinks=audit()
    t=BUNDLE.with_suffix('.zip.part')
    if BUNDLE.exists() and (not STAMP.exists() or load(STAMP)['sha256']!=sha(BUNDLE)):
        raise FileExistsError('Do not overwrite an unknown bundle')
    members={}
    with zipfile.ZipFile(t,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=4,allowZip64=True) as z:
        text=INTRO.encode('utf-8-sig')
        z.writestr('START-HERE.txt',text)
        members['START-HERE.txt']=hashlib.sha256(text).hexdigest()
        for name,p in files.items():
            z.write(p,name,compress_type=zipfile.ZIP_STORED if p.suffix in ('.zip','.png','.npz','.pdf') else zipfile.ZIP_DEFLATED)
            members[name]=sha(p)
        z.writestr('SHA256SUMS.txt',''.join(h+'  '+name+'\n' for name,h in members.items()))
    with zipfile.ZipFile(t) as z:
        assert set(z.namelist())==set(members)|{'SHA256SUMS.txt'}
        for line in z.read('SHA256SUMS.txt').decode().splitlines():
            expected,name=line.split('  ',1)
            with z.open(name) as f:
                actual=hashlib.file_digest(f,'sha256').hexdigest()
                if actual!=expected or actual!=members[name]:raise ValueError(name)
    t.replace(BUNDLE)
    result=dict(name=BUNDLE.name,bytes=BUNDLE.stat().st_size,sha256=sha(BUNDLE),files=len(members)+1,
       links_checked=nlinks,web=sha(REPORT),pdf=sha(DEST/(STEM+'.pdf')),archives=6)
    save(STAMP,result)
    print(result)
if __name__=='__main__':run()
