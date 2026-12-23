"""Reproduce the deployed automatic GUI. This process receives no reference geometry.
The visit object owns the volume; the registration module sees only a three-image packet.
"""
from . import D,PROJECT,LAB,WORK,OUT,sha,digest,now,read,write,table,node,run_key,scanpath,checkseal
from .text_api import cache,QUEUE
import json,sys,os,numpy as np
from pathlib import Path
from scan_agent.scanner import Visit,checked_plan,new_pose,picture,encode
from simulate import Scanner
from targeting.sources import read_minc
from PIL import Image
import gzip,hashlib,gc,io
import nibabel as nib
def decide():
    cfg=checkseal(inference=True);prompts=read(WORK/'blind.json')
    assert node(prompts,"preflight")==read(QUEUE)
    ledger=cache()
    assert set(ledger)==set(cfg['queries']),"Incomplete ledger. Never use silent fallbacks."
    for key,r in ledger.items():
        assert r['sha256']==cfg['queries'][key] and r['answer']['model'].startswith('gpt-6.2-sol')
    data=[dict(**e,answer=ledger.get(e['id'],{}).get('answer'))for e in prompts]
    result=node(data,"decide")
    assert [q['id']for q in result]==[q['id']for q in data]
    recs=[]; notes=[]
    for e in result:
        k=e['id'];reply=ledger.get(k,{}).get('answer',{})
        if e['stage']=='planned':checked_plan(e['plan'])
        recs.append(e)
        target=e.get('plan',{}).get('target') or {}
        rec=dict(id=k,stage=e['stage'],provider=reply.get('model'),api_decision=reply.get('decision'),
           api_targets=','.join(reply.get('targets',[])),api_plane=reply.get('plane'),target=target.get('key')or('whole'if 'plan'in e else ''),
           name=target.get('name')or('全脑'if 'plan'in e else ''),side=target.get('side'),scope=e.get('plan',{}).get('scope'),
           plane=e.get('plan',{}).get('plane'),basis=e.get('plan',{}).get('basis'),source=e.get('source'),reason=e.get('error',e.get('detail','')))
        print(k,rec['stage'],rec['name'],rec['plane'],rec['reason'][:44],flush=True)
        notes.append(rec)
    write(WORK/'atlas.json',recs,True)
    write(OUT/'semantics.json',notes,True);table(OUT/'semantics.csv',notes)
    write(OUT/'decisions_sealed.json',dict(inputs=sha(OUT/'protocol.json'),atlas=sha(WORK/'atlas.json'),
        semantic=sha(OUT/'semantics.json'),replies=sha(WORK/'replies.jsonl')),True)

