"use strict";
// Local-only UI geometry and record round-trip test. No actual reader data.
const {chromium}=require("playwright"),fs=require("node:fs"),path=require("node:path");
const {pathToFileURL}=require("node:url"),assert=require("node:assert/strict");
const file=path.resolve(__dirname,"../../Atlas-MRI-manual-FOV.html"),url=pathToFileURL(file).href;
const run=path.join(__dirname,"local"),datafile=path.join(run,"test-ui-only.json");
const executablePath=[process.env.MRI_TEST_BROWSER,"C:/Program Files/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"].find(p=>p&&fs.existsSync(p));
(async()=>{
  const browser=await chromium.launch({headless:true,executablePath,downloadsPath:run,args:["--disable-extensions","--disable-background-networking","--no-first-run","--disable-gpu"]});
  const errors=[];
  try{
    const page=await browser.newPage({viewport:{width:1366,height:830},locale:"zh-CN",acceptDownloads:true});
    page.setDefaultTimeout(8000);
    await page.route("**/*",r=>r.request().url()===url||r.request().url().startsWith('blob:')?r.continue():r.abort());
    page.on('pageerror',e=>errors.push(e.message));
    page.on('dialog',e=>e.accept());
    await page.goto(url);
    await page.waitForSelector('#overlay0 polygon');
    await page.screenshot({path:path.join(run,'reader.png'),fullPage:true});
    assert.equal(await page.locator('#case option').count(),125);
    assert.equal(await page.locator('svg image').count(),3);
    assert.equal(await page.locator('svg polyline').count(),2);
    assert.equal(await page.locator('svg polygon').count(),3);
    const centreline=await page.locator('#overlay0 polyline').getAttribute('points');
    assert.deepEqual(centreline.split(' ').map(p=>p.split(',').map(x=>Math.abs(+x))),[[0,110],[0,110]]);
    const bb=await page.locator('#scout0').boundingBox();
    await page.mouse.click(bb.x+bb.width*.57,bb.y+bb.height*.45);
    assert.ok(Math.abs(Number(await page.inputValue('#num0'))-21)<1.1);
    assert.ok(Math.abs(Number(await page.inputValue('#num1'))-15)<1.1);
    const geometry=await page.evaluate(()=>{
      const p=[-13.5,14.5,11,4,-7.5,11];
      return ['sagittal','axial'].map(view=>({view,p,R:basis(p,view)}));
    });
    fs.writeFileSync(path.join(run,'basis_check.json'),JSON.stringify(geometry));
    for(const t of geometry[0].p.keys()){
      await page.locator('#num'+t).fill(String(geometry[0].p[t]));
      await page.locator('#num'+t).blur();
    }
    await page.click('#save');
    assert.equal(await page.locator('#case').inputValue(),'1');
    await page.click('#skip');await page.click('#confirmSkip');
    assert.equal(await page.locator('#case').inputValue(),'2');
    await page.reload();
    assert.equal(await page.locator('#case').inputValue(),'2');
    await page.locator('#case').selectOption('0');
    assert.equal(await page.inputValue('#num0'),'-13.5');
    assert.equal(await page.inputValue('#num4'),'-7.5');
    const download=page.waitForEvent('download');
    await page.click('#export');await (await download).saveAs(datafile);
    const d=JSON.parse(fs.readFileSync(datafile,'utf8'));
    assert.equal(Object.keys(d.answers).length,2);
    assert.deepEqual(Object.values(d.answers)[0].pose,geometry[0].p);
    await page.locator('#reader').fill('TEST2');await page.locator('#reader').blur();
    assert.ok((await page.textContent('#count')).startsWith('0 / 125'));
    await page.locator('#reader').fill('R01');await page.locator('#reader').blur();
    await page.evaluate(()=>localStorage.clear());
    await page.reload();
    await page.locator('#file').setInputFiles(datafile);
    await page.waitForFunction(()=>document.getElementById('count').textContent.startsWith('2 / 125'));
    await page.locator('#group').selectOption('L');
    assert.equal(await page.locator('#case option').count(),40);
    assert.equal(await page.locator('#overlay0 polyline').count(),0);
    assert.equal(await page.locator('#overlay2 polyline').count(),1);
    await page.locator('#group').selectOption('S');
    assert.equal(await page.locator('#case option').count(),20);
    const n=await page.evaluate(async()=>{
      for(const z of DATA){
        for(const src of z.ims){
          const i=new Image();i.src=src;await i.decode();
          if(i.naturalWidth!==161||i.naturalHeight!==161)throw Error('Bad scout');
        }
      }
      return DATA.length;
    });
    assert.equal(n,185);
    for(const [width,height] of [[390,844],[820,900],[1280,720],[1366,830],[1680,1000]]){
      await page.setViewportSize({width,height});
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    }
    assert.deepEqual(errors,[]);
    console.log('555 scout images decoded, three groups, frame geometry, record import/export and five widths OK');
  } finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
