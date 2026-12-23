"use strict";
const assert=require("node:assert/strict"),path=require("node:path"),fs=require("node:fs");
module.exports=async function({page,loc,click,visible,shot,requests,plans,sessions,folder}){
  const fill=q=>loc("#request").fill(q);
  const count=()=>requests.filter(r=>r==="interpret").length;
  const source=async id=>loc(id).textContent();
  const key="sk-"+"test_only_".repeat(4);
  const responses=[],questions=[];
  page.on("response",async res=>{
    if(res.url().includes("/api/ai/"))responses.push(await res.text());
  });
  page.on("request",req=>{
    if(req.url().endsWith("/api/ai/interpret"))questions.push(req.postDataJSON());
  });
  const waitText=(id,part)=>page.waitForFunction(([id,part])=>
    document.querySelector(id).textContent.includes(part),[id,part]);
  assert.equal(await loc("#mode-local").getAttribute("aria-pressed"),"true");
  const question="为什么一种气味会让我想起童年的场景？";
  await fill(question);await click("#start");
  await waitText("#feedback","不能确定");assert.equal(requests.length,0);
  await click("#mode-openai");await waitText("#key-state","未配置");
  assert(await loc("#use-api").isDisabled());assert(await loc("#test-api").isDisabled());
  await shot("api-settings");
  await shot("api-settings-mobile",340,720);
  await page.setViewportSize({width:1366,height:768});
  await click("#configure-key");await waitText("#key-state","已配置");
  assert.equal(await loc("#api-model").inputValue(),"gpt-6.2-sol");
  await loc("#api-model").selectOption("gpt-5.4-mini");
  await click("#test-api");await waitText("#api-message","连接成功");
  await click("#use-api");await visible("#api-notice");
  assert.equal(await loc("#request").inputValue(),question);
  await fill("观察左侧海马");await visible(".intent-preview");
  assert.match(await source(".intent-preview"),/本地预览/);
  await fill(question);assert.equal(count(),0);
  await shot("api-enabled");
  await click("#start");await visible("#atlas");
  assert.equal(await loc("#structure").inputValue(),"hippocampus");
  assert.equal(await loc("#structure option").count(),60);
  assert.match(await source("#rationale"),/OpenAI/);
  assert.deepEqual(questions,[{question:question.normalize("NFKC"),model:"gpt-5.4-mini"}]);
  assert.equal(sessions.length,0);
  await loc("#structure").selectOption("amygdala");
  assert.match(await source("#rationale"),/杏仁核/);
  await click("#edit");
  await click("#api-settings");await waitText("#key-state","已配置");
  await loc("#api-model").selectOption("gpt-6.2-sol");
  await click("#use-api");
  await fill("丘脑");await click("#start");await visible("#atlas");
  assert.equal(await loc("#basis").inputValue(),"stem");
  assert.match(await source("#rationale"),/gpt-6.2-sol.*模型推荐.*冠状位.*RAS/s);
  assert.deepEqual(questions.at(-1),{question:"丘脑",model:"gpt-6.2-sol"});
  await click("#rationale summary");await visible("#rationale .api-trace[open]");
  assert.match(await source("#rationale"),/模型返回.*丘脑.*双侧.*冠状位/s);
  await click("#rationale summary");
  await shot("api-coronal",1366,768);
  await click("[data-dir=axial]");assert.match(await source("#rationale"),/手动调整/);
  await click("#restore");assert.equal(await loc("#basis").inputValue(),"stem");
  await click("#edit");
  await fill("左侧丘脑冠状位");await click("#start");await visible("#atlas");
  assert.equal(await loc("#basis").inputValue(),"stem");
  assert.equal(await loc("#side").inputValue(),"left");
  assert.match(await source("#rationale"),/按指令.*冠状位/s);
  await click("#edit");
  await fill("冠状位");await click("#start");await visible("#atlas");
  assert.equal(await loc("#structure").inputValue(),"");
  assert.equal(await loc("#basis").inputValue(),"stem");
  await click("#edit");
  await fill("丘脑");await click("[data-sample=sagittal]");await click("#start");await visible("#atlas");
  assert.equal(await loc("#basis").inputValue(),"midline");
  assert.match(await source("#rationale"),/首页指定/);
  await click("#edit");await click("[data-sample=auto]");
  await fill("夜间分泌的激素，能推荐一个观察部位吗");await click("#start");await visible("#atlas");
  assert.equal(await loc("#structure").inputValue(),"pineal");
  assert.match(await source("#rationale"),/间接定位/);
  assert.match(await source("#rationale"),/OpenAI/);
  await click("#edit");
  await fill("右侧丘脑，横断位，沿胼胝体前后缘，层厚两毫米");
  await page.keyboard.press("Enter");await visible("#atlas");
  for(const [id,v] of [["structure","thalamus"],["side","right"],["basis","callosal"],["thickness","2"]]){
    assert.equal(await loc("#"+id).inputValue(),v);
  }
  await click("#edit");
  const before=count();
  for(const [q,warning] of [["观察横窦","无法精确定位"],["测量脑脊液引流速度","无法测量"],
    ["观察上矢状窦，横断位","正中矢状"],["层厚 13 mm","整数"],[key,"密钥"]]){
    await fill(q);await click("#auto");await waitText("#feedback",warning);
  }
  assert.equal(count(),before);assert.equal(sessions.length,0);
  for(const [q,warning] of [["模拟拒绝密钥","密钥验证失败"],["模拟额度不足","额度不足"],
    ["模拟断网","无法连接"],["模拟无效","图谱目标"],["研究这个","请补充"]]){
    await fill(q);await click("#auto");await waitText("#feedback",warning);
    assert.equal(await loc("#request").inputValue(),q);assert.equal(sessions.length,0);
  }
  await fill("模拟慢响应");await click("#auto");await visible("#working");
  await click("#cancel");await visible("#home");
  await page.waitForTimeout(900);assert.equal(sessions.length,0);assert(await loc("#home").isVisible());
  await fill("我想研究脑脊液-静脉窦引流");await click("#auto");await visible("#results");
  assert.equal(plans.length,1);assert.equal(plans[0].target.key,"sss");
  assert.equal(plans[0].registration,"B");assert.equal(plans[0].strategy,"C");
  assert.equal(plans[0].search,"reference");assert.match(await source("#auto-info"),/静态 T1/);
  const download=page.waitForEvent("download");
  await click("#save-plan");
  const out=path.join(folder,"test-api-plan.json");
  await (await download).saveAs(out);
  const saved=fs.readFileSync(out,"utf8"),obj=JSON.parse(saved);
  assert.equal(obj.semantics.provider,"OpenAI");assert(obj.interpretation.anatomicalReferenceOnly);
  assert.equal(obj.semantics.model,"gpt-6.2-sol");
  assert.equal(obj.semantics.plane,"sagittal");
  assert.deepEqual(obj.semantics.scannerRecommendedRAS,obj.slices[obj.preview-1].centerRAS);
  assert(!saved.includes("我想研究"));assert(!saved.includes(key));
  await click("#new");await click("#reset-yes");
  await click("#api-settings");await waitText("#key-state","已配置");
  await click("#configure-key");await waitText("#key-state","未配置");
  assert(await loc("#use-api").isDisabled());await page.keyboard.press("Escape");
  assert.equal(await loc("#mode-local").getAttribute("aria-pressed"),"true");
  await fill("左侧海马");await click("#start");await visible("#atlas");
  assert.equal(count(),before+7);assert.equal(requests.filter(r=>r==="test").length,1);
  assert(!responses.join("").includes(key));assert(!(await page.content()).includes(key));
  console.log("PASS: mock credential lifecycle, consent, target mapping, refusals, cancel, B+C and export.");
};
