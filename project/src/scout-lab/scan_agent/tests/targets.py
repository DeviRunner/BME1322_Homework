"""Verify semantic aliases, all declared labels, and oblique scout overlays against metric geometry."""
import json,subprocess,sys,time
import numpy as np
from ..scanner import HERE,Visit,pool,checked_plan,encode

def run():
    folder=HERE/'tests'
    arg=['node',str(folder/'targets.cjs')]
    if '--sides' in sys.argv:arg.append('--sides')
    outputs=json.loads(subprocess.check_output(arg))
    v=Visit(pool()[0],np.random.default_rng(111))
    view=v.localize()
    v.scanner=None
    stacks=[]
    start=time.monotonic()
    errors=[]
    for i,plan in enumerate(outputs):
        try:
            checked_plan(plan)
            stack=v.prescribe(plan)['stack']
            assert stack['target']['key']==plan['target']['key']
            assert stack['target']['side']==plan['target']['side']
            assert 1<=stack['preview']<=stack['count']
            stacks.append(stack)
        except Exception as e:
            errors.append((plan['target']['name'],type(e).__name__,str(e)))
        if (i+1)%10==0:print(i+1,'of',len(outputs),'in',round(time.monotonic()-start,2),'s',flush=True)
    assert not errors,errors
    subprocess.run(['node',str(folder/'geometry.cjs')],input=encode(dict(frames=view['frames'],stacks=stacks)),check=True)
    print(len(stacks),'prescriptions with no access to a full individual volume')
if __name__=='__main__':run()
