"use strict";

// Parse geometry separately so anatomical words used as reference lines are
// not confused with a second target. One normalized plan drives speech and UI.
globalThis.PlanningAgent = (() => {
  const G=MRIPlanner;
  const standard = () => ({
    mode:"planning", basis:"acpc", axialBasis:"acpc", scope:"whole",
    thickness:5, margin:12, plane:"axial", zoom:false, key:null, side:"none"
  });
  const params=["mode","basis","axialBasis","scope","thickness","margin"];
  const pick=p=>Object.fromEntries(params.map(k=>[k,p[k]]));
  const want=(message,options=[])=>({kind:"ask",message,options});
  const basisPatterns = [
    ["perpendicular",/(?:垂直于?|正交于?|正交|与)?(?:该|目标区?|结构|分割|脑区|其|它)?的?(?:长轴(?:方向)?(?:相?垂直|正交)|短轴(?:方向)?)|(?:垂直于?|正交于?)(?:目标区?|结构|分割|脑区|其|它)?的?长轴(?:方向)?|perpendicularto(?:the)?longaxis|shortaxis/g],
    ["parallel",/(?:沿着?|平行于?|顺着?|按|与)?(?:该|目标区?|结构|分割|脑区|其|它)?的?长轴(?:方向)?(?:相?平行)?|(?:along|parallelto)?(?:the)?longaxis/g],
    ["acpc",/(?:ac[-–—~／/]?pc|前后连合|前连合(?:与|和|到|至|、|[-–])?后连合)(?:的)?(?:连线|线|基线)?/g],
    ["callosal",/(?:胼胝[体體](?:的)?(?:前(?:下)?[端缘]?和?后(?:下)?[端缘]?|膝部?(?:和|到|与|至)?压部)(?:的)?(?:连线|线)?|胼胝[体體](?:连线|基线)|callosalline|cc线)/g],
    ["stem",/(?:脑干(?:的)?(?:长轴线|走[形行]|基线|延长线)|brainstemline)/g],
    ["midline",/(?:大脑纵裂|脑纵裂|纵裂中线|interhemisphericfissure)(?:线|方向)?/g]
  ];
  const num=n=>({"一":1,"两":2,"二":2,"三":3,"四":4,"五":5,"六":6,"七":7,"八":8,"九":9,"十":10})[n]??Number(n);

  function split(raw) {
    let s=raw.normalize("NFKC").toLowerCase().replace(/\s+/g,"").replace(/[。！？!?]/g,"").slice(0,240);
    const changes={};
    let issue;
    // Bind a relation preceding a named target, e.g. 垂直于左侧丘脑的长轴.
    s=s.replace(/垂直于?((?!目标|结构|脑区|分割|其|它|该|于|的|长轴)[^，,、]{1,19}?)的?长轴/g,"$1垂直目标长轴")
      .replace(/(?:脑干的?长轴线|以脑干的?长轴为基准)/g,"脑干走行");
    for(const [key,re] of basisPatterns){
      s=s.replace(re,(word,idx,source)=>{
        if(/(?:不想|不要|不按|不用|取消|别用|排除|不看)(?:使用|用|按|沿)?$/.test(source.slice(0,idx))) {
          issue=want("请直接指定要用的定位基线。",["AC–PC","胼胝体前后缘","脑干走行","大脑纵裂"]);
        }
        if(changes.basis && changes.basis!==key) {
          issue=want("一组切片只能使用一个方向基准，请选一条。",[G.basisNames[changes.basis],G.basisNames[key]]);
        }
        changes.basis=key;
        return " ";
      });
    }
    if(changes.basis)s=s.replace(/(?:取|参考|以|按|用|沿|与)?(?:平行于?|为基准|作为?基线|基线|连线|为参考|相平行)/g,"");
    if(/(?:保持|固定|沿用)(?:原来|上次|当前|相同)?的?(?:fov|视野)(?:不变)?|(?:fov|视野)(?:保持)?不变/.test(s)){
      changes.fixField=true;
      s=s.replace(/(?:保持|固定|沿用)(?:原来|上次|当前|相同)?的?(?:fov|视野)(?:不变)?|(?:fov|视野)(?:保持)?不变/g,"");
    }
    const cmd=(re,k,value)=>{
      s=s.replace(re,()=>{
        if(changes[k] && changes[k]!==value)issue=want("指令里有两种不同的设置，请选择其中一种。",
          k==="scope"?["全脑覆盖","目标区覆盖"]:["切片规划","图谱浏览"]);
        changes[k]=value;
        return " ";
      });
    };
    cmd(/切片规划|层组规划|扫描规划|规划模式|规划视图|切片计划|规划切片|planningmode/g,"mode","planning");
    cmd(/图谱浏览|浏览图谱|图谱模式|浏览模式|atlasmode/g,"mode","atlas");
    cmd(/全脑(?:覆盖|范围|视野|fov|模式|规划)|(?:覆盖|扫描范围为?|范围改为|视野改为)(?:整个)?全脑|wholebrain(?:coverage|fov)/g,"scope","whole");
    cmd(/(?:仅|只)?(?:覆盖|扫描|范围改为|视野改为)(?:当前|这个|该)?(?:目标区?|脑区|结构|区域|roi)|(?:目标区?|脑区|局部|roi)(?:覆盖|视野|fov|范围|规划|模式)|^目标区$|^局部扫描$/g,"scope","target");
    if(/(?:仅|只)覆盖/.test(s)){
      changes.scope="target";s=s.replace(/(?:仅|只)覆盖/g,"");
    }
    if(/(?:层厚|厚度|thickness|厚层|薄层)/.test(s)){
      const pattern=/(?:层厚(?:度)?|厚度|thickness)(?:设置?|设定|调整?|改|切换|换|用)?(?:到|成|为|是|用|=|:)?([+-]?\d+(?:\.\d+)?|[一二两三四五六七八九十])(?:mm|毫米)?|([+-]?\d+(?:\.\d+)?|[一二两三四五六七八九十])(?:mm|毫米)(?:的)?层厚/g;
      s=s.replace(pattern,(_,a,b)=>{
        const n=num(a||b);
        if(changes.thickness!=null || !Number.isInteger(n) || n<1||n>10)
          issue=want("本演示支持 1 至 10 mm 的整数层厚，请指定一个值。",["层厚 2 mm","层厚 3 mm","层厚 5 mm"]);
        changes.thickness=n;return " ";
      });
      if(/层厚|厚度|thickness|厚层|薄层/.test(s))
        issue=want("请选择模拟层厚，或直接说“层厚三毫米”。",["层厚 2 mm","层厚 3 mm","层厚 5 mm"]);
    }
    if(/层间距|层间隙|层间隔|间隔\d|层数(?:改|设)|(?:fov|视野)(?:改为|为|=|改成)?\d|(?:角度|倾斜|旋转)\d/.test(s))
      issue=want("当前按解剖基线自动计算角度、视野和层数，层间隙固定为 0。可调整覆盖范围与层厚。");
    const has=Object.keys(changes).length>0;
    if(has) {
      s=s.trim().replace(/^[,，、 ]+|[,，、 ]+$/g,"").replace(/\s/g,"");
      if(/^(?:请|给我|我|帮|想要?|看|改|设置|设|打开|定位|调|换|选择|用|采取|采用|以|按|与|为|向|沿|切换|切|至|成|到|做|的|把|扫描|层组|切片|和|并|再|然后|保持|不变|继续|参考|之前|使用|方式|方向|来|一下|对齐|,|、|吧)*$/.test(s))s="";
    }
    if(changes.mode==="atlas" && (changes.basis||changes.scope||changes.thickness))
      issue=want("设置基线、范围和层厚需要进入切片规划。",["切片规划","图谱浏览"]);
    return {rest:s,changes,issue,has};
  }

  class Agent extends AtlasAgent {
    reset(){
      super.reset();
      this.current=standard();
      this.pendingGeometry=null;
    }
    sync(plan,clear=false){
      this.current={...plan};
      if(clear){this.pending=null;this.pendingGeometry=null}
    }
    process(raw) {
      const q=split(raw);
      if(q.issue)return q.issue;
      const prev=this.current;
      const pending=this.pending;
      const edits={...(pending?this.pendingGeometry:null),...q.changes};
      if(edits.fixField && (edits.scope||prev.scope)==="target")
        return want("目标区视野会随分割重新计算。需比较不同脑区时，可先用全脑覆盖并固定解剖基线。",["全脑覆盖","目标区覆盖"]);
      delete edits.fixField;
      const index=String(raw).trim().match(/^(?:跳到|切到|看|显示|查看)?第\s*(\d+)\s*[层张]$/);
      if(index&&prev.mode==="planning")return {kind:"browse",layer:Number(index[1])-1};
      const reply=q.rest?super.process(q.rest):q.has?
        {kind:"locate",plan:{...prev,method:"context",keepPoint:true},message:"已调整视图。"}:super.process("");
      if(!reply.plan){
        this.pendingGeometry=this.pending?edits:null;
        return reply;
      }
      const plan=reply.plan, ref=Anatomy.byKey.get(plan.key)?.source==="reference";
      const pinned=plan.midline || ref;
      const explicit=plan.method==="explicit" || plan.method==="learned" ||
        (pending?.plane && plan.plane===pending.plane) || (pending?.views && plan.plane!==prev.plane);
      const program=!!(edits.scope||edits.basis||edits.thickness);
      const mode=plan.origin&&q.rest?"atlas":edits.mode||(program?"planning":prev.mode);
      if(mode==="planning")plan.origin=false;
      let basis=prev.basis,axialBasis=prev.axialBasis,scope=edits.scope||prev.scope;
      if(pinned)basis="midline";
      else if(explicit || mode==="atlas" && prev.mode==="atlas" && plan.method==="preset")
        basis=plan.plane==="axial"?axialBasis:G.defaults[plan.plane];
      if(edits.basis){
        if((pinned||explicit) && !G.projected(edits.basis) && G.family(edits.basis)!==plan.plane){
          this.current=prev;this.pending=null;this.pendingGeometry=null;
          const target=plan.key?Anatomy.describe(plan):"";
          return want("所选基线与切面方向冲突。请保留其中一个条件。",[target+G.planeLabel[plan.plane],(ref?"":target)+G.basisNames[edits.basis]]);
        }
        basis=edits.basis;
        if(["acpc","callosal"].includes(basis))axialBasis=basis;
        if(G.projected(basis) && !edits.scope)scope="target";
      }
      if(!plan.key||ref){
        if(edits.scope==="target"||G.projected(edits.basis)){
          this.current=prev;this.pending=null;this.pendingGeometry=null;
          return want("目标区覆盖和长轴拟合都需要分割。请先选一个带分割的脑区。",["双侧丘脑","左侧脑室","脑干"]);
        }
        scope="whole";
        if(G.projected(basis))basis=axialBasis;
      }
      if(mode==="planning"&&!G.projected(basis))plan.plane=G.family(basis);
      if(mode==="atlas"&&prev.mode==="planning"&&!explicit&&!pinned&&!plan.origin)plan.plane=prev.plane;
      if(plan.origin)basis=axialBasis;
      Object.assign(plan,pick(prev),edits,{mode,basis,scope,axialBasis,
        requestedPlane:G.projected(edits.basis) && explicit ? plan.plane : null});
      this.pendingGeometry=null;
      this.current={...plan};
      return reply;
    }
  }
  Object.assign(Agent,{standard,split});
  return Agent;
})();
if(typeof module!=="undefined")module.exports=globalThis.PlanningAgent;

