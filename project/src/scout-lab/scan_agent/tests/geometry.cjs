const {frames,stacks}=JSON.parse(require("node:fs").readFileSync(0,"utf8"));
const path=require("node:path"),assert=require("node:assert/strict");
for(const f of ["anatomy","volume","planner","stack-render"])
  require(path.join(__dirname,"../../..","atlas-agent",f+".js"));
require("../web/scenes.js");
const {dot,scale,add}=MRIPlanner;
let nLines=0,nMiss=0;
for(const stack of stacks){
  let cuts=0;
  for(const frame of frames){
    const {lines,center,boundary}=ScanScenes.scoutGeometry(frame,161,stack);
    const col=frame.slice(0,3).map(row=>row[0]/1.5),up=frame.slice(0,3).map(row=>-row[1]/1.5);
    const c=stack.slices[stack.preview-1].centerRAS;
    assert(Math.abs(dot(c,col)-center[0])<1e-6&&Math.abs(dot(c,up)-center[1])<1e-6);
    assert(boundary.length>=4&&boundary.length<=6);
    for(const [i,line] of lines.entries()){
      if(!line){nMiss++;continue}
      cuts++;nLines++;
      for(const [x,y] of line){
        const pt=add(scale(col,x),up,y),delta=add(pt,stack.slices[i].centerRAS,-1);
        assert(Math.abs(dot(stack.sliceDirection,delta))<1e-5);
        assert(Math.abs(dot(stack.screenRight,delta))<=stack.fov[0]/2+1e-4);
        assert(Math.abs(dot(stack.screenUp,delta))<=stack.fov[1]/2+1e-4);
      }
    }
  }
  if(stack.target.side==="both")assert(cuts>0);
}
assert(nLines&&nMiss);
console.log("Checked",nLines,"finite plane intersections and",nMiss,"non-intersections");
