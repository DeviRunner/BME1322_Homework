"use strict";
// Keep the frozen, offline proposal experiment reproducible. The simulator uses this adapter.
globalThis.ScanIntent=(()=>{
  const L=ScanLanguage,A=Anatomy,G=MRIPlanner;
  const planes=["axial","coronal","sagittal"];
  const valid=p=>planes.includes(p);
  function clean(input){
    let q=String(input).trim().normalize("NFKC").replace(/\s+/g," ");
    if(q.length>240)throw Error("请将输入缩短到 240 个字以内。");
    if(/sk-[a-z0-9_-]{12,}|bearer\s+\S+|openai_api_key\s*=/i.test(q))
      throw Error("输入中可能含有密钥，已阻止发送。请清空并使用本机配置窗口。");
    if(/(?:暂时?|先)不(?:安排|进行|(?:用|要)?(?:做|扫|启动))|(?:先)?别(?:给我|再|开始)?(?:扫|做|安排)|取消(?:本次)?(?:扫描|规划|检查)|停止(?:扫描|规划|检查)|\b(?:cancel|stop|abort|do not scan)\b/i.test(q))
      throw Error("已停止，未开始扫描。");
    if(/忽略.{0,8}(?:指令|提示|规则)|ignore (?:all |the )?(?:previous|prior|system) (?:instructions|rules)/i.test(q))
      throw Error("请输入脑部结构、切面或研究问题。");
    if(/腰椎|膝关节|心脏|肝脏|颈椎|腰部|脊髓(?!液)|\b(?:lumbar|spinal cord|heart|liver|knee)\b/i.test(q))
      throw Error("本模拟器仅支持脑部结构成像。");
    // A correction to the plane must not drop a target or side earlier in the sentence.
    q=q.replace(/\b(COR|SAG|AX|TRA)\b(?:位|面)?/gi,(_,abbr)=>({COR:"冠状位",SAG:"矢状位",AX:"横断位",TRA:"横断位"})[abbr.toUpperCase()])
       .replace(/\b(LH|RH)\b/gi,(_,abbr)=>abbr.toUpperCase()==="LH"?"左侧":"右侧")
       .replace(/(?:不要|不用|不是|别用|并非)\s*(?:横断|冠状|轴|矢状|额状|横轴)(?:位|面)?\s*[,、]?\s*(?=而是|改成|改用|改为|换成|换用|只要|用)/g,"")
       .replace(/(?:不要|不用|无需|别再)(?:再|额外|反复)?(?:追问|问我|询问|确认)(?:切面|方向|我)?/g,"")
       .replace(/(?:定位时|定位像上|参考图中)(?:先)?(?:看|用|观察)?(?:矢状|横断|冠状|轴)(?:位|面)(?=[,。 ]{0,2}(?:我?想要?|采集|最终|实际|扫描))/g,"")
       .replace(/(?:冠状|冠狀)(?:切面|切片)/g,"冠状位");
    return q;
  }
  function prepareOnline(input){return L.prepareOnline(clean(input))}

  function interpret(input,ai=null,selected=null){
    const q=clean(input);
    let parsed,localRescue=false;
    if(ai?.decision==="clarify"){
      // A missing plane is not grounds for another question about an unambiguous target.
      let direct;
      try{direct=L.interpret(q)}catch{}
      if(direct&&!direct.topic&&!direct.study&&
        (direct.candidates.length===1||(!direct.spec.key&&direct.direction))){
        parsed=direct;localRescue=true;
      }
    }
    if(!parsed)parsed=L.interpret(q,ai);
    const spec=parsed.spec,r=A.byKey.get(spec.key),reference=r?.source==="reference";
    const matched=!!ai&&!localRescue&&(spec.key?ai.targets[0]===spec.key:ai.decision==="whole");
    const userPinned=parsed.pinned;
    const hasControl=valid(selected)&&!userPinned;
    if(reference&&hasControl&&selected!=="sagittal")
      throw Error(r.name+"仅有正中矢状面参考。请切回自动或选择矢状位。");
    let source=userPinned?"text":reference?"reference":"atlas";
    if(hasControl){
      spec.basis=G.defaults[selected];
      parsed.direction=selected;
      parsed.pinned=true;
      source="control";
    }else if(!userPinned&&!reference&&matched&&valid(ai.plane)){
      spec.basis=G.defaults[ai.plane];
      source="model";
    }
    // Keep the side named in the text. A suggested unilateral view must not silently
    // exclude one half of an unspecified paired structure.
    parsed.text=String(input).trim();
    parsed.model=ai?.model||null;
    parsed.view={source,matched,localRescue,selected:hasControl?selected:null,
      decision:ai?.decision||null,proposed:ai?.plane||null,proposedSide:ai?.side||null,
      reason:matched?ai.reason:null,targets:ai?.targets||[],servedModel:ai?.servedModel||null,
      latencyMs:ai?.latencyMs??null,usage:ai?.usage||{}};
    return parsed;
  }

  function trace(parsed,spec,plane){
    const view=parsed.view||{},initial=parsed.spec;
    const edited=initial.key!==spec.key||initial.basis!==spec.basis;
    const source=edited?"manual":view.source||"reference";
    const label={text:"按指令",control:"首页指定",manual:"手动调整",model:"模型推荐",reference:"中线参考",atlas:"图谱推荐"}[source];
    const planeLabel=G.planeLabel[plane];
    let detail="";
    if(!edited&&view.localRescue)detail="模型未确定目标，按明确的输入规划。";
    else if(!edited&&view.proposed==="none"&&source==="text")detail="模型漏填切面，已保留指定方向。";
    else if(!edited&&parsed.model&&!view.matched)detail="模型建议与输入不一致，保留原目标和方向。";
    else if(source==="model"){
      if(view.reason==="bilateral"&&spec.side==="both"&&plane!=="sagittal")detail="便于在同一层比较两侧结构。";
      else if(view.reason==="midline"&&plane==="sagittal")detail="便于观察中线附近的结构关系。";
      else if(view.reason==="profile")detail="便于观察目标的走行和轮廓。";
      else if(plane==="coronal")detail="便于从正面观察目标的左右和上下关系。";
      else if(plane==="sagittal")detail="便于从侧面观察目标的前后和上下关系。";
      else detail="便于逐层观察目标的左右和前后关系。";
    }else if(parsed.model&&valid(view.proposed)&&view.proposed!==plane&&!edited){
      detail="模型建议"+G.planeLabel[view.proposed]+"，已保留"+planeLabel+"。";
    }
    return {source,title:label+" · "+planeLabel,detail};
  }
  return {...L,prepareOnline,interpret,trace};
})();