def one_visit(src,trial,paths):
    from scan_agent.scanner import checked
    path=LAB/src['path']
    seed=src['seeds'][str(trial)]
    rng=np.random.default_rng(seed)
    verify=np.random.default_rng(seed)
    motion=new_pose(verify)
    if path.suffix=='.mnc':
        # Non-NIfTI MINC. Convert storage order and scaling only, preserving physical RAS.
        # Use Visit for all downstream operations including the scanner and GUI rendering.
        stat=path.stat();checked(path,src['sha'],stat.st_mtime_ns,stat.st_size)
        x,A=read_minc(path)
        visit=Visit.__new__(Visit)
        visit.scanner=Scanner(x,new_pose(rng)@A)
        visit.seed=int(rng.integers(2**62))
        visit.scouts=visit.scout_view=visit.matrix=visit.stack=visit.plan=visit.signature=None
        visit.review_flags=[]
        visit.ticket=visit.signal=visit.affine=visit.output=None
    else:visit=Visit((path,src['sha']),rng)
    assert int(verify.integers(2**62))==visit.seed
    np.testing.assert_allclose(visit.scanner.voxel_to_scanner,motion@nib.load(path).affine,atol=1e-5)
    visit.localize()
    assert set(visit.scouts)=={'images','pixel_to_scanner'} and visit.scouts['images'].shape==(3,161,161)
    base=WORK/'scouts'/f"{src['code']}-p{trial}"
    base.mkdir(exist_ok=True,parents=True)
    if not (base/'input.npz').exists():np.savez_compressed(base/'input.npz',**visit.scouts)
    for k,v in np.load(base/'input.npz').items():np.testing.assert_array_equal(v,visit.scouts[k])
    write(base/'simulator.json',dict(motion=motion,seed=seed,noise=visit.seed,input_sha=sha(base/'input.npz')),True)
    for entry in paths:
        code=entry['id'];key=run_key(code,src['code'],trial)
        folder=scanpath(key);folder.mkdir(exist_ok=True,parents=True)
        if (folder/'done.json').exists():
            assert all(sha(folder/f)==d for f,d in read(folder/'done.json')['files'].items());continue
        print('acquire',key,flush=True)
        # The simulator owns the source image. No target hint is provided by the source selection.
        try:
            cmd=visit.prescribe(entry['plan'])
            plan=cmd['stack']
            plan['modality']=src['series']
            # Correct the hardcoded T1 metadata label outside the algorithm for the WMn volume.
            write(folder/'plan.json',plan,True)
            layers=visit.scan(cmd['ticket'])
            b=visit.signal.shape
            display=np.frombuffer(layers,dtype='uint8').reshape(b[2],b[1],b[0])
            Image.fromarray(display[plan['preview']-1]).save(folder/'recommended.png')
            # Exact values reconstructed by the scanner, with scanner space sform and qform.
            img=nib.Nifti1Image(visit.signal,visit.affine)
            img.set_sform(visit.affine,code=1);img.set_qform(visit.affine,code=1)
            img.header.set_xyzt_units('mm')
            img.header['descrip']=('Course simulation | '+src['code']+' | B+C | not for clinical use').encode('ascii')
            (folder/'stack.nii.gz').write_bytes(gzip.compress(img.to_bytes(),compresslevel=1,mtime=0))
            files=['stack.nii.gz','plan.json','recommended.png']
            row=dict(key=key,state='acquired',packet=sha(base/'input.npz'),files={f:sha(folder/f)for f in files})
        except ValueError as ex:
            if str(ex).startswith(('该视野缺少有效信号','缺少有效脑影像','缺少足够的脑部信号')):
                row=dict(key=key,state='failed',message=str(ex),files={})
            else:raise
        write(folder/'done.json',row,True)
    del visit;gc.collect()
def scan():
    checkseal(inference=True)
    s=read(OUT/'decisions_sealed.json')
    assert s['atlas']==sha(WORK/'atlas.json') and s['inputs']==sha(OUT/'protocol.json')
    plans=read(WORK/'atlas.json')
    sources=read(WORK/'sources.json')
    sealed={}; virtual={}
    for v in sources:
        choices=[x for x in plans if 'plan'in x and x['id'][:2]==v['study']]
        if not choices:continue
        for trial in (1,2,3):
            codes=[run_key(q['id'],v['code'],trial)for q in choices]
            if not all((scanpath(k)/'done.json').exists()for k in codes):one_visit(v,trial,choices)
            for k in codes:
                info=read(scanpath(k)/'done.json')
                assert all(sha(scanpath(k)/f)==x for f,x in info['files'].items())
                sealed[k]=sha(scanpath(k)/'done.json')
            name=v['code']+'-p'+str(trial)
            virtual[name]=sha(WORK/'scouts'/name/'simulator.json')
    label=OUT/'scans_sealed.json'
    write(label,dict(utc=read(label)['utc']if label.exists()else now(),decisions=sha(OUT/'decisions_sealed.json'),results=sealed,simulators=virtual),True)
    print('sealed',len(sealed),'stacks and',len(virtual),'packets',flush=True)
if __name__=='__main__':
    {'decide':decide,'scan':scan}[sys.argv[1]]()
