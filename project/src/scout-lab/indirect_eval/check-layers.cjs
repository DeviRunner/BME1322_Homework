"use strict";
const {chromium}=require("playwright");
const path=require("node:path"),fs=require("node:fs"),assert=require("node:assert/strict");
const {pathToFileURL,fileURLToPath}=require("node:url");
const chrome=[process.env.MRI_TEST_BROWSER,"C:/Program Files/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"].find(p=>p&&fs.existsSync(p));
const dest=path.join(__dirname,"work","qa");fs.mkdirSync(dest,{recursive:true});
const url=pathToFileURL(path.join(__dirname,"results","layers.html")).href;
(async()=>{
 const browser=await chromium.launch({executablePath:chrome,headless:true,args:["--disable-background-networking","--disable-gpu","--no-first-run"]});
 try{
  const page=await browser.newPage({viewport:{width:1366,height:835},locale:"zh-CN"});
  const errors=[];
  page.on("pageerror",e=>errors.push(e.message));
  page.on("requestfailed",r=>{if(!r.failure()?.errorText?.includes("ABORTED"))errors.push(r.url())});
  await page.goto(url);await page.evaluate(()=>document.getElementById("strip").decode());
  await page.screenshot({path:path.join(dest,"layers.png"),fullPage:true});
  assert.deepEqual(errors,[]);
  const l=id=>page.locator("#"+id);
  assert.equal(await l("layer").inputValue(),"10");assert(await l("manual").isVisible());
  await l("prev").click();assert.equal(await l("layer").inputValue(),"9");assert(await l("manual").isHidden());
  await l("home").click();await l("overlay").click();assert(await l("estimated").isHidden());
  await l("overlay").click();await l("group").selectOption("LHSCPD");
  const test=await page.evaluate(async()=>{
    let n=0,miss=0;const files=[];
    for(const group of ["SNSX","LHSCPD"]){
      el("group").value=group;list();
      for(const a of records.filter(x=>x.cohort===group)){
        el("key").value=a.target;el("id").value=a.id;el("pose").value=a.trial;load();
        await el("strip").decode();
        if(el("strip").naturalWidth!==a.shape[0]*19||el("strip").naturalHeight!==a.shape[1])throw Error("Grid mismatch");
        files.push(el("download").href);
        const point=Math.abs(a.dn)<=9.5&&Math.abs(a.du)<=a.fov[0]/2&&Math.abs(a.dv)<=a.fov[1]/2;
        if(!point)miss++;
        if(el("jump").disabled===point)throw Error("Visibility mismatch");
        for(let i=1;i<=19;i++){
          move(i);
          if(el("manual").hidden===(point&&Math.abs(10+a.dn-i)<=.5))throw Error("Wrong point slice");
          if(el("estimated").hidden===(i===10))throw Error("Wrong estimate");
          n++;
        }
      }
    }
    return {files,miss,n};
  });
  assert.equal(test.n,6840);assert.equal(test.miss,21);
  assert.equal(new Set(test.files).size,360);
  for(const p of test.files)assert(fs.statSync(fileURLToPath(p)).size>0);
  await page.setViewportSize({width:360,height:770});
  assert(await page.evaluate(()=>document.documentElement.scrollWidth===innerWidth));
  await page.screenshot({path:path.join(dest,"layers-mobile.png"),fullPage:true});
  assert.deepEqual(errors,[]);
  console.log("PASS: 6840 layer displays, 360 NIfTI links, 21 out-of-stack cases, desktop and mobile.");
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
