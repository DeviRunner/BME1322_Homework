"""Run the frozen evaluation estimators on a single research packet, with no network, test ID or hidden motion input."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='2'
import argparse
from pathlib import Path
import numpy as np
from geometry import Stack
from estimator import load_scout
from . import ROOT,MAN,MODELS,load,save,sha,verify_files
from .engine import solve_arrays
from . import pyramid

def main():
    p=argparse.ArgumentParser(description="Research only. RAS millimeters, no scanner command output.")
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--scout',type=Path,help="Packet with only images and pixel_to_scanner.")
    g.add_argument('--full',type=Path,help='C only. A three-dimensional NIfTI already in physical scanner coordinates.')
    p.add_argument('--method',default="AB",choices=['A','B','AB'])
    p.add_argument('--basis',default='acpc',choices=['acpc','callosal'])
    p.add_argument('--task',choices=list(load(MAN/'commands.json')))
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    if args.output.exists():raise FileExistsError('Select a new output path')
    base=Stack.from_plan(load(ROOT/'plans'/('whole-'+args.basis+'.json')))
    blob=dict(simulationOnly=True,coordinate_system="RAS+ in mm",registration={},example_stack=args.basis)
    if args.full:
        if args.task is not None or args.method!='AB':p.error("Use --full by itself for the three-dimensional reference.")
        import nibabel as nib
        from full_model import estimate_3d
        from simulate import Scanner
        ob=nib.load(args.full)
        if len(ob.shape)!=3 or ob.header.get_xyzt_units()[0]!='mm':raise ValueError("Expected a 3D image and mm coordinates")
        v=np.asanyarray(ob.dataobj,dtype=np.float32)
        if not np.isfinite(v).all():raise ValueError('Non-finite input')
        M,d=estimate_3d(*Scanner(v,ob.affine).volume(1.5),model='mni')
        blob['registration']['C']=dict(scanner_from_atlas=M,atlas_from_scanner=np.linalg.inv(M),diagnostics=d,
                                     stack=base.transform(M).export(1.))
    else:
        if args.task is not None and 'B' not in args.method:p.error('All planning comparisons use registration B. Add --method B or AB.')
        im,mats=load_scout(args.scout)
        if not (pyramid.DST/'index.json').is_file():pyramid.make()
        verify_files(load(pyramid.DST/'index.json')['files'])
        params=load(MAN/'reg_frozen.json')['selection']
        for m in args.method:
            obj=solve_arrays(im,mats,m,**params[m])
            blob['registration'][m]=dict(**obj,stack=base.transform(obj['scanner_from_atlas']).export(1.))
        if args.task:
            from .plan_agent import prescribe
            job=load(MAN/'commands.json')[args.task]
            blob['command']=job['command']
            blob['planning']=prescribe(blob['registration']['B'],job['plan'],dict(images=im,pixel_to_scanner=mats))
    save(args.output,blob,True)
    print('Registration:',list(blob['registration']))
    if args.task:
        print('Planning preview layers (1-based):',{k:v['preview'] for k,v in blob['planning']['plans'].items()})
    print(args.output)
if __name__=="__main__":main()
