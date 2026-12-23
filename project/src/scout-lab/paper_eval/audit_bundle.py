"""Run in an extracted paper-agent bundle. Uses only the Python standard library.
Cross-checks SHA-256, acquisition records and geometry with no network access.
"""
import json, hashlib, math, struct, gzip
from pathlib import Path, PurePosixPath

def check(read):
    def load(name): return json.loads(read(name).decode('utf-8-sig'))
    def sha(name): return hashlib.sha256(read(name)).hexdigest()
    def numeric(a,b): assert math.isclose(a,b,abs_tol=2.e-5),(a,b)
    def dot(a,b): return sum(x*y for x,y in zip(a,b))
    def unit(x): return [v/math.sqrt(dot(x,x)) for v in x]
    def cross(x,y):
        return [x[i-2]*y[i-1]-x[i-1]*y[i-2] for i in range(3)]
    manifest=load('manifest.json')['sha256']
    for name,h in manifest.items():
        assert not PurePosixPath(name).is_absolute() and '..' not in PurePosixPath(name).parts and '\\' not in name and ':' not in name
        assert sha(name)==h,name
    dec=load('results/decisions_sealed.json')
    for k,n in [('inputs','results/protocol.json'),('atlas','inputs/atlas.json'),('semantic','results/semantics.json'),('replies','inputs/replies.jsonl')]:
        assert dec[k]==manifest[n]
    lock=load('results/scans_sealed.json')
    assert lock['decisions']==manifest['results/decisions_sealed.json']
    protocol=load('results/protocol.json')
    qs=load('inputs/blind.json')
    queue=load('inputs/queue.json')
    for f in ('blind.json','queue.json'):
        assert manifest['inputs/'+f]==protocol['fixed']['scout-lab/paper_eval/work/'+f]
    assert len(qs)==len(queue)==12 and {q['id'] for q in qs}=={q['id']for q in queue}
    assert [q['id']for q in queue if q.get('stage')=='preflight']==['UN-EN']
    assert {e['id']:hashlib.sha256(e['query'].encode()).hexdigest() for e in queue if 'query'in e}==protocol['queries']
    receipts=[json.loads(r) for r in read('inputs/replies.jsonl').splitlines()]
    assert len(receipts)==11 and {r['id']:r['sha256'] for r in receipts}==protocol['queries']
    motions={}
    for k,h in lock['simulators'].items():
        p='scouts/'+k+'/'
        assert manifest[p+'simulator.json']==h
        state=load(p+'simulator.json')
        assert manifest[p+'input.npz']==state['input_sha']
        motions[k]=state['motion']
    trials={t['run']:t for t in load('results/trials.json')}
    windows={w['key']:w for w in load('results/panels.json')}
    scores=load('results/scores.json')
    assert len(trials)==42 and len(scores)==126 and len(windows)==21
    assert {k for k,t in trials.items() if t['state']=='acquired'}==set(lock['results'])
    assert all(('offset_mm'in s)==(s['run']in lock['results'])for s in scores)
    layers=measured=0
    for run,h in lock['results'].items():
        v=trials[run]; p='scans/'+run+'/'; packet=v['volume']+'-p'+str(v['trial'])
        assert manifest[p+'done.json']==h
        done=load(p+'done.json')
        assert done['packet']==manifest['scouts/'+packet+'/input.npz']
        assert all(manifest[p+f]==x for f,x in done['files'].items())
        plan=load(p+'plan.json')
        assert plan['preview']==v['preview'] and plan['simulationOnly']
        # NIfTI-1 little-endian sform in scanner RAS+. Read from the archive, not the scores.
        raw=gzip.decompress(read(p+'stack.nii.gz'))
        assert struct.unpack_from('<i',raw)[0]==348 and struct.unpack_from('<h',raw,254)[0]>0
        dim,w,h,count=struct.unpack_from('<4h',raw,40)
        assert dim==3 and count==v['layers']
        bits=struct.unpack_from('<h',raw,72)[0];start=int(struct.unpack_from('<f',raw,108)[0])
        assert len(raw)==start+w*h*count*bits//8
        layers+=count
        A=[struct.unpack_from('<4f',raw,280+i*16)for i in range(3)]
        center=[dot(a,[(w-1)/2,(h-1)/2,plan['preview']-1,1])for a in A]
        direction=unit([a[2]for a in A])
        motion=motions[packet]
        def move(pt,b):return [dot(m,list(pt)+[b])for m in motion[:3]]
        for s in (r for r in scores if r['run']==run):
            ref=windows[s['window']]
            c=move(ref['center_native'],1)
            u=move(ref['u_pixel'],0);vv=move(ref['v_pixel'],0)
            normal=unit(cross(u,vv))
            sine=cross(normal,direction)
            angle=math.degrees(math.atan2(math.sqrt(dot(sine,sine)),abs(dot(normal,direction))))
            off=abs(dot([x-y for x,y in zip(c,center)],direction))
            l,t,r,b=ref['bbox']
            rms=math.sqrt(off**2+((r-l)**2-1)*dot(u,direction)**2/12+((b-t)**2-1)*dot(vv,direction)**2/12)
            numeric(angle,s['angle_deg']);numeric(off,s['offset_mm']);numeric(rms,s['recommended_RMS_mm'])
            in_fov=all(abs(dot([x-y for x,y in zip(c,center)],unit([a[j] for a in A])))<plan['fov'][j]/2 for j in (0,1))
            ok=bool(angle<=5 and off<=3 and in_fov and ref['plane']==v['plane'])
            assert s['strict']==ok
            assert s['strict_window']==(ok and rms<=3 and s['footprint_pct']>=90)
            measured+=1
    assert (len(motions),len(lock['results']),layers,measured)==(15,24,1173,81)
    print(f"PASS {len(manifest)} file hashes, 12 inputs, 15 scout packets, 24 stacks, {layers} layers, {measured} plane comparisons.")

if __name__=='__main__':
    if not __debug__: raise SystemExit('Run without -O')
    home=Path(__file__).resolve().parent
    check(lambda name: (home/name).read_bytes())
