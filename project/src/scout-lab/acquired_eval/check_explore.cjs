"use strict";
const {chromium}=require("playwright"),fs=require("node:fs"),path=require("node:path");
const {pathToFileURL}=require("node:url"),assert=require("node:assert/strict");
const url=pathToFileURL(path.resolve(__dirname,"../../results/acquired_fov/explore.html")).href;
const report=pathToFileURL(path.resolve(__dirname,"../../results/acquired_fov/index.html")).href;
const dir=path.join(__dirname,'local');
const executablePath=[process.env.MRI_TEST_BROWSER,"C:/Program Files/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"].find(p=>p&&fs.existsSync(p));
(async()=>{
  const browser=await chromium.launch({headless:true,executablePath,
    args:["--disable-extensions","--disable-background-networking","--no-first-run","--disable-gpu"]});
  try{
    const page=await browser.newPage({viewport:{width:1366,height:900},locale:"zh-CN"});
    page.setDefaultTimeout(6000);
    const errors=[],requests=[];
    page.on('pageerror',e=>errors.push(e.message));
    await page.route("**/*",r=>{if([url,report].includes(r.request().url()))return r.continue();requests.push(r.request().url());return r.abort()});
    await page.goto(url);
    await page.waitForSelector('#plot0 polygon');
    await page.screenshot({path:path.join(dir,'explore.png'),fullPage:true});
    const all={};
    for(const [g,n,k] of [['NFBS',125,9],['LHSCPD',40,32],['SNSX',20,32]]){
      await page.selectOption('#group',g);
      all[g]={};
      assert.equal(await page.locator('#plot1 circle').count(),n);
      assert.equal(await page.locator('#rows tr').count(),k);
      for(const scale of ['mm','pp']){
        await page.selectOption('#scale',scale);
        all[g][scale]=await page.evaluate(()=>stats);
        await page.selectOption('#target',String(k-1));
        assert.equal(await page.evaluate(()=>document.querySelector('tr.active').getBoundingClientRect().bottom<=document.querySelector('.scroll').getBoundingClientRect().bottom+1),true);
        await page.click('#zoom');
        assert.equal(await page.locator('#plot1 polygon').count(),0);
        const x=await page.locator('#plot0 circle').first().boundingBox();
        await page.mouse.click(x.x+x.width/2,x.y+x.height/2);
        assert.equal(await page.inputValue('#person'),'0');
        assert.equal(await page.locator('#plot1 circle').count(),n+1);
        await page.click('#zoom');
        await page.selectOption('#person','-1');
        assert.equal(await page.locator('#plot1 polygon').count(),n);
      }
      if(g==='LHSCPD'){
        await page.selectOption('#scale','mm');
        await page.selectOption('#target','18');
        await page.selectOption('#person','28');
        assert.match(await page.textContent('#detail'),/13.595/);
        await page.screenshot({path:path.join(dir,'explore-tail.png'),fullPage:true});
      }
    }
    await page.selectOption('#group','NFBS');
    await page.selectOption('#scale','mm');
    await page.locator('#rows button').nth(7).click();
    assert.equal(await page.inputValue('#target'),'7');
    await page.click('#zoom');
    for(const width of [390,820,1100,1280,1600]){
      await page.setViewportSize({width,height:850});
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
      if(width===390)await page.screenshot({path:path.join(dir,'explore-phone.png'),fullPage:true});
    }
    fs.writeFileSync(path.join(dir,'explore-check.json'),JSON.stringify(all));
    await page.goto(report);
    assert.equal(await page.locator('h2').count(),8);
    assert.equal(await page.locator('table').count(),5);
    assert.equal(await page.locator('figure img').count(),4);
    assert.equal(await page.evaluate(()=>Array.from(document.images).every(img=>img.naturalWidth>1600)),true);
    for(const width of [390,820,1366]){
      await page.setViewportSize({width,height:950});
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    }
    await page.screenshot({path:path.join(dir,'report.png')});
    await page.locator('a[href="#section7"]').click();
    assert.ok(page.url().endsWith('#section7'));
    assert.equal(await page.locator('main a[href="manual_score.html"]').count(),1);
    assert.deepEqual(errors,[]);
    assert.deepEqual(requests,[]);
    console.log('Offline explorer, 3 groups, 73 target choices, 2 scales, linked point and zoom, 5 widths and report passed.');
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
