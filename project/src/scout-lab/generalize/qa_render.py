"""Disposable, offline Chromium render checks for new teaching artifacts."""
from pathlib import Path
import subprocess,threading,tempfile
from PIL import Image
from . import WORK
from .report import DEST
from targeting.live import create
QA=WORK/"qa"
SCRIPT=r"""
<script>
(async()=>{
const view=location.search.slice(1);
const guard=(v,e)=>{if(!v)throw Error(e)};
const delay=ms=>new Promise(ok=>setTimeout(ok,ms));
const spot=document.createElement('div');
spot.style.cssText='position:fixed;top:0;left:0;z-index:20000;padding:3px 6px;color:white;background:#b5175b;font:14px sans-serif';
spot.textContent="TEST";
document.body.append(spot);
try{
 if(location.protocol==="http:"){
   go("try");await delay(250);
   guard($("#initial").value==="c2"&&$("#initial").options.length===3,"default or options");
   guard($("#source").options.length===112,"cohorts");
   guard($("#source").options[0].value==="prisma-01","real example");
   $("#initial").value="calibrated";$("#initial").dispatchEvent(new Event("change"));
   guard($("#modelHelp").textContent.includes("7T"),"control");
   $("#initial").value="c2";$("#initial").dispatchEvent(new Event("change"));
   $("#source").value="IXI002";$("#source").dispatchEvent(new Event("change"));
   guard(initial==="c2"&&sourceSub==="IXI002","active values");
 }else{
   guard(Object.keys(G).length===86,"gallery size");
   guard($("#overviewCards").textContent.includes("27/40"),"primary");
   guard($("#site").value==="LHSCPD"&&$("#subject").options.length===40,"case count");
   let select=(name,v)=>{$("#"+name).value=v;$("#"+name).dispatchEvent(new Event("change"))};
   select("site","Real");guard($("#subject").value==="Prisma-01"&&$("#caseWarn").textContent.includes("实采"),"real case");
   select("site","LHSCPD");
   select("change","failed");
   guard($("#subject").value==="sub-124"&&$("#shotC2 img")===null,"rejection");
   select("change","gain");guard($("#subject").options.length===22,"gains");
   const init=$("#subject").value;$("#next").click();guard($("#subject").value!==init,"next");$("#prev").click();
   select("change","loss");guard($("#subject").options.length===3,"losses");
   select("site","SNSX");guard(!$("#empty").hidden,"empty group");
   select("change","all");select("site","HH");guard($("#subject").options.length===6,"IXI group");
   select("site","LHSCPD");select("subject","sub-106");
   const first=$("#shotC2 img").src;
   $('[data-layer="2"]').click();guard($("#shotC2 img").src!==first,"other slice");
   $('[data-layer="1"]').click();
   const n=$$("#p2 line").length;guard(n===3,"line count");
   $('[data-show="C"]').click();guard($$("#p2 line").length===2,"line toggle");$('[data-show="C"]').click();
   guard($("#autoTable").textContent.includes("24/26"),"auto");
   guard($("#fitTable").textContent.includes("Hammersmith"),"fit");
   guard($("#roiCsv")&&$("#repCsv")&&$("#regCsv"),"csv");
   guard($("#control").textContent.includes("R12"),"control");
   if(view==="gallery-real")select("site","Real");
   await delay(440);
   guard(Array.from(document.images).every(v=>v.complete&&v.naturalWidth>0),"image decode");
   const section=view.includes("gallery")?".viewer":view.includes("training")?"#training":view.includes("robust")?"#stability":null;
   // Keep the page's own layout. A negative body offset on the QA copy avoids
   // Chromium capturing an empty compositor layer mid-scroll on Windows.
   if(section)document.body.style.marginTop=(-$(section).getBoundingClientRect().top)+"px";
 }
 await delay(380);
 guard(document.documentElement.scrollWidth<=innerWidth+1,"overflow");
 spot.textContent="OK";spot.style.background="#5de398";spot.style.color="#0b2923";
}catch(e){spot.textContent="ERROR "+e.message}
})();
</script>"""
def render():
    QA.mkdir(exist_ok=True,parents=True)
    chrome=next(p for p in [Path("C:/Program Files/Google/Chrome/Application/chrome.exe"),
                           Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")] if p.is_file())
    page=QA/"run.html"
    page.write_text(DEST.read_text(encoding="utf8").replace("</body>",SCRIPT+"</body>"),encoding="utf8")
    errors=[]
    with create(0) as service,tempfile.TemporaryDirectory(dir=QA,ignore_cleanup_errors=True) as profile:
        service.page=service.page.replace(b"</body>",SCRIPT.encode()+b"</body>")
        threading.Thread(target=service.serve_forever,daemon=True).start()
        try:
            for key,w,h in [("overview",1330,1200),("gallery",1240,1240),("gallery-real",1200,1330),("gallery-small",400,960),
                            ("robust",1220,1180),("training",1250,1100),("live",1320,1050)]:
                addr=page.as_uri()+"?"+key
                if key=="live":addr="http://"+service.authority+"/#try"
                if w<500:
                    fp=QA/"narrow.html"
                    fp.write_text(f'<meta charset="utf-8"><style>body{{margin:0}}</style><iframe width="{w}" height="{h}" src="run.html?{key}" style="border:none"></iframe>',encoding="utf8")
                    addr=fp.as_uri();w=630;h+=120
                output=QA/(key+".png")
                args=[str(chrome),"--headless","--no-first-run","--no-default-browser-check",
                      "--disable-gpu","--run-all-compositor-stages-before-draw","--disable-smooth-scrolling",
                      "--disable-background-networking","--disable-sync","--disable-component-update",
                      "--disable-extensions","--hide-scrollbars","--force-device-scale-factor=1",
                      "--user-data-dir="+profile,f"--window-size={w},{h}","--virtual-time-budget=5000",
                      "--screenshot="+str(output),addr]
                for attempt in range(3):
                    cp=subprocess.run(args,capture_output=True,timeout=60,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
                    if cp.returncode or not output.exists():raise RuntimeError(cp.stderr[-350:])
                    im=Image.open(output).convert("RGB")
                    if im.getcolors(1) is None:break
                n=sum(a for a,c in im.crop((0,0,31,22)).getcolors(1000) if c==(93,227,152))
                ok=n>85
                print(key,"passed" if ok else "inspect",flush=True)
                im.thumbnail((900,800),Image.Resampling.LANCZOS)
                im.save(QA/(key+"-thumb.png"))
                if not ok:errors.append(key)
        finally:service.shutdown()
    if errors:raise ValueError(errors)
if __name__=="__main__":render()
