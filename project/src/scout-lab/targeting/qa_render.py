"""Headless regression for a *disposable copy* of the authored local HTML.

Loads only this project's self-contained assets, with an isolated test profile.
No desktop interaction and no preexisting browser session or profile.
"""
from pathlib import Path
import os,subprocess,tempfile
from . import HERE
from .build_view import OUTPUT
from PIL import Image
QA=HERE/"work"/"qa"
test=r"""
<script>
(async()=>{
 const testName=location.search.slice(1);
 const verify=(ok,msg)=>{if(!ok)throw Error(msg)};
 const delay=ms=>new Promise(done=>setTimeout(done,ms));
 const marker=document.createElement("span");
 marker.style.cssText="position:fixed;top:1px;left:1px;padding:3px 7px;z-index:99999;background:#5de398;color:#002a19;font-weight:bold;font-size:12px";
 document.body.appendChild(marker);
 try{
   verify(db.panels.length===9&&Object.keys(db.targets).length===27,"Missing results");
   if(testName==="paper"){
     verify(document.querySelectorAll("#panels button").length===9,"panel list");
     $("#panels [data-value='3ax']").click();verify(app.textContent.includes("brain1"),"paper switch");
     $("#panels [data-value='2f']").click();$("#paperMode [data-value='base']").click();
     verify(app.textContent.includes("第 28 层"),"base layer");
     $("#paperMode [data-value='local']").click();
     verify(app.textContent.includes("第 19 层"),"recommended layer");
   }else if(testName==="scan"){
     $("#openScan").click();await delay(180);
     verify($("#layerNo").textContent==="19 / 58","wrong first slice");
     $("#plus").click();verify($("#layerNo").textContent==="20 / 58","advance");
     $("#minus").click();$("#truth").click();$("#fit").click();$("#truth").click();$("#fit").click();
     $("#contrast [data-value='T1']").click();$("#contrast [data-value='T2']").click();
     $("#scanMode [data-value='base']").click();$("#scanMode [data-value='rerank']").click();
     verify($("#layerNo").textContent==="18 / 58","area rerank");
     $("#scanMode [data-value='local']").click();
     await delay(1050);
     const cv=$("#scanCanvas"),rgba=cv.getContext("2d").getImageData(0,0,cv.width,cv.height).data;
     let a=0,b=0;
     for(let j=0;j<rgba.length;j+=4){if(rgba[j+1]-rgba[j]>50)a++;if(rgba[j]-rgba[j+1]>40)b++}
     verify(a>8&&b>8,"contours not visible "+a+" "+b);
   }else if(testName==="mid"){
     go("mid");await delay(100);
     $("#favorites [data-value='sub-124']").click();verify(app.textContent.includes("无法建立"),"rejection");
     $("#favorites [data-value='sub-C032']").click();$("#lines [data-value='callosal']").click();$("#lines [data-value='acpc']").click();
     await delay(250);verify(app.textContent.includes("5.44° → 2.56°"),"wrong metrics");
   }else if(testName==="try"){
     go("try");await delay(120);
     $("#examples [data-id='4']").click();verify(app.textContent.includes("请明确"),"abstain");
     $("#examples [data-id='2']").click();verify($$("#tryResult .prompt").length===2,"two targets");
   }else if(testName==="validation"||testName==="validation-narrow"){
     go("validation");await delay(150);verify($$("#persons button").length===18,"18 cases");
     $("#persons [data-person='chu-07']").click();verify($("#valCase").textContent.includes("07 号"),"participant");
     $("#valModels [data-value='A']").click();verify($("#valCase").textContent.includes("07 号"),"template A");
     $("#valMiss").click();verify($("#valCase").textContent.includes("整组未覆盖"),"failure message");
     $("#valLeft [data-value='rerank']").click();verify(valLeft==="rerank","rerank control");
     $("#valBest").click();verify(valId===db.validation.pairs.A.helpful,"most benefit");
     $("#valModels [data-value='C']").click();$("#valWorst").click();verify(valId===db.validation.pairs.C.worst,"least benefit");
     const first=$(".checkpics img").src;
     $("#valMasks").click();verify($(".checkpics img").src!==first,"mask change");$("#valMasks").click();
     window.scrollTo(0,0);
     if(testName==="validation-narrow"){
       const img=$(".checkpics img").getBoundingClientRect();
       verify(innerWidth===420&&img.left>=0&&img.right<=innerWidth+1&&img.width>210,"narrow scan width "+innerWidth+" "+img.width);
     }
   }else if(testName==="stats"){
     go("stats");await delay(100);verify($$("table").length===3,"tables");
   }
   await delay(500);
   verify(document.documentElement.scrollWidth<=innerWidth+1,"horizontal overflow");
   verify(Array.from(document.images).every(i=>i.complete&&i.naturalWidth>0),"undecoded image");
   marker.textContent="QA OK";
 }catch(e){marker.textContent="QA ERROR "+e.message+" / "+(window._problem||"");marker.style.background="#ff6347";marker.style.color="#fff";}
})();
</script>"""
def run():
    QA.mkdir(exist_ok=True,parents=True)
    page=QA/"qa.html"
    debug='<script>window._problem="";window.addEventListener("error",e=>window._problem+=String(e.message)+" L"+e.lineno+" C"+e.colno+" ");</script>'
    page.write_text(OUTPUT.read_text(encoding="utf8").replace("<head>","<head>"+debug).replace("</body>",test+"</body>"),encoding="utf8")
    browser=next(p for p in [Path("C:/Program Files/Google/Chrome/Application/chrome.exe"),
                 Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")] if p.is_file())
    with tempfile.TemporaryDirectory(dir=QA,ignore_cleanup_errors=True) as profile:
        for name,w,h in [("validation",1420,1140),("validation-narrow",420,920),("paper",1420,1010),("scan",1380,1050),("mid",1260,880),("try",1200,900),("stats",545,900)]:
            target=QA/(name+".png")
            address=page.as_uri()+"?"+name
            if name=="validation-narrow":
                # Chrome on Windows can enforce a minimum top-level CSS width of
                # 500. The iframe pins a real CSS layout viewport independently.
                frame=QA/"narrow.html"
                frame.write_text('<!doctype html><meta charset="utf-8"><style>body{margin:0;background:#eee}iframe{display:block;border:0}</style>'
                      f'<iframe width="{w}" height="{h}" src="qa.html?{name}"></iframe>',encoding="utf8")
                address=frame.as_uri()
                w,h=640,1150
            # Standard noninteractive command-line renderer. Test assertions live in qa.html.
            args=[str(browser),"--headless","--no-first-run","--no-default-browser-check",
                 "--disable-gpu","--run-all-compositor-stages-before-draw","--disable-smooth-scrolling",
                 "--disable-background-networking","--disable-sync","--disable-component-update",
                 "--disable-extensions","--hide-scrollbars","--force-device-scale-factor=1",
                 "--user-data-dir="+profile,f"--window-size={w},{h}","--virtual-time-budget=5200",
                 "--screenshot="+str(target),address]
            for attempt in range(2):
                cp=subprocess.run(args,timeout=60,capture_output=True,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
                if cp.returncode or not target.exists():raise RuntimeError(cp.stderr[-440:])
                im=Image.open(target).convert("RGB")
                if im.getcolors(1) is None:break
                print("Retrying blank frame",name,flush=True)
            green=im.getcolors(500000)
            active=sum(count for count,rgb in (green or []) if rgb==(93,227,152))
            print(name,im.size,"passed" if active>90 else "check screenshot",flush=True)
            im.thumbnail((940,800),Image.Resampling.LANCZOS)
            im.save(QA/(name+"-view.png"))
            if active<90:raise RuntimeError("Review "+name+" screenshot before release")
if __name__=="__main__":run()
