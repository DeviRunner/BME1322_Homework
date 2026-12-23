// Exercise the offline viewer with sandbox UI test fixtures, never real reader files.
"use strict";
const {chromium}=require("playwright"),fs=require("node:fs"),path=require("node:path");
const {pathToFileURL}=require("node:url"),assert=require("node:assert/strict");
const url=pathToFileURL(path.resolve(__dirname,"../../results/acquired_fov/manual_score.html")).href;
const run=path.join(__dirname,'local');
const executablePath=[process.env.MRI_TEST_BROWSER,"C:/Program Files/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"].find(p=>p&&fs.existsSync(p));
(async()=>{
  const browser=await chromium.launch({headless:true,executablePath,downloadsPath:run,
       args:["--disable-extensions","--disable-background-networking","--no-first-run","--disable-gpu"]});
  try{
    const page=await browser.newPage({viewport:{width:1280,height:770},locale:"zh-CN",acceptDownloads:true});
    await page.route("**/*",r=>r.request().url()===url||r.request().url().startsWith('blob:')?r.continue():r.abort());
    const errors=[];page.on('pageerror',e=>errors.push(e.message));
    await page.goto(url);
    await page.screenshot({path:path.join(run,'empty-score.png'),fullPage:true});
    assert.ok(await page.locator('#scores').isHidden());
    await page.locator('#file').setInputFiles(path.join(run,'test-ui-only.json'));
    await page.waitForSelector('#scores');
    assert.equal(await page.locator('#body tr:first-child td:nth-child(2)').textContent(),'1 / 125');
    assert.equal(await page.locator('#body tr:first-child td:nth-child(3)').textContent(),'1');
    assert.equal(await page.locator('#body tr:first-child td:nth-child(5)').textContent(),'—');
    const report=await page.evaluate(()=>{
      const fixture={reader:'TEST',schema:ref.schema,version:ref.version,answers:{}};
      const v=[-13.5,14.5,11,4,-7.5,11];
      for(const [k,r] of Object.entries(ref.cases))fixture.answers[k]={state:'confirmed',pose:v};
      const all=score(fixture);
      let invalid=false;
      try{score({...fixture,version:'bad'})}catch(e){invalid=true}
      const masks=Object.values(ref.cases).map(r=>maskFits(r,v));
      return {gui:all.map(x=>x.gui_mm),all,masks,probe:['axial','sagittal'].map(x=>local([14,8,3],v,x)),invalid};
    });
    assert.equal(report.invalid,true);
    assert.deepEqual(report.all.map(x=>x.gui_mask_complete),[125,18,20]);
    assert.ok(Math.abs(report.all[0].gui_8roi_mm-2.64724383)<1e-6);
    fs.writeFileSync(path.join(run,'score-check.json'),JSON.stringify(report));
    const download=page.waitForEvent('download',{timeout:7000});await page.click('#save');
    const d=await download;assert.equal(await d.failure(),null);
    await page.setViewportSize({width:1366,height:845});
    await page.screenshot({path:path.join(run,'partial-score.png'),fullPage:true});
    for(const width of [412,820,1280]) {
      await page.setViewportSize({width,height:870});
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    }
    assert.deepEqual(errors,[]);
    console.log('Offline reader import, missing-case handling, version checks, export and reference calculation OK');
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
