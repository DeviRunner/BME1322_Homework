"use strict";
// Local constraints apply to both modes. A model may only suggest IDs, never geometry.
globalThis.ScanLanguage=(()=>{
  const A=Anatomy,G=MRIPlanner,I=IndirectPlanning;
  // Spaces inside a pronunciation denote actual tokens in the bundled Mandarin model.
  // Include the names of unsupported sinuses so they cannot only be heard as the SSS.
  const speechPhrases=[
    "松果体","松 果 体","松 果 腺","下丘脑","下 丘 脑","褪 黑 素","脑 桥","桥 脑","第三 脑室","第四 脑室",
    "第 三 脑 室","第 四 脑 室","中 脑 脑 桥 交 界","中 脑 与 脑 桥 交 界",
    "我 想 研究","我 想要 研究","我 想 了解","我 需要 研究","研究 的 是","我 想 测量","我 想 量化",
    "我 想 扫描","的 关系","的 过程","相关 的 脑区","应该 观察 哪里","涉及 哪些 脑区","应该 看 哪里",
    "脑脊液","脑 脊 液","脑 脊 髓 液","研究 脑脊液","观察 脑脊液","脑脊液 的","脑脊液 与","脑脊液 和",
    "脑脊液 引流","脑脊液 循环","脑脊液 清除","脑脊液 流动","脑脊液 回流","脑脊液 吸收","脑脊液 通过",
    "脑脊液 进入","脑脊液 流向","脑脊液 经","脑脊液 如何","脑脊液 流速","脑脊液 的 流速","测量 脑脊液",
    "静脉 窦","静 脉 窦","颅内 静脉 窦","硬 脑 膜 静脉 窦","脑 膜 淋巴","硬 脑 膜","蛛 网 膜 颗粒",
    "脑脊液 静脉 窦","静脉 窦 引流","静脉 窦 的 引流","经过 静脉 窦","通过 静脉 窦","进入 静脉 窦",
    "流入 静脉 窦","引流 到 静脉 窦","引流 通路","引流 方向","旁 的 结构","血流 方向","测量 流速",
    "上 使 状 窦 旁","上 使 状 窦 引流","上 使 状 窦 的","下 使 状 窦","横 窦","乙 状 窦","海绵 窦","直 窦",
    ...["横 窦","横 豆","乙 状 窦","海绵 窦","直 窦","静脉 窦"].flatMap(s=>[s,"观察 "+s,"看 "+s,"研究 "+s]),
    ...["空间 记忆","工作 记忆","学习 记忆","恐惧 情绪","视觉 处理","听觉 处理","语言 处理","睡眠","记忆",
      "认知 控制","手指 运动","奖励","奖赏","社会 认知","焦虑","强化 学习","运动 计划","平衡","触觉","痛觉",
      "人脸 识别","面孔 识别","注意力","情绪","决策","听觉","视觉","运动 协调","执行 功能"
    ].flatMap(topic=>[topic,"研究 "+topic,topic+" 相关 的 脑区"]),
  ];
  globalThis.AtlasSpeech?.setExtraPhrases?.(speechPhrases);
  const extensions={
    hippocampus:["hippocampal","海马区","海马组织"],amygdala:["amygdalar","amygdaloid"],
    cerebellum:["cerebellar","小脑半球"],thalamus:["thalamic"],pallidum:["pallidal"],
    callosum:["callosal"],heschl:["听皮层","听觉皮层","初级听皮层","auditory cortex"],
    medialFrontal:["内侧前额叶","medial prefrontal cortex","mpfc"],
    precentral:["初级运动皮层","运动皮层","运动区皮层","primary motor cortex","m1"],
    postcentral:["初级躯体感觉皮层","躯体感觉皮层","primary somatosensory cortex"],
    intracalcarine:["初级视皮层","初级视觉皮层","视觉皮层","primary visual cortex","v1"],
    dentate:["cerebellar dentate nucleus"],ventricle:["lateral ventricular"],
    anteriorCingulate:["acc"],posteriorCingulate:["pcc"],insula:["insular"],
    whiteMatter:["white matter"],cortex:["大脑皮质层"],vermis:["脑蚓"],
    accumbens:["nacc"],superiorTemporal:["颞上脑回"],supramarginal:["缘上脑回"]
  };
  const topics=[
    [/褪黑素|melatonin/i,"褪黑素与节律",["pineal","hypothalamus"]],
    [/昼夜节律|生物钟|体温调节|摄食调控|circadian (?:clock|rhythm)|thermoregulation/i,"节律与稳态调控",["hypothalamus","pineal"]],
    [/空间记忆|空间导航|空间学习|情景记忆|情节记忆|记忆巩固|记忆编码|学习记忆|记忆形成|短期记忆|长期记忆|阿尔茨海默|阿兹海默|认知衰退|spatial (?:navigation|learning|memory)|episodic memory|alzheimer/i,"空间学习与记忆",["hippocampus","parahippocampal","precuneus"]],
    [/工作记忆|执行控制|执行功能|注意力|working memory|executive control|attention/i,"工作记忆与控制",["middleFrontal","superiorParietal","anteriorCingulate"]],
    [/恐惧|威胁|焦虑|应激|情绪记忆|情感|压力|fear|threat|anxiety|stress/i,"情绪与威胁处理",["amygdala","anteriorCingulate","hippocampus"]],
    [/认知冲突|错误监控|冲突监测|冲突控制|冲突监控|stroop|error monitoring/i,"冲突监控",["anteriorCingulate","middleFrontal"]],
    [/奖励|奖赏|奖惩|强化学习|成瘾|依赖行为|动机|reward|addiction|reinforcement learning/i,"奖赏与动机",["accumbens","caudate","orbitofrontal"]],
    [/自闭|社会认知|社会互动|社交|共情|心理理论|social cognition|empathy/i,"社会认知",["medialFrontal","amygdala","precuneus"]],
    [/静息态|默认网络|默认模式|default mode network|\bDMN\b/i,"默认模式网络",["posteriorCingulate","precuneus","medialFrontal"]],
    [/人脸|面孔|面部识别|形式识别|face (?:perception|recognition)/i,"面孔识别",["fusiform","lateralOccipital"]],
    [/语言理解|语音理解|语义理解|听懂|language comprehension|wernicke/i,"语言理解",["superiorTemporal","angular","inferiorFrontal"]],
    [/语言|言语|发音|词汇|说话|布洛卡|broca|speech|language/i,"语言加工",["inferiorFrontal","superiorTemporal"]],
    [/帕金森|震颤|运动障碍|运动学习|习惯学习|parkinson|motor learning/i,"运动与习惯学习",["putamen","caudate","pallidum"]],
    [/运动协调|运动控制.*平衡|平衡|步态|协调|共济失调|姿势控制|motor coordination|balance|gait/i,"平衡与协调",["cerebellum","vermis","dentate"]],
    [/运动准备|运动计划|运动规划|motor planning/i,"运动计划",["supplementaryMotor","precentral"]],
    [/运动|手指|握拳|动作|肢体|motor cortex|finger tap|movement/i,"运动控制",["precentral","supplementaryMotor","cerebellum"]],
    [/触觉|躯体感觉|体感|tactile|somatosensory/i,"躯体感觉",["postcentral","insula"]],
    [/听觉|声音|音乐|听力|auditory|hearing|music/i,"听觉加工",["heschl","superiorTemporal"]],
    [/视觉|视力|视觉刺激|视野缺损|视信息|visual|vision/i,"视觉加工",["intracalcarine","occipitalPole","lateralOccipital"]],
    [/痛觉|疼痛|内感受|pain|interoception/i,"痛觉与内感受",["insula","anteriorCingulate","thalamus"]],
    [/睡眠|觉醒|感觉中继|做梦|做夢|sleep|arousal/i,"睡眠与觉醒",["thalamus","brainstem"]],
    [/抑郁|情绪|情感调节|depression|emotion/i,"情绪调节",["amygdala","medialFrontal","anteriorCingulate"]],
    [/决策|风险偏好|价值评估|decision making|decision-making/i,"决策与价值评估",["orbitofrontal","medialFrontal","accumbens"]],
    [/记忆|回忆|memory|memorization/i,"记忆",["hippocampus","parahippocampal"]],
    [/基底节|纹状体|basal ganglia|striatum/i,"基底节与纹状体",["caudate","putamen","pallidum"]],
    [/跨半球|半球之间|左右脑.*连接|interhemispheric/i,"半球间连接",["callosum"]],
    [/前额叶|额叶|prefrontal|frontal lobe/i,"额叶分区",["middleFrontal","medialFrontal","superiorFrontal","frontalPole"]],
    [/枕叶|occipital lobe/i,"枕叶分区",["occipitalPole","lateralOccipital","cuneus"]],
    [/颞叶|temporal lobe/i,"颞叶分区",["superiorTemporal","middleTemporal","temporalPole"]],
    [/顶叶|parietal lobe/i,"顶叶分区",["superiorParietal","angular","supramarginal"]]
  ];
  const aliases=A.regions.flatMap(r=>[...new Set([...r.aliases,...(extensions[r.key]||[])])].map(s=>[s,r.key]))
    .sort((a,b)=>b[0].length-a[0].length);
  const escape=s=>s.replace(/[.*+?^{}$()|[\]\\]/g,"\\$&");
  function locate(text){
    let raw=text;
    const candidates=[];
    for(const [s,key] of aliases){
      const re=new RegExp(/[a-z]/i.test(s)?"\\b"+escape(s)+"\\b":escape(s),"ig");
      raw=raw.replace(re,(term,start)=>{
        candidates.push({key,start,end:start+term.length});
        return "_".repeat(term.length);
      });
    }
    candidates.sort((a,b)=>a.start-b.start);
    return {candidates,raw};
  }
  function sideIn(t){
    const v=t.replace(/从[左右](?:侧面|边|侧|面)?(?:看|观察|向内)/g,"").replace(/左右对称/g,"双侧")
      .replace(/(?:左手|右手|左脚|右脚|左耳|右耳|左眼|右眼|左撇子|右撇子)/g,"");
    const l=/左|\bleft\b/i.test(v),r=/右|\bright\b/i.test(v);
    if(/双|两侧|两边|bilateral|\bboth\b/i.test(v)||l&&r)return "both";
    return l?"left":r?"right":null;
  }
  function regionName(key,side){
    return key?A.describe({key,side}):"全脑";
  }
  function basisFor(r,explicit){
    return r?.source==="reference"?"midline":G.defaults[explicit||r?.plane||"axial"];
  }

  // A research question can mention a fluid, a compartment and a process.
  // A venous sinus is not an alias for the superior sagittal sinus. A ventricular
  // segmentation is likewise not a mask of the full CSF compartment.
  const fluidConcepts={
    csf:/脑脊(?:髓)?液|脑髓液|\bcsf\b|cerebro[\s-]*spinal[\s-]+fluid/i,
    venous:/静脉窦|硬(?:脑)?膜窦|矢状窦|\b(?:venous|dural|sagittal)[\s-]+sinus(?:es)?\b/i,
    nearSSS:/矢状窦旁|矢状旁(?:硬)?脑膜|矢状旁硬膜|parasagittal[\s-]+dura\b/i,
    outflow:/引流|回流|流入|流出|流向|外流|排出|排泄|排空|吸收|清除|清运|廓清|通路|汇入|进入|转运|交换|循环|经由|回收|渗入|\b(?:drain(?:s|ed|ing|age)?|outflow|efflux|clearance|absorption|resorption|flow|flows|transport|egress|uptake)\b/i,
    dynamics:/流速|流量|速度|压差|压力|速率|效率|流向|方向|多快|多少|时序|时间曲线|动态(?:观测|观察|成像|变化|扫描|过程)|速度编码|相位对比|示踪|\b(?:velocity|rate|flow direction|volume per|kinetics|quantif\w*|measure\w*|tracer|4d[\s-]+flow|phase[\s-]+contrast)\b/i,
    quantify:/测量|测算|定量|量化|计算|测定|实测|测一下|测一测|测流|有多快|有多少|流速是多少|流量是多少|绘制.*曲线|动态(?:观测|观察|成像|扫描)|追踪|实时|相位对比|速度编码|\b(?:measure\w*|quantif\w*|track(?:ing)?|calculate|4d[\s-]+flow|phase[\s-]+contrast)\b/i,
    otherSinus:/(?:下矢状|横|乙状|海绵|直|岩上|岩下|枕|蝶顶|边缘)(?:静脉)?窦|窦汇|窦交汇|\b(?:inferior[\s-]+sagittal|transverse|sigmoid|cavernous|straight|occipital|petrosal)[\s-]+(?:venous[\s-]+)?sinus(?:es)?\b|confluence of (?:the )?sinuses/i,
    otherFluid:/中脑导水管|脑导水管|脉络丛|蛛网膜颗粒|脑脊液漏|脑脊液.{0,5}静脉瘘|(?:硬)?脑膜淋巴|类淋巴|蛛网膜下腔|脊髓蛛网膜|aqueduct|choroid plexus|arachnoid granulation|subarachnoid|glymphatic|meningeal lymphatic|csf[ -](?:venous fistula|leak)/i,
    ventricles:/脑室(?:内|系统|腔)?|\bventric(?:les?|ular)\b/i,
    laterality:/(?:左|右|双|两)(?:侧|边)?(?:的)?(?:硬脑膜|颅内|脑)?静脉窦|\b(?:right|left|bilateral)\s+(?:dural\s+)?venous\s+sinus/i
  };
  const referenceChoices={
    sss:{label:"上矢状窦旁参考",command:"观察上矢状窦，正中矢状位"},
    ventricle:{label:"双侧侧脑室",command:"观察双侧侧脑室"},
    whole:{label:"全脑结构概览",command:"全脑扫描"}
  };
  const referenceLimit="图谱没有窦腔分割，静态 T1 无法判断引流方向或测量流速。";
  function ask(message,keys){
    const err=Error(message);
    err.choices=keys.map(k=>referenceChoices[k]);
    throw err;
  }
  function fluidStudy(text,explicit){
    const input=text.replace(/([一-龥])\s+(?=[一-龥])/g,"$1")
      .replace(/[‐‑‒–—−→_/]/g,"-")
      .replace(/[腦靜脈竇狀橫側迴經顱壓]/g,c=>({"腦":"脑","靜":"静","脈":"脉","竇":"窦","狀":"状","橫":"横","側":"侧","迴":"回","經":"经","顱":"颅","壓":"压"})[c]);
    const f=Object.fromEntries(Object.entries(fluidConcepts).map(([name,re])=>[name,re.test(input)]));
    const sss=explicit.includes("sss");
    if(f.otherSinus)ask("你指定的静脉窦没有独立标注，无法精确定位。可以改看全脑结构。",["whole"]);
    if(f.otherFluid){
      const choices=/脑室|ventric/i.test(input)?["ventricle","whole"]:
        /蛛网膜颗粒|脑膜淋巴|arachnoid granulation|meningeal lymphatic/i.test(input)?["sss","whole"]:["whole"];
      ask("当前图谱没有单独标注该结构或通路。以下选项只能提供其他解剖参考。",choices);
    }
    if(!f.csf&&!f.venous&&!f.nearSSS&&!sss){
      if(f.ventricles&&!explicit.length)ask("当前图谱只分割了侧脑室。请选择要看的范围。",["ventricle","whole"]);
      return null;
    }
    if(f.laterality)ask("左右侧静脉窦不能用正中面代替。当前可改看全脑结构。",["whole"]);
    const venous=sss||f.venous||f.nearSSS;
    const alternatives=venous?["sss","whole"]:["ventricle","sss","whole"];
    const requestMeasure=f.quantify&&(f.outflow||f.dynamics||/测量|量化|计算|定量|测定|实测/.test(input));
    if(requestMeasure||/(?:流量|流速|压力|引流量|引流速度|引流效率|引流速率|示踪成像)|\b(?:flow rate|velocity|pressure)\b/i.test(input))
      ask("目前只模拟静态 T1 结构图，无法测量流量、流速、压力或引流效率。可以改看解剖结构。",alternatives);
    const unrelated=explicit.some(k=>k!=="sss"&&k!=="ventricle");
    if(unrelated&&venous)
      ask("同时识别到其他脑区和静脉窦。请核对脑区名称，或选择要看的结构参考。",alternatives);
    if(unrelated&&f.csf)return {kind:"explicit"};
    if(explicit[0]==="ventricle"){
      return {kind:"explicit",hint:"按侧脑室的解剖分割定位。静态 T1 图像不能显示脑脊液流动。"};
    }
    // Ringstad & Eide (2020), doi:10.1038/s41467-019-14195-x, supports the
    // parasagittal region as anatomical context, not proof of a route into a sinus.
    if(sss||f.nearSSS||(f.csf&&f.venous)){
      const study=f.csf||f.outflow||f.nearSSS;
      if(!study)return {kind:"explicit"};
      const label=f.csf&&f.outflow?"脑脊液引流 · 静脉窦旁":f.csf?"脑脊液与静脉窦":"上矢状窦旁结构";
      return {kind:"reference",label,primary:"sss",concepts:["csf","venous","nearSSS","outflow"].filter(k=>f[k]),
        title:"上矢状窦旁参考",hint:"建议在正中矢状面观察上矢状窦附近。"+referenceLimit};
    }
    if(f.venous)ask("静脉窦有多处。当前仅能提供上矢状窦旁的中线参考，或改看全脑结构。",alternatives);
    if(f.csf&&f.ventricles)
      ask("图谱可定位侧脑室，未覆盖完整脑室系统。请选择需要的结构参考。",["ventricle","whole"]);
    ask("脑脊液分布在多个空间。想看侧脑室，还是上矢状窦附近？当前只能查看结构。",alternatives);
  }
  function chooseReference(request,option){
    // Alternatives are explicit changes of scope, always shown in the manual preview.
    const selected=interpret(option.command);
    selected.text=request.trim();
    selected.hint=selected.spec.key==="sss"?referenceLimit:selected.spec.key==="ventricle"?
      "仅定位两侧侧脑室。静态 T1 不能显示脑脊液的流动。":"已改为全脑结构概览，未单独定位原问题中的结构。";
    selected.study={kind:"alternative",title:option.label};
    return selected;
  }
  function interpret(q,ai=null,preflight=false){
    let text=String(q).trim().normalize("NFKC").replace(/\s+/g," ");
    if(!text)throw Error("请输入科学问题或扫描位置，也可以从脑区目录中选择。");
    if(text.length>240)throw Error("请将输入缩短到 240 个字以内。");
    if(/sk-[a-z0-9_-]{12,}|bearer\s+\S+|openai_api_key\s*=/i.test(text))
      throw Error("输入中可能含有密钥，已阻止发送。请清空并使用本机配置窗口。");
    if(/(?:不要|不扫|别扫|不看|排除|避开|除了|不包含|except |avoid |without |exclude |not the )/i.test(text)){
      const correction=text.match(/(?:改成|改为|换成|而是|改扫|只看|只扫)(.+)$/);
      if(correction)return interpret(correction[1],ai,preflight);
      throw Error("请直接说明要保留的脑区和侧别，避免按排除条件误选。");
    }
    const remainder=locate(text).raw;
    if(/底丘脑|丘脑底核|丘脑下核|丘脑枕|上丘脑|丘脑下部|松果体囊肿|下丘脑.{0,4}核|脑桥小脑角|小脑脑桥角|脑桥臂|视交叉上核|subthalamic|suprachiasmatic nucleus|cerebellopontine/i.test(text)||
      /垂体|延髓|中脑(?!导水管)|黑质|红核|颅骨|肿瘤|病灶|膝状体|pituitary|medulla|midbrain|tumou?r|lesion/i.test(remainder))
      throw Error("图谱未单独标注这个目标。请在脑区目录中选取可用结构，或指定全脑扫描。");
    if(/(?:^|[^a-z])(?:T2w?|FLAIR|DWI|DTI|MRA|MRV|SWI|ASL)\b/i.test(text))
      throw Error("本机模拟器输出 T1 加权结构图像。请指定脑区、方向或层厚。");
    if(/(?:\d|[一二两三四五六七八九十])\s*(?:cm\b|厘米|公分)|(?:层厚|厚度)\s*[-−]|(?:层厚|厚度)\s*\d+\s*[-~到至]\s*\d+/i.test(text))
      throw Error("请使用一个明确的层厚，范围为 1 至 10 毫米。");
    const normalized=text.replace(/层厚度/g,"层厚").replace(/([左右双])脑室/g,"$1侧脑室")
      .replace(/胼胝体的?前端?(?:与|和|到|至|、)?后端(?:的?连线)?/g,"胼胝体前后缘")
      .replace(/corpus callosum line/ig,"胼胝体基线")
      .replace(/([一二两三四五六七八九十]+)\s*(毫米|mm)/ig,(_,n,unit)=>{
        if(n.length!==1)throw Error("层厚支持 1 至 10 mm 的整数。");
        return String(n==="两"?2:"零一二三四五六七八九十".indexOf(n))+unit;
      })
      .replace(/(?:在)?(?:冠状位?|coronal)\s*(?:上|中)[^，,。]{0,12}?(?:中线|正中线)(?:与|和|跟)(?:大脑)?纵[列裂](?:对齐|重合|平行)/ig,"")
      .replace(/(?:在)?(?:矢状位?|sagittal|冠状位?|coronal|横断位?|axial)\s*(?:上|中)(?=.{0,18}(?:基线|定位|连线|平行|对齐|胼胝体|AC[-–]?PC))/ig,"");
    const parsed=PlanningAgent.split(normalized);
    if(parsed.issue)throw Error(parsed.issue.message);
    const edits=parsed.changes;
    const named=normalized.replace(/胼胝体(?:的)?(?:前下?[缘端]?(?:与|和|、)?后下?[缘端]?|膝部?(?:和|与|到|至)压部|连线|基线)|脑干(?:的)?(?:走行|走形|延长线|基线)|corpus callosum line|callosal line|brainstem line/ig," ");
    const {candidates,raw}=locate(named);
    let explicit=[...new Set(candidates.map(m=>m.key))];
    const windows=explicit.filter(k=>I.get(k));
    if(windows.length){
      const window=I.get(windows[0]);
      if(windows.length>1)throw Error("一次只估计一个观察窗，请分别指定要看的结构。");
      if(explicit.length>1&&/(?:参照|参考|借助|利用|依据|根据|通过|之间|间隙|定位|推测|推断|估计|using|between|relative to)/i.test(text)
        &&explicit.every(k=>k===window.key||window.anchors.includes(k)))explicit=[window.key];
      if(explicit.length>1)throw Error("请指定一个间接定位目标。可以说明要用的参照结构。");
    }
    const study=fluidStudy(text,explicit);
    if(/脑膜|腦膜/.test(text)&&!study)
      throw Error("图谱中没有独立的脑膜分割。请指定其他解剖目标。");
    const topic=study?null:topics.find(([pattern])=>pattern.test(text));
    const full=/全脑|全颅|整个脑|整个大脑|脑部常规|头颅常规|全头|整脑|whole[ -]?brain|entire brain|full[ -]?brain|^(?:请|帮我|我|想要?|需要|一下|看|观察|扫描?|采集|做|模拟|一个|的|常规)*[头脑]部(?:扫描|MRI|磁共振|成像)?[。！!]*$/i.test(text)||edits.scope==="whole";
    const directions=[
      ['axial',/横断|横切|横截|轴位|轴向|轴状|轴面|横轴|水平位|水平面|transverse|axial|horizontal/i],
      ['coronal',/冠状|冠狀|冠位|冠面|额状|coronal|frontal view/i],
      ['sagittal',/矢状|矢狀|矢位|矢面|失状位|正中面|sagittal|沿中线/i]
    ].filter(([,p])=>p.test(raw)).map(([n])=>n);
    if(directions.length>1)throw Error("一个层组使用一个切面，请选横断位、冠状位或矢状位。");
    // Reject ambiguous requests in both manual and automatic mode. Never auto-fallback
    // to a different structure when the provider rejects or cannot classify a request.
    if(ai){
      if(ai.decision==="measurement")throw Error("静态 T1 模拟无法做这项测量。请改问希望观察哪些解剖结构。");
      if(ai.decision==="unsupported")throw Error("当前图谱或 T1 模拟不支持该目标。可打开脑区目录选择结构。");
      if(ai.decision==="clarify")throw Error("请补充想研究的具体过程或脑区，再生成规划。");
      if(!Array.isArray(ai.targets)||ai.targets.length>3||new Set(ai.targets).size!==ai.targets.length||
         ai.targets.some(k=>!A.byKey.has(k))||!["whole","suggest"].includes(ai.decision)||
         (ai.targets.length>0)!==(ai.decision==="suggest"))
        throw Error("模型返回的目标不在图谱目录内，请重新描述需求。");
    }
    const recommended=ai?ai.targets:topic?.[2];
    const inferred=!explicit.length&&!study?.primary&&!full&&!!recommended?.length;
    const candidatesList=explicit.length?explicit:study?.primary?[study.primary]:inferred?recommended:[];
    const key=candidatesList[0]||null;
    const r=A.byKey.get(key),reference=r?.source==="reference",indirect=r?.source==="indirect";
    if(indirect){
      if(/左|右|\b(?:left|right)\b/i.test(named)&&sideIn(named)!=="both"&&sideIn(named))
        throw Error("此观察窗以中线为参照，不能单独定位左侧或右侧。");
      if(/测量|定量|量化|测定|实测|计算.{0,6}体积|分割|测流|流量|流速|浓度是多少|\b(?:measure\w*|quantif\w*|segment\w*|velocity|flow rate)\b/i.test(text))
        throw Error("间接定位只提供结构观察窗，无法分割、测量体积或动态功能。");
      if(G.projected(edits.basis))throw Error("没有目标分割，无法确定长轴。请指定常规切面。");
    }
    const learned=ViewIntent.predict(raw.toLowerCase().replace(/\s/g,""));
    const direction=directions[0]||(!edits.basis&&learned.score>=.74&&/正面|侧面|前后|头顶|上下|分开|俯视|横着|侧脸|面部|正脸|从左|从右/.test(raw)?learned.plane:null);
    if(!preflight&&!key&&!full&&!direction&&!edits.basis)
      throw Error("还不能确定扫描目标。请补充一个具体脑区，或打开脑区目录选择。");
    if(!preflight&&!key&&!full&&direction&&/核|区域|回|脑区|组织|神经|动脉|静脉|血管|结构|脑叶|皮层|病变/.test(raw))
      throw Error("识别到了切面，但目标名称不明确。请从脑区目录选择。");
    const partsSide={};
    for(let i=0;i<candidates.length;i++){
      const c=candidates[i];
      const sub=candidates.length>1?named.slice(candidates[i-1]?.end||0,c.start):named;
      const next=sideIn(sub),prev=partsSide[c.key];
      partsSide[c.key]=prev&&next&&prev!==next?'both':next||prev||'both';
    }
    let side=r?.paired?(partsSide[key]||sideIn(text)||'both'):'none';
    if(key==='ventricle'&&/双侧脑室|两侧脑室/.test(named))side='both';
    if(key==='ventricle'&&/左脑室|右脑室/.test(named))side=sideIn(named)||'both';
    const basis=edits.basis||basisFor(r,direction);
    if(reference&&(basis!=='midline'||(direction&&direction!=="sagittal"))){
      if(key==="sss")ask("上矢状窦仅有正中矢状面参考，无法按所选方向定位。",["sss","whole"]);
      throw Error("当前图谱只提供这一结构的正中矢状参考面。");
    }
    if(direction&&!G.projected(basis)&&G.family(basis)!==direction)
      throw Error("切面与解剖基线方向冲突，请保留一个条件。");
    const canFocus=!!r&&!reference;
    if(!canFocus&&(!preflight||study?.primary||explicit.length)&&(edits.scope==="target"||G.projected(basis)))throw Error("局部覆盖或长轴定位需要带分割的脑区。");
    const local=canFocus&&!full&&(edits.scope==="target"||explicit.length<2);
    const values=[...normalized.matchAll(/([+-]?(?:[0-9]*\.)?[0-9]+)\s*(?:mm|毫米)/ig)];
    if(values.length>1)throw Error("请指定一个层厚，视野将根据图谱自动计算。");
    let mm=edits.thickness??(values.length?Number(values[0][1]):null);
    if(mm!=null&&(!Number.isInteger(mm)||mm<1||mm>10))throw Error("层厚支持 1 至 10 mm 的整数。");
    if(preflight)return text;
    const spec={key,side,basis,scope:local?"target":"whole",thickness:mm??(local?1:3),margin:24};
    let hint="";
    if(ai&&inferred){
      hint=`建议优先观察${regionName(key,side)}。`+(reference?
        "仅使用正中参考面，没有独立分割。":"静态 T1 只能显示解剖结构。");
    }else if(inferred)hint=`按“${topic[1]}”建议优先观察${r.name}。本次只模拟结构成像。`;
    else if(explicit.length>1)hint=`以${regionName(key,side)}为主目标规划一组切片。`;
    else if(reference)hint="此结构按解剖中线定位，图谱中没有独立分割。";
    else if(/功能|激活|连接|fmri|task|functional|行为|相关性|诊断|疾病|是否|为什么|机制/i.test(text))
      hint="根据问题中的解剖目标定位。切片仅显示结构，无法直接回答功能或因果问题。";
    if(/海马亚区|subfields?|海马头|海马尾/i.test(text))hint="图谱只标注整个海马，本次按整侧海马规划。";
    if(/血流|血速|流量|灌注|perfusion|blood flow/i.test(text))hint+=" 本次只能观察结构，不能测量血流。";
    if(study?.hint)hint=study.hint;
    if(indirect)hint=r.relation+" 这是估计观察窗，目标没有独立分割。";
    const label=inferred?(ai?"研究问题":topic[1]):null;
    return {text,spec,hint,study,topic:study?.label||label,candidates:candidatesList,partsSide,direction,
            model:ai?.model||null,modelSuggested:!!(ai&&inferred),
            pinned:!!(direction||edits.basis),explicitThickness:mm!=null};
  }
  function prepareOnline(q){return interpret(q,null,true)}
  return {interpret,prepareOnline,chooseReference,regionName,basisFor};
})();
