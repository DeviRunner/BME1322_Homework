"""Instrument only a transient local copy of our own report. No user browser profile, network, or external links."""
from pathlib import Path
import subprocess,tempfile,argparse
from . import WORK,read,save
from .report import REPORT
from PIL import Image
QA=WORK/'qa'
INJECT=r"""
<script>
(async()=>{
 const selector=location.search.slice(1);
 const assert=(z,s)=>{if(!z)throw Error(s)};
 const delay=ms=>new Promise(ok=>setTimeout(ok,ms));
 let err='';
 addEventListener('error',e=>err=e.message);
 const stamp=document.createElement('div');
 stamp.style.cssText='position:fixed;right:0;bottom:0;z-index:88888;color:white;background:#a02f31;padding:4px 26px;font:14px Segoe UI';
 stamp.textContent='TEST';document.body.append(stamp);
 try{
  await delay(150);
  assert(document.querySelector('#page h1'),'title');
  let scrolled=false;
  if(selector==='reg'||selector==='registration'||selector==='miniReg'){
    assert(groups.every(([k])=>selectReg(k).length===D.summary[k].n),'filter alignment');
    const change=(id,value)=>{let x=$(id);x.value=value;x.dispatchEvent(new Event('change'))};
    assert($('rg')&&$('rff')&&$('rslot'),'selectors');
    change('rg','T1map');assert(selectReg('T1map').length===66&&D.reg[rid].contrast==='T1map','quantitative');
    setBasis('callosal');assert(page.textContent.includes('胼胝体'),'callosal toggle');
    change('rg','weighted');setBasis('acpc');pickReg(examples[0],true);
    await delay(350);
    assert($('sc1').getContext('2d').getImageData(0,0,1,1).data[3]>0,'canvas image');
    const before=rid;document.querySelector('#regviewer .control button:last-child').click();assert(rid!==before,'advance');
    pickReg(examples[0],true);
    const slider=document.querySelector('#regviewer input[type=range]');slider.value=25;slider.dispatchEvent(new Event('input'));
    assert($('sliceNo').innerText==='25','slider');slider.value=17;slider.dispatchEvent(new Event('input'));
    if(selector==='reg')window.scrollTo(0,0);
    else {
      const section=$('regviewer');
      window.scrollTo({top:0,behavior:'instant'});
      page.replaceChildren(section);
      window.scrollTo({top:0,behavior:'instant'})
    }
  }else if(['review','manual','real','miniPlan','nearest','exercise'].includes(selector)){
    assert(D.casebook.length>300,'cases');
    assert(document.querySelector('#page .images'),'viewer');
    const old=pi;
    if(selector==='manual')chooseStudy('ED');
    if(selector==='real')chooseStudy('HE');
    if(selector==='exercise'){
      for(const [key0] of availableStudy()){
        chooseStudy(key0);
        const tags=U(caseList().map(v=>v.task));
        for(const task of tags){
          changeTask(task);assert(D.casebook[pi].task===task,'task '+task);
          const items=caseList();
          for(const j of [0,items.length-1]){
            selectPlan(D.casebook.indexOf(items[j]));
            assert($('pose').value===String(pi),'pose');
            assert(!/undefined|NaN/.test(page.innerText),'metadata');
          }
        }
      }
      for(const [k,o] of Object.entries(D.panels))if(o.used){
        openPanel(k);assert(D.casebook[pi].paper_panel===k,'figure '+k);
      }
      chooseStudy('paper');
    }
    if(selector==='nearest'){
      openPanel('a3_co');const section=$('nearest').parentElement;
      $('nearest').open=true;page.replaceChildren(section)
    }
    if(selector==='review'){
      moveCase(1);assert(pi!==old,'next');moveCase(-1);
      assert(D.casebook[pi].paper_panel,'article');
      toggleMask(false);toggleMask(true);
      const lamp=document.querySelector('input[aria-label=源影像显示亮度]');
      lamp.value=1.8;lamp.dispatchEvent(new Event('input'));
      assert(document.querySelector('.paper-strip .tile:last-child img').style.filter==='brightness(1.8)','brightness');
      lamp.value=1;lamp.dispatchEvent(new Event('input'));
    }
    window.scrollTo(0,0);
  }else if(['plan','decision','miniStudy','repeat','miniRepeat'].includes(selector)){
    changeGroup('THA');assert(page.textContent.includes('丘脑'),'manual');
    changeGroup('HE');assert(page.textContent.includes('40'),'sessions');
    changeGroup('UNC');
    if(selector==='decision'){
      const c=$('studyContent').parentElement;
      c.querySelectorAll('details').forEach(p=>p.open=true);
      page.replaceChildren(c);
    }
    if(selector==='repeat'||selector==='miniRepeat'){
      const area=[...page.querySelectorAll('section')].find(e=>e.querySelector('h2')?.textContent.includes('只改变头位'));
      area.querySelectorAll('details').forEach(p=>p.open=true);page.replaceChildren(area);
      assert(area.querySelectorAll('table').length===3,'repeat tables');
      assert(area.querySelectorAll('table')[2].tBodies[0].rows.length===11,'individual prompts');
      assert(area.textContent.includes('8.43'),'search replay');
    }
  }else if(['afid','miniAfid','afidTable'].includes(selector)){
    assert(Object.keys(D.human.cases).length===60,'retrospective rows');
    const change=(id,value)=>{let x=$(id);x.value=value;x.dispatchEvent(new Event('change'))};
    switchHumanGroup('LHSCPD');assert($('humanSubject').options.length===40,'LHSCPD');
    change('humanSubject',$('humanSubject').options[39].value);
    change('humanMove',2);
    switchLandmarks('cc');$('humanOverlay').click();
    assert(!humanOverlay&&humanTrial===2&&humanPts==='cc'&&page.innerText.includes('外缘真值'),'genu');
    $('humanOverlay').click();
    if(selector==='afid'){
      switchHumanGroup('SNSX');switchLandmarks('ac');change('humanMove',1);
      assert($('humanSubject').options.length===20&&humanTrial===1,'SNSX');
    }
    await delay(500);
    assert(page.querySelectorAll('.human-images canvas').length===4,'landmark views');
    for(const c of page.querySelectorAll('.human-images canvas'))assert(c.getContext('2d').getImageData(0,0,1,1).data[3]>0,'AFID canvas');
    if(selector==='afidTable'){
      const panels=[...page.querySelectorAll('section')].slice(2);
      page.replaceChildren(...panels);page.querySelectorAll('details').forEach(p=>p.open=true);
    }
  }else if(['field','miniField','fieldStatistics','fieldTablet'].includes(selector)){
    assert(Object.keys(D.extra.records).length===11,'extra people');
    const change=(id,value)=>{let x=$(id);x.value=value;x.dispatchEvent(new Event('change'))};
    const ids=Object.keys(D.extra.records);
    assert(document.querySelectorAll('.furow canvas').length===6,'fields');
    for(const id of ids)for(const [c] of fieldMods)for(const p of fieldKeys)
     for(const o of Object.keys(originLabels)){
      const a=D.extra.records[id][c][p][o];
      assert(a.length===3&&a.every(x=>x.scout.length===3),'paired images');
      assert(D.extra.summary[[o,p,c].join('/')].n===33,'paired denominator');
     }
    change('fieldID',ids[ids.length-1]);change('fieldMod','FLAIR');change('fieldTrial',2);change('fieldAxis',0);
    switchOrigin('grid');
    assert(fAxis===0&&fMod==='FLAIR'&&fTrial===2&&fID===ids.at(-1)&&fOrigin==='grid','change field settings');
    $('fieldLines').click();assert(!fLines,'toggle overlay');
    $('fieldLines').click();assert(fLines,'restore overlay');
    if(['field','fieldTablet'].includes(selector)){
      change('fieldID',ids[0]);change('fieldTrial',1);change('fieldAxis',2);
      switchFieldMod('T1');switchOrigin('header')
    }
    await delay(450);
    for(const c of document.querySelectorAll('.furow canvas'))assert(c.getContext('2d').getImageData(0,0,1,1).data[3]>0,'field canvas');
    if(selector==='fieldStatistics'){
      const panels=[...page.querySelectorAll('section')].slice(2);
      page.replaceChildren(...panels);page.querySelector('details').open=true;
      assert(page.innerText.includes('PD 模板'),'field branch');
    }
  }else if(selector==='data'||selector==='miniData'){
    assert(document.querySelectorAll('a').length>=10,'sources');
    assert(document.querySelectorAll('a[href$=".zip"]').length===4+Number(!!D.extra)+Number(!!D.human),'download count');
  }else{
    assert(document.getElementById('hero2'),'hero');
    await delay(350);
    assert($('hero0').getContext('2d').getImageData(0,0,1,1).data[3]>0,'hero render');
  }
  await delay(700);
  if(!scrolled)window.scrollTo({top:0,behavior:'instant'});
  const tiles=[...document.querySelectorAll('#page .tile')];
  if(tiles.length){tiles[0].click();assert(document.querySelector('dialog[open]'),'zoom');$('close').click()}
  await delay(250);
  for(const i of document.querySelectorAll('#page img'))assert(i.naturalWidth>0,'broken image');
  assert(!/undefined|NaN|\\[object Object\\]/.test(page.innerText),'number');
  assert(document.documentElement.scrollWidth<=innerWidth+3,'overflow '+document.documentElement.scrollWidth+' of '+innerWidth);
  if(selector.startsWith('mini')||selector==='mobile')assert(innerWidth<=420,'expected narrow preview');
  assert(!err,err);
  stamp.style.background='#008a70';
  stamp.textContent='OK';
 }catch(e){stamp.textContent=e.message;stamp.style.background='#c50040'}
})();
</script>
""".replace('\\\\[object Object\\\\]','\\[object Object\\]')
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--preview',action='store_true');parser.add_argument('--views',nargs='+')
    args=parser.parse_args()
    source=WORK/'report-preview.html' if args.preview else REPORT
    QA.mkdir(parents=True,exist_ok=True)
    chrome=next(p for p in (Path('C:/Program Files/Google/Chrome/Application/chrome.exe'),
       Path('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe')) if p.is_file())
    targets={'home':(1430,1060,'home'),'reg':(1420,1280,'reg'),'registration':(1340,1270,'reg'),
         'mobile':(420,1210,'home'),'miniReg':(412,1140,'reg'),'miniPlan':(420,1230,'review'),
         'miniData':(390,1210,'data'),'miniStudy':(375,1250,'plan'),'decision':(1430,1360,'plan'),
         'nearest':(1360,1250,'review'),'exercise':(1380,1290,'review'),
         'plan':(1430,1260,'plan'),'manual':(1340,1290,'review'),'real':(1340,1280,'review'),
         'review':(1430,1320,'review'),'data':(1400,1270,'data'),'repeat':(1390,1420,'plan'),'miniRepeat':(390,1340,'plan')}
    if not args.preview and '"extra":{"summary":' in read(source):
        targets.update(field=(1440,1470,'field'),miniField=(390,1420,'field'),fieldStatistics=(1390,1380,'field'),
                       fieldTablet=(775,1320,'field'))
    if not args.preview and '"human":{"cases":' in read(source):
        targets.update(afid=(1440,1410,'manual'),miniAfid=(390,1560,'manual'),afidTable=(1380,1430,'manual'))
    tested={}
    with tempfile.TemporaryDirectory(dir=QA,ignore_cleanup_errors=True) as td:
        html=Path(td)/'local_check.html'
        html.write_text(read(source).replace('</body>',INJECT+'</body>'),encoding='utf-8')
        for stage in args.views or list(targets):
            w,h,jump=targets[stage]
            dest=QA/(stage+'.png')
            url=html.resolve().as_uri()+'?'+stage+'#'+jump
            if w<520:
                # Some Chrome builds set a 500 CSS pixel minimum top-level window.
                narrow=Path(td)/'narrow.html'
                narrow.write_text(f'<!doctype html><meta charset="utf-8"><style>body{{margin:0;overflow:hidden}}</style><iframe style="border:0" width="{w}" height="{h-120}" src="{url}"></iframe>',encoding='utf-8')
                url=narrow.resolve().as_uri()
            cmd=[str(chrome),'--headless','--no-first-run','--no-default-browser-check',
                 '--disable-extensions','--disable-gpu','--run-all-compositor-stages-before-draw',
                 '--disable-smooth-scrolling','--disable-background-networking','--disable-sync',
                 '--user-data-dir='+str(Path(td)/'profile'),'--force-device-scale-factor=1',
                 f'--window-size={max(w,550)},{h}','--virtual-time-budget=7000','--screenshot='+str(dest),url]
            cp=subprocess.run(cmd,timeout=120,capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if cp.returncode or not dest.exists():
                raise RuntimeError(str(cp.returncode)+' '+str(cp.stderr[-340:]))
            with Image.open(dest) as im:
                colors=dict((v,k) for k,v in im.convert('RGB').crop((w-148,h-224,w,h)).getcolors(200000))
                a=colors.get((0,138,112),0)
                tested[stage]=a>270
                shot=im.crop((0,0,w,h-120)) if w<520 else im
                shot.thumbnail((1100,970),Image.Resampling.LANCZOS);shot.save(QA/f"{stage}_small.png")
            print(stage,'OK' if tested[stage] else 'review',a,flush=True)
    save(QA/('preview.json' if args.preview else ('partial.json' if args.views else 'final.json')),tested)
    if not all(tested.values()):raise RuntimeError('Inspect flagged render(s) in abc_eval/work/qa.')
if __name__=='__main__':main()
