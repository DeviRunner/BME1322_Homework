"use strict";
// Shared by the live browser and the paired simulation. Keep the V1 controller reproducible.
globalThis.ProtocolPlan=(()=>{
  const G=MRIPlanner,A=Anatomy,I=IndirectPlanning;
  const msg="定位协议与所选结构或切面不一致，请检查定位基线。";
  function request(parsed,mode){
    const s=parsed.spec,ref=A.byKey.get(s.key)?.source==="reference";
    const literal=PlanningAgent.split(parsed.text).changes.basis;
    const lockBasis=!!(literal||ref||G.projected(s.basis)||s.basis==="callosal"||
                          (parsed.pinned&&!parsed.direction));
    const plane=G.projected(s.basis)?(s.basis==="perpendicular"?"coronal":"axial"):G.family(s.basis);
    return {question:parsed.text,target:s.key||"whole",side:s.side,plane,basis:s.basis,
      lockPlane:!!(lockBasis||parsed.pinned||parsed.view?.selected),lockBasis,
      mode,model:parsed.model||null};
  }
  function apply(parsed,r,catalog){
    if(!r)return parsed;
    const d=request(parsed,r.mode);
    const c=catalog.protocols.find(item=>item.id===r.id);
    if(r.version!==catalog.version||r.initialBasis!==d.basis||r.initialPlane!==d.plane||
       !["fixed","retrieve"].includes(r.mode)||(d.lockPlane&&r.plane!==d.plane)||
       (d.lockBasis&&r.basis!==d.basis))throw Error(msg);
    if(r.id!=="keep"){
      if(!c||!Object.hasOwn(G.basisNames,c.basis)||c.basis!==r.basis||c.plane!==r.plane||
         !(c.targets.includes("*")||c.targets.includes(d.target)))throw Error(msg);
    }else if(r.basis!==d.basis||r.plane!==d.plane)throw Error(msg);
    const changed=r.basis!==d.basis;
    return {...parsed,spec:{...parsed.spec,basis:r.basis},protocol:{...r,changed,
      target:d.target,side:d.side,lockedPlane:d.lockPlane,lockedBasis:d.lockBasis,
      title:c?.title||"沿用当前规划",refs:c?.refs||[]}};
  }
  function make(planner,spec,parsed){
    const built=I.make(planner,spec),p=built.p;
    if(G.projected(spec.basis)&&parsed.direction&&p.plane!==parsed.direction&&spec===parsed.spec)
      throw Error("所选长轴基线与指定切面不一致，请只指定基线或切面。");
    if(spec===parsed.spec&&parsed.protocol?.id!=="keep"&&parsed.protocol&&
       p.plane!==parsed.protocol.plane)throw Error(msg);
    return built;
  }
  function info(parsed,spec){
    const p=parsed.protocol;
    if(!p)return null;
    return {...p,applied:p.id!=="keep"&&p.target===(spec.key||"whole")&&p.basis===spec.basis,
            actualBasis:spec.basis,actualTarget:spec.key||"whole",actualSide:spec.side};
  }
  return {request,apply,make,info};
})();
