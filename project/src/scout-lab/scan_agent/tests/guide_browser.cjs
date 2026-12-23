"use strict";
const {chromium}=require("playwright"),fs=require("fs"),path=require("path"),assert=require("node:assert/strict");
const [url,folder,prompt,kind]=process.argv.slice(2);
const browserPath=["C:/Program Files/Google/Chrome/Application/chrome.exe",
 "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"].find(f=>fs.existsSync(f));
(async()=>{
 const browser=await chromium.launch({executablePath:browserPath,headless:true,
    args:["--disable-extensions","--disable-background-networking","--no-first-run","--disable-gpu"]});
 const page=await browser.newPage({viewport:{width:1440,height:920},locale:"zh-CN",acceptDownloads:true});
 const loc=q=>page.locator(q),vis=q=>loc(q).waitFor({state:"visible",timeout:45000}),click=q=>loc(q).click();
 const fill=t=>loc("#request").fill(t),pick=v=>loc("#guide-mode").selectOption(v);
 const basis=async v=>{await vis("#atlas");assert.equal(await loc("#basis").inputValue(),v)};
 const calls=[],errors=[];
 page.setDefaultTimeout(9500);
 page.on("pageerror",e=>{console.log(e.stack);errors.push(e.message)});
 page.on("response",r=>{if(r.status()>=400)errors.push(r.status()+" "+r.url())});
 await page.route("**/*",r=>{
    const u=r.request().url();
    if(u.startsWith(url)||/^(data|blob):/.test(u)){
      if(u.includes("/api/"))calls.push(u.split("/api/")[1]);r.continue()
    }else{errors.push("External resource");r.abort()}
 });
 async function shot(name,w=1440,h=920){
   await page.setViewportSize({width:w,height:h});
   await page.evaluate(()=>new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(()=>ok()))));
   const info=await page.evaluate(()=>({
      width:document.documentElement.scrollWidth,
      clipped:[...document.querySelectorAll("#guides[open] *, .guide-tools, .guide-evidence")].filter(el=>el.clientWidth&&el.scrollWidth>el.clientWidth+3).map(el=>el.id||el.className),
      height:document.documentElement.scrollHeight,
      button:Math.round(document.getElementById("confirm").getBoundingClientRect().bottom)}));
   console.log(name,JSON.stringify(info));
   assert(info.width<=w+1);assert.equal(info.clipped.length,0);
   await page.screenshot({fullPage:true,animations:"disabled",path:path.join(folder,name+".png")});
 }
 async function save(name){
   const download=page.waitForEvent("download");await click("#save-plan");
   const dest=path.join(folder,name+".json");await(await download).saveAs(dest);
   return JSON.parse(fs.readFileSync(dest,"utf8"));
 }
 try{
   await page.goto(url,{waitUntil:"networkidle"});
   assert.equal(await loc("#guide-mode").inputValue(),"fixed");
   await shot("home",1366,768);
   await click("#guide-open");await vis("#guides");
   assert.equal(await loc(".guide-row").count(),18);
   await loc("#guide-filter").selectOption("plan");assert.equal(await loc(".guide-row").count(),10);
   await loc("#guide-query").fill("海马");assert.equal(await loc(".guide-row").count(),2);
   await click('[data-code="hip_short"] summary');
   await shot("catalog");
   await loc("#guide-filter").selectOption("all");
   await loc("#guide-query").fill("联影");assert(await loc(".guide-row").count()>=4);
   await loc("#guide-query").fill("pc_mrv");await vis("[data-code=pc_mrv][open]");
   assert.match(await loc('.guide-row a').first().getAttribute('href'),/pdf#page=5/);
   await shot("mrv-mobile",375,820);await click("#guides [data-close]");
   await shot("home-mobile",360,780);
   await page.setViewportSize({width:1440,height:920});
   await fill("按联影 2D TOF MRV 扫一组静脉窦血管像。");await click("#auto");
   await vis("#feedback .guide-browse");await click("#feedback .guide-browse");await vis("[data-code=tof_mrv][open]");
   await click("#guides [data-close]");
   assert(!calls.includes("visit")&&!calls.includes("ai/interpret"));
   await fill("我想比较两侧海马的亚区");await click("#start");await basis("perpendicular");
   await shot("hip-atlas");await shot("hip-laptop",1366,768);
   await click("#rationale .guide-evidence summary");
   await vis("#rationale .guide-refs a:first-child");
   await shot("evidence");
   await loc("#basis").selectOption("stem");assert.match(await loc("#rationale").innerText(),/手动调整/);
   await click("#restore");await basis("perpendicular");
   await click("#edit");await pick("base");await click("#start");await basis("stem");
   assert.equal(await loc("#rationale .guide-evidence").count(),0);
   await click("#edit");await pick("retrieve");
   await fill("按西门子方案观察全脑轴位");await click("#start");await basis("callosal");
   await click("#edit");await fill("左侧海马，AC-PC 轴位，层厚 3 mm");await click("#start");await basis("acpc");
   assert.equal(await loc("#side").inputValue(),"left");assert.equal(await loc("#thickness").inputValue(),"3");
   await click("#edit");await pick("fixed");await fill("想看双侧海马的内部结构");await click("#start");await basis("perpendicular");
   await click("#confirm");await vis("#localize");await click("#localize");await vis("#acquire");
   await click("#more-info .guide-browse");await vis("[data-code=hip_short][open]");await click("#guides [data-close]");
   await click("#acquire");await vis("#results");const fixed=await save("fixed");
   assert.deepEqual([fixed.registration,fixed.strategy,fixed.protocol.id,fixed.protocol.applied,fixed.basis],["B","C","hip_short",true,"perpendicular"]);
   assert.equal(fixed.protocol.refs.length,2);
   assert(!calls.includes('ai/interpret'));
   if(kind==="replay"){
     await click("#new");await click("#reset-yes");await click("#mode-openai");
     await page.waitForSelector("#use-api:enabled");await click("#use-api");
     await pick("retrieve");await fill(prompt);await shot("rag-home");
     assert(!calls.includes("ai/interpret"));
     await click("#auto");await vis("#results");
     const r=await save("retrieval");
     assert.deepEqual([r.registration,r.strategy,r.protocol.id,r.protocol.via,r.protocol.applied,r.basis,r.target.side],["B","C","hip_long","model",true,"parallel","right"]);
     assert(!JSON.stringify(r).includes(prompt));
     await shot("rag-results");
     await click("#auto-info .guide-evidence summary");await vis("#auto-info .guide-refs a:first-child");
     await shot("rag-evidence",1366,768);await shot("rag-mobile",390,844);
     assert.equal(calls.filter(c=>c==='ai/interpret').length,1);
   }
   assert.deepEqual(errors,[]);
   console.log("PASS guide search, manual controls, citation, unsupported MRV, baseline switch, local + full export",kind);
 }catch(e){
   console.error(errors,calls);
   await page.screenshot({path:path.join(folder,"failure.png"),fullPage:true}).catch(()=>{});
   throw e;
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
