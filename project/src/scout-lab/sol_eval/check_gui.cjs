const {chromium}=require("playwright"),fs=require("node:fs"),assert=require("node:assert/strict");
const url=process.argv[2], rows=JSON.parse(fs.readFileSync(0,"utf8"));
const executablePath=[process.env.MRI_TEST_BROWSER,"C:/Program Files/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"].find(p=>p&&fs.existsSync(p));
(async()=>{
  const browser=await chromium.launch({headless:true,executablePath,
    args:["--disable-extensions","--disable-background-networking","--no-first-run","--disable-gpu"]});
  const errors=[],out=[];
  try{
    const page=await browser.newPage({viewport:{width:1366,height:870},locale:"zh-CN"});
    page.setDefaultTimeout(14000);
    await page.route("**/*",r=>{
      const u=r.request().url();
      if((u.startsWith(url)&&!u.includes("/api/visit"))||/^(data|blob):/.test(u))return r.continue();
      errors.push("Nonlocal URL or scan visit");return r.abort();
    });
    page.on("pageerror",e=>errors.push(e.message));
    await page.goto(url,{waitUntil:"networkidle"});
    for(const method of ["agent","local"]){
      if(method==="local")await page.locator("#mode-local").click();
      assert.equal(await page.locator(method==="agent"?"#mode-openai":"#mode-local").getAttribute("aria-pressed"),"true");
      for(const {id,request} of rows){
        await page.locator("#request").fill(request);
        await page.locator("#start").click();
        await page.waitForFunction(()=>!document.querySelector("#atlas").hidden||
          (!document.querySelector("#home").hidden&&!document.querySelector("#feedback").hidden&&
          !document.querySelector("#feedback").classList.contains("live")));
        const result=await page.evaluate(()=>{
          const q=s=>document.querySelector(s);
          if(!q("#atlas").hidden)return {raw:q('#directions [aria-pressed="true"]').dataset.dir,
            key:q("#structure").value,basis:q("#basis").value};
          return {raw:"stop",message:q("#feedback").textContent};
        });
        out.push({method,id,...result});
        if(result.raw!=="stop")await page.locator("#edit").click();
      }
    }
    assert.deepEqual(errors,[]);
    process.stdout.write(JSON.stringify(out));
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
