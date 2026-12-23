"use strict";
const {chromium}=require("playwright"),assert=require("node:assert/strict"),path=require("node:path");
const fs=require("node:fs"),crypto=require("node:crypto"),{pathToFileURL}=require("node:url");
const dir=path.resolve(__dirname), qa=path.join(dir,"work"),home=path.join(dir,"index.html");
fs.mkdirSync(qa,{recursive:true});
const url=pathToFileURL(home).href;
const sha=f=>crypto.createHash("sha256").update(fs.readFileSync(f)).digest("hex");
const executablePath=[process.env.MRI_TEST_BROWSER,"C:/Program Files/Google/Chrome/Application/chrome.exe","C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"].find(x=>x&&fs.existsSync(x));
const options={headless:true,downloadsPath:path.join(qa,"playwright-downloads"),args:["--disable-background-networking","--disable-extensions","--no-first-run","--disable-gpu"]};
if(executablePath)options.executablePath=executablePath;
(async()=>{
  const browser=await chromium.launch(options),errors=[];
  try {
    const page=await browser.newPage({viewport:{width:1340,height:1050},locale:"zh-CN",acceptDownloads:true});
    page.on("pageerror",e=>errors.push(e.message));
    page.on("console",m=>{if(m.type()==="error")errors.push(m.text().slice(0,160))});
    page.on("request",r=>{if(!/^(file:|data:)/.test(r.url()))errors.push(r.url().slice(0,100))});
    page.setDefaultTimeout(10000);
    const loc=s=>page.locator(s);
    const check=async()=>{
      const layout=await page.evaluate(()=>{
        const x=Array.from(document.querySelectorAll("header,main,nav,section,figure,table,td,.detail div,footer")).filter(e=>e.scrollWidth-e.clientWidth>2&&e.clientWidth>0);
        return [innerWidth,document.documentElement.scrollWidth,x.map(e=>e.tagName+" "+e.className+" "+(e.scrollWidth-e.clientWidth))];
      });
      assert.equal(layout[0],layout[1],JSON.stringify(layout));
      assert.deepEqual(layout[2],[],JSON.stringify(layout));
      assert.deepEqual(errors,[]);
    };
    const loaded=async()=>{
      const size=await loc("#figure").evaluate(async el=>{await el.decode();return [el.naturalWidth,el.naturalHeight]});
      assert.deepEqual(size,[2880,1620]);
    };
    const download=async(id,src)=>{
      const [file]=await Promise.all([page.waitForEvent("download"),loc(id).click()]);
      const dst=path.join(qa,"exports",file.suggestedFilename());
      console.log("check",file.suggestedFilename());
      await file.saveAs(dst);
      assert.equal(sha(dst),sha(src));
      return file.suggestedFilename();
    };
    await page.goto(url);await loaded();await check();
    await page.screenshot({path:path.join(qa,"report.png")});
    assert.equal(await loc("nav button").count(),7);
    const expected=[4,4,16,16,9,12,4];
    for(const lang of ["zh","en"]){
      await loc("#language").selectOption(lang);
      const f=path.join(dir,"figures",lang),files=fs.readdirSync(f).filter(n=>n.endsWith(".png")).sort();
      for(let i=0;i<7;i++){
        await loc("nav button").nth(i).click();await loaded();await check();
        assert.equal(await loc("#rows>tr").count(),expected[i]);
        const file=await download("#save",path.join(f,files[i]));
        assert.equal(file,files[i].replace(".png","_"+lang+".png"));
      }
    }
    assert.equal(await download("#csv",path.join(dir,"results","tests.csv")),"indirect_paired_tests.csv");
    for(const [key,n] of Object.entries({P:4,E:28,C:40,H:4,all:76})){
      await loc("#scope").selectOption(key);
      assert.equal(await loc("#rows>tr").count(),n);
      await check();
    }
    const btns=loc("#rows .check");
    for(const i of [0,1,5,11,18,19,26,28,49,54,75]){
      const b=btns.nth(i);await b.click();
      const dots=await loc(".detail svg rect").count();
      assert.ok(dots===20||dots===40);
      await check();await b.click();
    }
    await page.goto(url+"#fig5");await page.reload();await loaded();
    assert.equal(await loc("#rows>tr").count(),9);
    for(const width of [985,830,760,390,320]){
      await page.setViewportSize({width,height:940});
      await loc("#scope").selectOption("all");
      await check();
      await btns.nth(35).click();await check();
      if(width===390){
        await loc("#narrow").selectOption("4");await loaded();await check();
        await page.evaluate(()=>window.scrollTo(0,0));
        await page.screenshot({path:path.join(qa,"report-narrow.png")});
      }
    }
    assert.deepEqual(errors,[]);
    console.log("7 pages × 2 languages, 14 PNG downloads, CSV, 76 rows, pose details and mobile verified.");
  } finally {await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1});
