// Offline smoke tests for the standalone appendix. No MRI server and no remote calls.
"use strict";
const {chromium}=require("playwright"),fs=require("node:fs"),path=require("node:path");
const {pathToFileURL}=require("node:url"),assert=require("node:assert/strict");
const file=path.resolve(__dirname,"../../results/position/explore.html");
const url=pathToFileURL(file).href;
const executablePath=[process.env.MRI_TEST_BROWSER,"C:/Program Files/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"].find(p=>p&&fs.existsSync(p));
(async()=>{
  const browser=await chromium.launch({headless:true,executablePath,
    args:["--disable-extensions","--disable-background-networking","--no-first-run","--disable-gpu"]});
  const errors=[],out=path.join(__dirname,'local');
  fs.mkdirSync(out,{recursive:true});
  try{
    const page=await browser.newPage({viewport:{width:1380,height:880},locale:"zh-CN"});
    await page.route("**/*",r=>r.request().url()===url?r.continue():r.abort());
    page.on('pageerror',e=>errors.push(e.message));
    await page.goto(url);
    await page.waitForSelector('tr.sel',{timeout:6000});
    await page.screenshot({path:path.join(out,'overview.png'),fullPage:true});
    await page.locator('#p0 .dot').first().focus();
    assert.equal(await page.locator('.dot.hi').count(),2);
    assert.ok((await page.textContent('#detail')).includes('编号'));
    await page.locator('#zoom').click();
    assert.equal(await page.locator('#p1 text').first().textContent(),'0');
    await page.locator('#zoom').click();
    await page.locator('#kind').selectOption('section');
    await page.locator('#group').selectOption('UNC_7T');
    await page.locator('#target').selectOption('7');
    assert.equal(await page.locator('#p0 .dot').count(),3);
    assert.equal(await page.locator('#old').textContent(),'D 1.98');
    await page.locator('#view').selectOption('sagittal');
    assert.equal(await page.locator('#p0 .dot').count(),0);
    assert.equal(await page.locator('#old').textContent(),'D —');
    await page.locator('#targets tr').nth(1).locator('button').click();
    assert.equal(await page.locator('#p0 .dot').count(),1);
    assert.equal(await page.locator('#old').textContent(),'D —');
    await page.locator('#kind').selectOption('volume');
    assert.equal(await page.locator('#p0 .dot').count(),10);
    await page.locator('#kind').selectOption('section');
    await page.locator('#view').selectOption('axial');
    await page.locator('#group').selectOption('UNC_3T');
    await page.locator('#target').selectOption('8');
    assert.equal(await page.locator('#new').textContent(),'D 2.75');
    await page.setViewportSize({width:390,height:840});
    await page.screenshot({path:path.join(out,'mobile.png'),fullPage:true});
    for(const width of [320,390,800,1024,1366]){
      await page.setViewportSize({width,height:840});
      const check=await page.evaluate(()=>({width:document.documentElement.scrollWidth,
          inner:window.innerWidth,scroll:document.querySelector('.scroll').scrollWidth,
          available:document.querySelector('.scroll').clientWidth}));
      assert.ok(check.width<=check.inner,JSON.stringify(check));
      assert.ok(check.scroll<=check.available,JSON.stringify(check));
    }
    const count = await page.evaluate(()=>{
      let count=0;
      const change=(el,v)=>{el.value=v;el.dispatchEvent(new Event('change'))};
      for(const k of ['point','section','volume']){
        change(document.getElementById('kind'),k);
        for(const g of [...document.querySelectorAll('#group option')].map(o=>o.value)){
          change(document.getElementById('group'),g);
          for(const v of ['axial','sagittal']){
            change(document.getElementById('view'),v);
            for(const t of [...document.querySelectorAll('#target option')].map(o=>o.value)){
              change(document.getElementById('target'),t);
              const selected = document.querySelector('tr.sel');
              const n = Number(selected.cells[1].textContent);
              if(n*2!==document.querySelectorAll('.dot').length)throw Error('point count');
              if(n<2 && selected.cells[2].textContent!=='—')throw Error('invalid dispersion');
              for(const p of document.querySelectorAll('svg .dot')){
                const box = p.getBBox();
                if(box.x<35||box.y<8||box.x+box.width>329||box.y+box.height>302)throw Error('plot limits');
              }
              count++;
            }
          }
        }
      }
      return count;
    });
    assert.equal(count,192);
    assert.deepEqual(errors,[]);
    console.log('Rendered all',count,'cohort, plane and target choices. Five viewport checks passed.');
  } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
