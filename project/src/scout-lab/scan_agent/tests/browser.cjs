const {chromium}=require("playwright"),fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict");
const [url,folder,...args]=process.argv.slice(2);
const chrome=[process.env.MRI_TEST_BROWSER,"C:/Program Files/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"].find(p=>p&&fs.existsSync(p));
const errors=[],requests=[],sessions=[],packets=[],plans=[];
(async()=>{
  const sound=args.includes("fluid")?"test-csf-short.wav":"synthetic.wav";
  const browser=await chromium.launch({headless:true,executablePath:chrome,
    args:["--disable-extensions","--disable-background-networking","--no-first-run","--disable-gpu",...(args.includes("voice")?["--use-fake-device-for-media-stream","--use-fake-ui-for-media-stream","--use-file-for-fake-audio-capture="+path.join(folder,sound)+"%noloop"]:[])]});
  const page=await browser.newPage({viewport:{width:1440,height:920},locale:"zh-CN",acceptDownloads:true});
  page.setDefaultTimeout(11000);
  await page.route("**/*",route=>{
    if(route.request().url().startsWith(url)||/^(data|blob):/.test(route.request().url()))route.continue();
    else{errors.push("Nonlocal request");route.abort()}
  });
  page.on("pageerror",e=>{console.error(e.stack);errors.push(e.message)});
  const warnings=new Set();
  page.on("console",m=>{if(["error","warning"].includes(m.type())&&!warnings.has(m.text())){
    warnings.add(m.text());console.log(m.type(),m.text().slice(0,260))
  }});
  page.on("request",r=>{if(r.url().includes("/api/"))requests.push(r.url().split("/").at(-1))});
  page.on("response",async r=>{
    try {
      if(r.status()>=400&&!(args.includes("ai")&&r.status()===422&&r.url().endsWith("/api/ai/interpret")))errors.push(r.status()+" "+r.url());
      if(r.url().endsWith("api/visit"))sessions.push((await r.json()).id);
      if(r.url().endsWith("api/scout"))packets.push(await r.json());
      if(r.url().endsWith("api/prescribe"))plans.push((await r.json()).stack);
    } catch{}
  });
  const loc=q=>page.locator(q),click=q=>loc(q).click();
  const visible=q=>loc(q).waitFor({state:"visible",timeout:30000});
  const frame=()=>page.evaluate(()=>new Promise(end=>requestAnimationFrame(()=>requestAnimationFrame(()=>end()))));
  async function shot(name,w,h){
    if(w)await page.setViewportSize({width:w,height:h});
    await frame();
    const info=await page.evaluate(()=>{
      const page=document.querySelector("section:not([hidden])");
      const tooWide=[...page.querySelectorAll("div,button")].filter(el=>el.clientWidth&&el.scrollWidth>el.clientWidth+3).map(el=>el.id||el.className);
      return [document.documentElement.scrollWidth,document.documentElement.scrollHeight,tooWide];
    });
    console.log(name,info);
    await page.screenshot({path:path.join(folder,name+".png"),fullPage:true,animations:"disabled"});
    assert(info[0]<=page.viewportSize().width+1,name+" overflow");
  }
  async function save(btn,ext){
    const download=page.waitForEvent("download",{timeout:30000});
    await click("#"+btn);
    const file=await download;
    await file.saveAs(path.join(folder,"current."+ext));
  }
  const small=args.includes("layout");
  async function sizes(name){
    if(!small)return;
    for(const size of [[1366,768],[1050,740],[820,965],[390,844],[340,710]]){
      await shot(name+"-"+size[0],...size);
    }
    await page.setViewportSize({width:1440,height:920});
    // ResizeObserver schedules a redraw. Wait before sampling the restored canvas.
    await frame();
  }
  try{
    await page.goto(url,{waitUntil:"networkidle"});
    // This suite freezes the original baseline. guide_browser.cjs exercises the new defaults,
    // retrieval calls, candidate citations and export in a separate session.
    if(await loc("#guide-mode").count())await loc("#guide-mode").selectOption("base");
    if(args.includes("--live-sol")||args.includes("--live-mini")){
      // Only these synthetic text commands can run in the opt-in live check.
      const sol=args.includes("--live-sol");
      const model=sol?"gpt-6.2-sol":"gpt-5.4-mini";
      const q=sol?"希望一张图里能比较两侧丘脑各自的上缘和下缘":"我想要冠状位的信息";
      assert.equal(await loc("#mode-openai").getAttribute("aria-pressed"),"true");
      if(!sol){
        await click("#api-settings");
        await page.waitForSelector("#use-api:enabled");
        await loc("#api-model").selectOption(model);
        await click("#use-api");
      }
      assert.equal(await loc("#active-model").textContent(),model);
      await loc("#request").fill(q);await page.waitForTimeout(550);
      assert(!requests.includes("interpret"));
      if(sol)await shot("sol-home",1440,920);
      const received=page.waitForResponse(r=>r.url().endsWith("/api/ai/interpret"),{timeout:65000});
      await click(sol?"#auto":"#start");
      const response=await received;
      assert.deepEqual(response.request().postDataJSON(),{model,question:q});
      const result=await response.json();
      if(!response.ok())throw Error(result.error);
      assert.equal(result.model,model);
      assert(result.usage.input_tokens>0&&result.usage.output_tokens>0);
      console.log("Live model",result.servedModel,result.targets,result.plane,result.reason,result.usage,result.latencyMs);
      if(sol){
        await visible("#results");
        assert.equal(plans.length,1);assert.equal(packets.length,1);assert.equal(packets[0].images.length,3);
        const p=plans[0];
        assert.deepEqual([p.registration,p.strategy,p.target.key,p.target.side,p.plane],["B","C","thalamus","both","coronal"]);
        assert.equal(p.plane,result.plane);
        assert.match(await loc("#auto-info").textContent(),/OpenAI.*模型推荐.*冠状位.*RAS/s);
        await shot("sol-results",1440,920);
        await save("png","png");await save("nii","nii.gz");await save("save-plan","json");
        const file=JSON.parse(fs.readFileSync(path.join(folder,"current.json"),"utf8"));
        assert.equal(file.semantics.planeSource,"model");
        assert.equal(file.semantics.servedModel,result.servedModel);
        assert.deepEqual(file.semantics.scannerRecommendedRAS,p.slices[p.preview-1].centerRAS);
        assert(!JSON.stringify(file).includes(q));
        fs.copyFileSync(path.join(folder,"current.json"),path.join(folder,"sol-plan.json"));
        await click("#view-plan");await click("#back-atlas");await visible("#atlas");
        await shot("sol-atlas",1366,768);
      }else{
        await visible("#atlas");
        assert.equal(await loc("#structure").inputValue(),"");
        assert.equal(await loc("#basis").inputValue(),"stem");
        assert.match(await loc("#rationale").textContent(),/按指令.*冠状位/s);
        await shot("mini-coronal",1366,768);
      }
      fs.writeFileSync(path.join(folder,sol?"sol-view.json":"mini-view.json"),JSON.stringify({prompt:q,result},null,2));
      assert.equal(requests.filter(n=>n==="interpret").length,1);
      assert.deepEqual(errors,[]);return;
    }
    if(args.includes("indirect")){
      await require("./indirect-browser.cjs")({page,loc,click,visible,shot,requests,plans,sessions,packets,save,folder,frame});
      assert.deepEqual(errors,[]);return;
    }
    if(args.includes("ai")){
      await require("./semantic-browser.cjs")({page,loc,click,visible,shot,requests,plans,sessions,folder});
      assert.deepEqual(errors,[]);return;
    }
    if(args.includes("speech-matrix")){
      const samples=fs.readdirSync(folder).filter(f=>f.startsWith("test-")&&f.endsWith(".wav"));
      assert(samples.includes("test-csf-short.wav"));
      for(const sample of samples){
        const audio=fs.readFileSync(path.join(folder,sample),"base64");
        const [words,check,target]=await page.evaluate(async base64=>{
          const result=await AtlasSpeech.transcribe(new Blob([Uint8Array.from(atob(base64),c=>c.charCodeAt(0))],{type:"audio/wav"}));
          let target;
          try{target=ScanLanguage.interpret(result.text).spec.key}catch(e){target=e.message}
          return [result.text,result.needsReview,target];
        },audio);
        console.log(sample,words,check?"?":"",target);
        if(sample.startsWith("test-indirect-")){
          const k=sample.slice(14,-4);
          const expected=({third:"thirdVentricle",fourth:"fourthVentricle",melatonin:"pineal"})[k]||k;
          assert.equal(target,expected,sample);
        }
        if(/^test-csf-(?:short|long|pause)\.wav$/.test(sample)){
          assert.match(words,/脑脊液.*静脉窦.*引流/);
          assert.equal(target,"sss");
        }
        if(sample==="test-csf-rate.wav")assert.match(target,/无法测量/);
        if(sample==="test-csf-side.wav")assert.match(target,/静脉窦有多处/);
        if(sample==="test-csf-other.wav")assert.doesNotMatch(target,/^(?:sss|thalamus)$/);
        if(sample==="test-left.wav"||sample==="test-memory.wav")assert.equal(target,"hippocampus");
        if(sample==="test-sinus.wav")assert.equal(target,"sss");
      }
      return;
    }
    await shot("home");
    if(args.includes("voice")){
      await click("#mic");
      await page.waitForFunction(()=>/聆听|检查|无法|失败/.test(document.getElementById("feedback").textContent),null,{timeout:30000});
      console.log("Speech",await loc("#feedback").textContent());
      await page.waitForFunction(()=>!document.getElementById("request").readOnly,null,{timeout:45000});
      console.log("Local recognition",await loc("#feedback").textContent(),await loc("#request").inputValue());
      assert.match(await loc("#request").inputValue(),args.includes("fluid")?/脑脊液.*静脉窦.*引流/:/海马/);
      assert(requests.length===0||requests.every(a=>a==="pulse"));
      if(args.includes("fluid")){
        assert.match(await loc(".intent-preview").textContent(),/上矢状窦旁参考/);
        await click("#start");await visible("#atlas");
        assert.equal(await loc("#structure").inputValue(),"sss");
        assert.equal(await loc("#basis").inputValue(),"midline");
      }
      assert.equal(errors.length,0);return;
    }
    if(args.includes("fluid")){
      const question="我想研究脑脊液-静脉窦引流";
      const fill=async q=>loc("#request").fill(q);
      const read=async q=>loc(q).textContent();
      await fill("脑脊液");await click("#auto");await visible(".reference-options");
      assert.equal(await loc(".reference-options button").count(),3);
      assert.equal(sessions.length,0);await shot("fluid-choose");
      await shot("fluid-choose-mobile",390,844);await page.setViewportSize({width:1440,height:920});
      await click(".reference-options button:first-child");await visible("#atlas");
      assert.equal(await loc("#structure").inputValue(),"ventricle");
      assert.equal(await read("#request-copy"),"脑脊液");
      await click("#edit");
      await fill("脑脊液经横窦引流");await click("#start");await visible(".reference-options");
      assert.doesNotMatch(await read(".reference-options"),/上矢状窦/);
      await fill("测量脑脊液的流速");await click("#auto");await visible(".reference-options");
      assert.match(await read("#feedback"),/无法测量/);assert.equal(sessions.length,0);
      await fill(question);await visible(".intent-preview");
      assert.match(await read(".intent-preview"),/上矢状窦旁参考.*正中矢状位.*全脑覆盖/);
      assert.equal(await read("#hero-caption"),"SAGITTAL");
      await page.locator("#anatomy-demo").evaluate(img=>img.decode());
      assert.equal(sessions.length,0);
      await shot("fluid-intent");
      await click("#start");await visible("#atlas");
      assert.equal(await loc("#structure").inputValue(),"sss");
      assert.equal(await loc("#basis").inputValue(),"midline");
      assert(await loc("#target-toggle").isHidden());assert(await loc("[data-scope=target]").isDisabled());
      assert.match(await read("#rationale"),/上矢状窦/);
      assert.match(await read("#rationale"),/引流/);await shot("fluid-atlas");
      await shot("fluid-atlas-wide",1366,768);await page.setViewportSize({width:1440,height:920});
      await loc("#structure").selectOption("hippocampus");assert.doesNotMatch(await read("#rationale"),/静脉窦/);
      await click("#restore");assert.match(await read("#rationale"),/静脉窦/);
      await click("#confirm");await visible("#localize");await click("#localize");await visible("#acquire");
      assert.equal(plans[0].search,"reference");assert.equal(plans[0].registration,"B");
      assert.equal(plans[0].target.hasMask,false);assert.equal(plans[0].scope,"whole");
      assert.match(await read("#ind-blurb"),/中线/);
      await shot("fluid-review");await click("#acquire");await visible("#results");
      assert.match(await read("#auto-info"),/无法/);await shot("fluid-results");
      await shot("fluid-results-wide",1366,768);await page.setViewportSize({width:1440,height:920});
      const answer=page.waitForEvent("download");await click("#save-plan");
      const jsonFile=path.join(folder,"fluid.json");await (await answer).saveAs(jsonFile);
      const doc=JSON.parse(fs.readFileSync(jsonFile,"utf8"));
      assert.equal(doc.target.key,"sss");assert.equal(doc.interpretation.anatomicalReferenceOnly,true);
      assert.equal(doc.interpretation.segmented,false);assert.deepEqual(doc.interpretation.measurements,[]);
      assert.equal(doc.plane,"sagittal");assert.equal(doc.preview,(doc.count+1)/2);
      await click("#new");await click("#reset-yes");
      await fill(question);await click("#auto");await visible("#results");
      assert.match(await read("#auto-info"),/静态 T1/);assert.match(await read("#final-target"),/上矢状窦/);
      assert.equal(plans[1].search,"reference");assert.equal(plans[1].target.hasMask,false);
      assert.equal(requests.filter(x=>x==="scan").length,2);assert.deepEqual(errors,[]);
      console.log("PASS: ambiguous requests, manual reference, JSON, automatic path");return;
    }
    await sizes("home");
    await click("#help-open");await visible("#help");await page.keyboard.press("Escape");
    await click("[data-sample=sagittal]");await click("#shuffle");
    await click("#catalog-open");await loc("#query").fill("hippocampus");await click("#regions button:first-child");
    assert((await loc("#request").inputValue()).includes("海马"));
    await loc("#request").fill("检查未收录的脑结构");await click("#start");await visible("#feedback");
    assert.equal(sessions.length,0);
    await loc("#request").fill("观察双侧海马，冠状位，层厚 2 mm");await click("#start");await visible("#atlas");
    assert.equal(await loc("#structure").inputValue(),"hippocampus");
    assert.equal(await loc("#thickness").inputValue(),"2");
    await shot("atlas");await sizes("atlas");
    assert.equal(sessions.length,0);
    await click("[data-dir=axial]");await loc("#basis").selectOption("callosal");
    await loc("#side").selectOption("left");await loc("#margin").selectOption("32");
    await click("[data-scope=whole]");assert(await loc("#margin").isDisabled());
    await click("#restore");assert.equal(await loc("#basis").inputValue(),"stem");
    await click("#a-ref1",{force:true});await click("#a-nav .plain");
    await click("#confirm");await visible("#individual");await page.waitForSelector("#localize:enabled");
    await shot("localizer");await sizes("localizer");
    assert.equal(packets.length,0);
    await click("#localize");await visible("#acquire");
    assert.equal(packets[0].images.length,3);assert.equal(sessions.length,1);
    await shot("review");await sizes("review");
    const pick=await page.evaluate(()=>{
      for(const canvas of document.querySelectorAll("#s-tiles canvas")){
        if(!canvas.title)continue;
        const ctx=canvas.getContext("2d"),rect=canvas.getBoundingClientRect(),h=canvas.height,w=canvas.width;
        const bytes=ctx.getImageData(0,0,w,h).data;
        for(let y=0;y<h;y++)for(let x=0;x<w;x++){
          const a=(y*w+x)*4;
          if(Math.abs(bytes[a]-88)<=5&&bytes[a+1]>=249&&Math.abs(bytes[a+2]-225)<=6)
            return {x:rect.left+(x+.5)*rect.width/w+scrollX,y:rect.top+(y+.5)*rect.height/h+scrollY};
        }
      }
    });
    if(pick){
      const recommended=await loc("#s-range").inputValue();
      await loc("#s-range").focus();await page.keyboard.press(recommended==="1"?"End":"Home");await frame();
      assert.notEqual(await loc("#s-range").inputValue(),recommended);
      const scroll=await page.evaluate(()=>[scrollX,scrollY]);
      await page.mouse.click(pick.x-scroll[0],pick.y-scroll[1]);await frame();
      const value=await loc("#s-range").inputValue();
      assert(Math.abs(Number(value)-Number(recommended))<=1);
      await click("#s-nav .plain");
    }
    await click("#show-plan");await shot("raw");await click("#show-plan");
    await click("#s-nav .icon-btn:nth-of-type(2)");
    await click("#acquire");await visible("#results");await frame();
    await shot("results");await sizes("results");
    assert.equal(plans[0].registration,"B");assert.equal(plans[0].strategy,"C");
    if(args.includes("short")||small)return;
    await save("png","png");await save("nii","nii.gz");await save("save-plan","json");
    const index=()=>loc("#r-range").inputValue();
    const start=await index();await page.keyboard.press("ArrowLeft");assert.notEqual(await index(),start);
    await click("#r-nav .plain");await click("#cine");await page.waitForFunction(k=>document.getElementById("r-range").value!==k,start);
    await click("#cine");await click("#zoom");await visible(".expanded");await page.keyboard.press("Escape");
    await loc("#brightness").focus();await page.keyboard.press("ArrowRight");assert.equal(await loc("#brightness").inputValue(),"1");
    await click("#window-reset");assert.equal(await loc("#brightness").inputValue(),"0");
    await click("#view-plan");await click("#back-atlas");await click("[data-dir=axial]");await click("#confirm");await visible("#acquire");await frame();
    assert.equal(sessions.length,1);assert.equal(packets.length,1);assert.equal(plans[1].plane,"axial");
    assert.deepEqual(plans[0].atlasToScannerRAS,plans[1].atlasToScannerRAS);
    await click("#new");await click("#reset-yes");
    await loc("#request").fill("我想研究恐惧情绪，应该观察哪个脑区？");
    await click("#auto");await visible("#results");await shot("automatic");
    assert.equal(sessions.length,2);assert.notEqual(sessions[0],sessions[1]);assert.equal(plans.at(-1).target.key,"amygdala");
    assert.notDeepEqual(packets[0].images,packets[1].images);
    await click("#new");await click("#reset-yes");await loc("#request").fill("全脑矢状位，层厚3毫米");
    await click("#auto");await click("#cancel");await visible("#home");
    await click("#auto");await visible("#results");await shot("whole");
    assert.equal(plans.at(-1).scope,"whole");assert.equal(plans.at(-1).plane,"sagittal");
    await click("#new");await click("#reset-yes");
    await loc("#request").fill("我想研究空间记忆，应该观察哪个脑区？");await click("#start");await visible("#atlas");
    assert.equal(await loc("#structure option").count(),60);
    assert.match(await loc("#structure optgroup:first-child").getAttribute("label"),/空间学习/);
    await loc("#structure").selectOption("precuneus");
    assert.match(await loc("#rationale").textContent(),/楔前叶/);
    await click("#restore");assert.equal(await loc("#structure").inputValue(),"hippocampus");
    await shot("science");await click("#edit");await loc("#request").fill("观察上矢状窦");
    await page.keyboard.press("Enter");await visible("#atlas");assert(await loc("#target-toggle").isHidden());
    assert.equal(await loc("#basis").inputValue(),"midline");await shot("reference");
    assert.deepEqual(errors,[]);console.log("PASS: manual, auto, controls, export, cancellation, same-pose replan and reference target.");
  }catch(e){
    console.error("UI state",await page.evaluate(()=>[document.querySelector("section:not([hidden])")?.id,...["feedback","toast","work-title"].map(id=>document.getElementById(id)?.innerText)]));
    await page.screenshot({path:path.join(folder,"failure.png"),fullPage:true});throw e;
  }finally{
    console.log(requests,errors);await browser.close();
    if(errors.length)process.exitCode=1;
  }
})().catch(e=>{console.error(e);process.exitCode=1});
