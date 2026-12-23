"use strict";
// This page receives only configuration status. A separate Windows console accepts the key.
globalThis.SemanticMode=function(api,onChange){
  const {$,text,message,action}=ScanControls;
  const dialog=$("api-dialog");
  const picker=$("api-model");
  let start=document.querySelector('meta[name="atlas-initial-mode"]').content;
  try{start=sessionStorage.getItem("atlas-mode")||start}catch{}
  const known=[...picker.options].map(o=>o.value);
  let model=known.includes(start)?start:picker.value;
  let enabled=false,busy=false,ready=false,configurable=false;
  function select(value,notify=true){
    enabled=value;
    if(notify)try{sessionStorage.setItem("atlas-mode",enabled?model:"local")}catch{}
    $("mode-local").setAttribute("aria-pressed",String(!enabled));
    $("mode-openai").setAttribute("aria-pressed",String(enabled));
    $("api-notice").hidden=!enabled;
    text("active-model",model);
    text("mode-footer",enabled?"OpenAI · "+model+" · 本地模拟":"本地模拟");
    if(notify)onChange();
  }
  function buttons(){
    $("configure-key").disabled=busy||!configurable;
    $("refresh-key").disabled=busy;
    picker.disabled=busy;
    $("use-api").disabled=$("test-api").disabled=busy||!ready;
  }
  function showStatus(status,removed){
    ready=status.configured;configurable=status.canConfigure;
    const env=status.source==="env",saved=status.source==="windows";
    text("key-state",ready?"已配置":env||saved?"格式异常":"未配置");
    $("key-state").classList.toggle("ok",ready);
    $("configure-key").hidden=!configurable;
    text("configure-key",saved?"更换或移除密钥":"配置密钥");
    text("key-detail",env?"正在使用 OPENAI_API_KEY 环境变量。更新后请重启助手。":
      saved?"保存在当前用户的 Windows 凭据管理器中。":
      configurable?"点击配置，在弹出的本机窗口粘贴密钥。输入不会显示，按回车保存，再按回车关闭。":
      "请在启动助手前设置 OPENAI_API_KEY 环境变量。");
    if(!ready&&enabled&&removed)select(false);
  }
  function note(msg,kind=""){
    $("api-message").className=kind;message("api-message",msg);
  }
  async function run(mode){
    if(busy)return;
    busy=true;buttons();
    const changing=mode==="configure"&&ready;
    note(mode==="test"?"正在测试左侧海马和冠状位识别…":mode==="configure"?
      "请切换到密钥配置窗口，完成后按回车关闭并返回。":"");
    try{
      const value=await api("ai/"+mode,mode==="test"?{model:picker.value}:{});
      if(mode==="test"){
        note("连接成功，"+value.model+" 已正确识别左侧海马和冠状位。","ok");
      }else{
        showStatus(value,changing);note("");
      }
    }catch(err){
      if(mode!=="test"){
        ready=false;text("key-state","无法确认");$("key-state").classList.remove("ok");
      }
      note(err.message,"error");
    }finally{
      busy=false;buttons();
    }
  }
  function open(){
    picker.value=model;
    dialog.showModal();
    if(!busy)run("status");
  }
  action("api-settings",open);
  action("mode-openai",open);
  action("mode-local",()=>select(false));
  picker.onchange=()=>note("");
  action("refresh-key",()=>run("status"));
  action("configure-key",()=>run("configure"));
  action("test-api",()=>run("test"));
  action("use-api",()=>{if(ready&&!busy){model=picker.value;dialog.close();select(true)}});
  select(known.includes(start),false);
  return {get enabled(){return enabled},get model(){return model}};
};
