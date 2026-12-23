"""Input design from introductory text. No scan inference or figure scores are consulted."""
import re,xml.etree.ElementTree as ET,unicodedata
from . import LAB,WORK,digest,sha
ROOT=LAB/'abc_eval/data/papers'
CASES=[
 dict(key="CH",source=WORK/"Chu.xml",name="Chu 等，2025",area="海马亚区",heading="Background & Summary",para=4,
  begin="This dataset has already been utilized to develop Syn_SegNet",fig="Fig. 2c–j",
  url="https://www.nature.com/articles/s41597-025-04586-9",paper="https://www.nature.com/articles/s41597-025-04586-9/figures/2",
  data="https://doi.org/10.25452/figshare.plus.26075713.v1",
  prompt="我希望观察海马内部的结构，以便准确区分海马的各个亚区。",
  why="作者希望利用 7 T 合成改善 3 T 海马亚区分割。例图展示同一海马从前至后的八个位置。",
  note="原图为 7 T T2。模拟器只用同一人 7 T T1。八个窗口都评分，不能把其中最接近的一层当作自动推荐。"),
 dict(key="TH",source=ROOT/"thala/article.xml",name="Saranathan 等，2021",area="丘脑核团",heading="Background & Summary",para=4,
  begin="This allowed delineation of thalamic nuclei",fig="Fig. 1a",
  url="https://www.nature.com/articles/s41597-021-01062-y",paper="https://www.nature.com/articles/s41597-021-01062-y/figures/1",
  data="https://doi.org/10.5281/zenodo.5044472",
  prompt="我希望从结构 MRI 中辨认丘脑各核团的边界，为后续分割提供依据。",
  why="引言提出用常规结构像辨认丘脑核团。图 1a 展示一例白质抑制成像与人工分割。",
  note="作者也展示另一例轴位图 1b，但未可靠对应到个体。只对 1a 计分。使用发布的 7 T 白质抑制 MP-RAGE，属于非标准 T1 输入。"),
 dict(key="ED",source=ROOT/"sulci/article.xml",name="Mikhael 等，2019",area="皮层脑回边界",heading="Background & Summary",para=3,
  begin="The protocol describes 3 particular gyri",fig="Fig. 5a",
  url="https://www.nature.com/articles/sdata20191",paper="https://www.nature.com/articles/sdata20191/figures/5",
  data="https://doi.org/10.7488/ds/2239",
  prompt="我希望研究额上回、缘上回和扣带回的形态变异，辨认这三个脑回各自的边界。",
  why="原文同时提出三个脑回的分区任务。所选例图只演示其中左扣带回的双褶变异。",
  note="用原始 T1 扫描。作者展示的是 T1−T2 差分图，按 T2 体素索引及独立刚性映射评分。多目标任务可能优先规划另一个脑回。"),
 dict(key="TU",source=WORK/"Tullo.xml",name="Tullo 等，2018",area="基底节与丘脑",heading="Background and Summary",para=6,
  begin="In this paper, we detail the steps",fig="Fig. 3",
  url="https://pmc.ncbi.nlm.nih.gov/articles/PMC6007088/",paper="https://pmc.ncbi.nlm.nih.gov/articles/PMC6007088/#f3",
  data="https://github.com/CoBrALab/atlases/tree/master/5-atlas-subcortical",
  prompt="我想研究如何将基底节和丘脑图谱匹配到高分辨率 MRI，需要观察这些结构。",
  why="作者将基底节和丘脑图谱匹配到五套高分辨率 MRI。图 3 从三个正交方向展示其中一套。",
  note="用同一套公开 MINC 模板的 T1 图像。该图是模板而非未经处理的原始个体扫描。图中三个方向齐全，选向命中没有区分度。"),
 dict(key="UN",source=ROOT/"pair/article.xml",name="Chen 等，2023",area="配对全脑 MRI",heading="Background & Summary",para=4,
  begin="We expect that this dataset",fig="Fig. 1a",
  url="https://www.nature.com/articles/s41597-023-02400-y",paper="https://www.nature.com/articles/s41597-023-02400-y/figures/1",
  data="https://doi.org/10.6084/m9.figshare.23706033.v2",
  prompt="我想比较同一个人在 3 T 和 7 T 全脑结构 MRI 上显示的解剖细节，为影像合成研究提供配对资料。",
  why="作者希望用配对数据研究跨场强和跨对比度图像合成。图 1a 提供同一人两个场强的三视图。",
  note="原句包含跨序列合成，可能超出当前系统范围。补充问题只要求观察同一研究的全脑结构。两种场强各自独立规划，仍然只算一篇。"),
 dict(key="NF",source=WORK/"NFBS.xml",name="Puccio 等，2016",area="提取全脑",heading="Data description",para=1,
  begin="Brain extraction, also known as skull-stripping",fig="Fig. 1",
  url="https://pmc.ncbi.nlm.nih.gov/articles/PMC5080782/",paper="https://pmc.ncbi.nlm.nih.gov/articles/PMC5080782/#Fig1",
  data="https://preprocessed-connectomes-project.org/NFB_skullstripped/",
  prompt="我想观察全脑与周围非脑组织的分界，为提取脑组织和修正脑掩膜提供结构图像。",
  why="数据说明开篇界定去颅骨任务，图 1 以两个局部层面展示如何手工修正脑掩膜。",
  note="采用人工编辑后的两个参考窗。整脑提取并不要求正好推荐到示范层。红色是作者叠加的掩膜。")
]
def sentence(c):
    root=ET.parse(c['source']);sec=root.find('.//body/sec')
    assert sec.findtext('title')==c['heading']
    p=sec.findall('p')[c['para']-1]
    for node in p.iter('xref'):
        if node.get('ref-type')=='bibr':node.text=''
    raw=re.sub(r'\s+',' ',''.join(p.itertext())).strip()
    idx=raw.index(c['begin'])
    end=raw.index('.',idx)+1
    txt=raw[idx:end].replace(' ,',',').replace(' .','.').replace(',.','.')
    assert txt.endswith('.') and len(txt)<=240 and len(txt.split())>=10
    assert not re.search('axial|sagittal|coronal|transverse|slice number',txt,re.I)
    assert not re.search('冠状|矢状|轴位|横断|层厚|第.{1,3}层',c['prompt'])
    return txt
def manifest():
    studies=[]
    for c in CASES:
        root=ET.parse(c["source"])
        inp=sentence(c)
        # Report a short excerpt, keep a deterministic extractor for complete machine input.
        short=inp if len(inp.split())<=25 else ' '.join(inp.split()[:22])+' …'
        s={k:v for k,v in c.items()if k not in ('source','begin')}
        s.update(title=''.join(root.find('.//article-title').itertext()).strip(),
            doi=root.findtext('.//article-id[@pub-id-type="doi"]'),excerpt=short,nchar=len(inp),
            sha256=digest(inp),xml_sha256=sha(c["source"]),license='CC BY 4.0')
        studies.append(s)
    return studies
def texts():
    return [dict(id=c['key']+'-'+kind,request=sentence(c)if kind=='EN'else c['prompt'])for kind in ('EN','ZH')for c in CASES]
if __name__=='__main__':
    for t in texts():print(t['id'],len(t['request']),t['request'][:44])
