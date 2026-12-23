"use strict";
const {chromium}=require("playwright");
const fs=require("node:fs"),path=require("node:path"),{pathToFileURL}=require("node:url");
const assert=require("node:assert/strict"),crypto=require("node:crypto");
const dest=path.resolve(__dirname,"../.."),qa=path.join(__dirname,"work","qa");
fs.mkdirSync(qa,{recursive:true});
const chrome=[process.env.MRI_TEST_BROWSER,"C:/Program Files/Google/Chrome/Application/chrome.exe",
 "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"].find(p=>p&&fs.existsSync(p));
const url=pathToFileURL(path.join(dest,"Atlas-MRI-indirect.html")).href;
const errors=[],hash=b=>crypto.createHash("sha256").update(b).digest("hex");
(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:chrome,
    args:["--disable-background-networking","--disable-extensions","--no-first-run","--disable-gpu"]});
  try {
    const page=await browser.newPage({viewport:{width:1400,height:900},locale:"zh-CN",deviceScaleFactor:1});
    page.on("console",m=>{if(m.type()==="error")errors.push(m.text().slice(0,120))});
    page.on("pageerror",e=>errors.push(e.message));
    page.on("request",r=>{if(!r.url().startsWith("file:")&&!r.url().startsWith("data:"))errors.push(r.url().slice(0,80))});
    page.setDefaultTimeout(15000);
    const loc=s=>page.locator(s),click=s=>loc(s).click();
    await page.goto(url,{waitUntil:"load"});
    assert.deepEqual(errors,[]);
    await page.evaluate(()=>document.fonts.ready);
    await page.screenshot({path:path.join(qa,"overview.png")});
    const check=async()=>{
      const v=await page.evaluate(()=>[document.documentElement.scrollWidth,window.innerWidth,...[...document.querySelectorAll("section")].filter(s=>s.scrollWidth>s.clientWidth+1).map(s=>s.id||"section")]);
      assert(v[0]===v[1]&&v.length===2,v.join(" "));
    };
    await check();
    const read=async()=>{await page.evaluate(async()=>{await Promise.all([...document.images].map(i=>i.decode()))})};
    await read();await loc("#viewer").screenshot({path:path.join(qa,"case.png")});
    await loc("#pairs").screenshot({path:path.join(qa,"pairs.png")});
    assert.equal(await loc("#plots svg circle").count(),300);
    assert.equal(await loc("#pairs tbody tr").count(),4);
    assert.equal(await loc("#pairs .emph").count(),2);
    await click("#linear");await click("#linear");
    await loc("#cohort").selectOption("LHSCPD");await click("#worst");await read();
    await loc("#viewer").screenshot({path:path.join(qa,"outlier.png")});
    await click("#marks");assert(await loc("#prediction-dot").isHidden());
    await click("#marks");
    const total=await page.evaluate(async()=>{
      let seen=0;
      for(const k of ["pineal","pmj"]){
        activate(k);
        for(const g of groups){
          $("cohort").value=g;groupChanged();
          for(const id of [...$("person").options].map(r=>r.value))for(const t of [1,2,3]){
            $("person").value=id;$("trial").value=t;showCase();
            const x=D.gallery.find(r=>r.id===id&&r.trial===t&&r.cohort===g&&r.target===k);
            if(!x||Math.abs(D.examples[x.uid].agent-x.tre)>1e-6)throw Error("Score mismatch");
            await Promise.all([...document.images].map(i=>i.decode()));
            if($("actual").naturalWidth!==x.shape[0]||$("actual").naturalHeight!==x.shape[1]||
               $("reference").naturalWidth!==x.shape[0]||$("scouts").naturalWidth!==483)throw Error("Image dimensions");
            if(!$("verdict").innerText.includes(id))throw Error("Mismatched participant");
            seen++;
          }
        }
      }
      return seen;
    });
    assert.equal(total,360);
    assert.equal(await loc("#pairs .emph").count(),0);
    for(const link of await loc("#downloads a").all()){
      const want=await link.getAttribute("download"),to=path.join(qa,want);
      const promise=page.waitForEvent("download");await link.click();
      const download=await promise;await download.saveAs(to);
      assert.equal(hash(fs.readFileSync(to)),hash(fs.readFileSync(path.join(__dirname,"results",want))));
    }
    await page.setViewportSize({width:390,height:850});await click("[data-target=pineal]");
    await check();await loc("#snapshot").screenshot({path:path.join(qa,"mobile.png")});
    await page.setViewportSize({width:1360,height:1120});
    await page.evaluate(()=>document.body.classList.add("presentation"));
    for(const k of ["pineal","pmj"]){
      await click("[data-target="+k+"]");await loc("#snapshot").screenshot({path:path.join(dest,"Atlas-MRI-indirect-"+k+".png")});
    }
    assert.deepEqual(errors,[]);
    console.log("PASS: both targets, 360 image pairs + scouts, geometry, overlays, 5 byte-identical CSVs and layouts.");
  } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
