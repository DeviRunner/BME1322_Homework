"""One virtual visit has one immutable native source, one pose, and one acquired scout packet."""
from __future__ import annotations
from pathlib import Path
from functools import lru_cache
import base64,gzip,hashlib,io,json,math,secrets,time
import nibabel as nib
import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation
from geometry import ROOT, Stack, homogeneous, require_rigid
from simulate import Scanner
from abc_eval.engine import solve_arrays
from targeting import regions
from . import indirect

HERE=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
MASKS=indirect.MASKS
BASES={'acpc':'axial','callosal':'axial','midline':'sagittal','stem':'coronal'}
def pool():
    result=[]
    for item in read(HERE/'inputs.json'):
        path=(ROOT/item['location']).resolve()
        if ROOT.resolve() in path.parents and path.is_file() and path.name.endswith('.nii.gz'):
            result.append((path,item['sha256']))
    return result
def default(o):
    if isinstance(o,np.ndarray):return o.tolist()
    if isinstance(o,np.generic):return o.item()
    raise TypeError(type(o).__name__)
def encode(obj):
    return json.dumps(obj,ensure_ascii=False,default=default,allow_nan=False,separators=(',',':')).encode('utf-8')
@lru_cache(maxsize=100)
def checked(path,digest,mtime,size):
    with path.open('rb') as f:valid=hashlib.file_digest(f,'sha256').hexdigest()==digest
    if not valid:raise ValueError('本地影像校验失败，请检查数据包。')
    return path
def new_pose(generator):
    axis=generator.normal(size=3)
    axis/=np.linalg.norm(axis)
    r=Rotation.from_rotvec(axis*np.deg2rad(generator.uniform(.01,10.)))
    return homogeneous(r.as_matrix(),generator.uniform(-10.,10.,size=3))
def checked_plan(p):
    if not isinstance(p,dict) or p.get('simulationOnly') is not True or p.get('format')!='AtlasMRI/template-plan-v1':
        raise ValueError('需要有效的图谱规划。')
    if p.get('scope') not in ('target','whole') or p.get('plane') not in ('axial','coronal','sagittal'):
        raise ValueError('图谱规划方向或范围无效。')
    if p.get('basis') not in (*BASES,'parallel','perpendicular'):
        raise ValueError('未知定位基线。')
    if p['basis'] in BASES and p['plane']!=BASES[p['basis']]:raise ValueError('基线与方向冲突。')
    target=p.get('target')
    by_anchor=False
    if target is not None:
        if not isinstance(target,dict) or not isinstance(target.get('key'),str):
            raise ValueError('图谱中未找到该结构。')
        by_anchor=target['key'] in indirect.RECIPES
        if not by_anchor:
            ref=MASKS.get(target['key'])
            if (not ref or target.get('source')!=ref['source'] or not isinstance(target.get('side'),str)
                or target.get('side') not in ref['labels'] or target.get('labels')!=ref['labels'][target['side']]
                or target.get('hasMask') is not (ref['source']!='reference')):
                raise ValueError('分割标签与目标不符。')
    if not by_anchor and not (target or {}).get('hasMask') and (p['scope']=='target' or p['basis'] not in BASES):
        raise ValueError('此目标只有解剖参考面，需要全脑覆盖。')
    try:
        if type(p.get('count')) is not int or type(p.get('preview')) is not int:raise ValueError()
        template=Stack.from_plan(p)
        if by_anchor:indirect.check_contract(p,template)
    except (KeyError,TypeError,IndexError,ValueError,OverflowError) as ex:
        raise ValueError('图谱几何信息不完整，请重新生成规划。') from ex
    if not (np.isfinite(template.fov).all() and min(template.fov)>=40. and max(template.fov)<=320.
            and 1<=template.thickness<=10 and template.gap==0. and template.count*template.thickness<=280.
            and max(abs(template.center))<140 and template.count<=260):
        raise ValueError('层组超出虚拟扫描范围。')
    return template
def picture(a):
    file=io.BytesIO()
    Image.fromarray(np.asarray(a,dtype='uint8')).save(file,format='PNG',compress_level=2)
    return 'data:image/png;base64,'+base64.b64encode(file.getvalue()).decode('ascii')
def gray(x,upper,low=0.,gamma=1.):
    return (np.clip((x-low)/max(upper-low,1.e-6),0,1)**gamma*255+.5).astype('uint8')
def solve_registration(scouts, review_flags=None):
    """Frozen B inference accepts only three measured images and their physical geometry."""
    if set(scouts)!={'images','pixel_to_scanner'}:raise ValueError('需要三张带几何坐标的定位像。')
    result=solve_arrays(scouts['images'],scouts['pixel_to_scanner'],'B',prior_weight=1.0)
    if review_flags is not None:
        review_flags.extend(result['diagnostics'].get('flags', ()))
    return require_rigid(result['scanner_from_atlas']),bool(result['diagnostics']['review'])
def solve_plan(atlas_to_scanner,p,scouts,details=None):
    """Same C planning rule as targeting.agent.prediction with obs=None. No re-acquisition."""
    if (p.get('target') or {}).get('key') in indirect.RECIPES:
        stack,evidence=indirect.locate(atlas_to_scanner,p,scouts)
        if details is not None:details['indirect']=evidence
        return stack,'anchorAdjusted' if evidence['applied'] else 'anchorPrior'
    if (p.get('target') or {}).get('hasMask'):
        stack,evidence=regions.locate(atlas_to_scanner,p,scouts)
        if evidence['method']!='three-visible':raise RuntimeError('Unexpected search input')
        return stack,'refined' if evidence['applied'] else 'transferred'
    return Stack.from_plan(p).transform(atlas_to_scanner),'reference' if p.get('target') else 'whole'
class Visit:
    def __init__(self,source,rng=None):
        self.touch=time.monotonic()
        self.token=secrets.token_urlsafe(20)
        path,digest=source
        s=path.stat()
        checked(path,digest,s.st_mtime_ns,s.st_size)
        rng=rng if rng is not None else np.random.default_rng()
        # Only the scanner owns the native image and perturbed affine.
        self.scanner=Scanner.from_file(str(path),new_pose(rng))
        if not np.isfinite(self.scanner.image).all():raise ValueError('缺少有效脑影像。')
        self.seed=int(rng.integers(2**62))
        self.scouts=self.scout_view=self.matrix=self.stack=self.plan=self.signature=None
        self.review_flags=[]
        self.ticket=self.signal=self.affine=self.output=None
    def localize(self):
        if self.scouts is None:
            scouts=self.scanner.scout(noise_seed=self.seed)
            images=scouts['images']
            self.scout_view=dict(images=[picture(gray(im,1.1,.032)) for im in images],
                                 frames=scouts['pixel_to_scanner'],size=int(images.shape[1]))
            self.scouts=scouts
        return self.scout_view
    def prescribe(self,p):
        if self.scouts is None:raise ValueError('请先采集三张定位像。')
        checked_plan(p)
        signature=hashlib.sha256(encode(p)).digest()
        if signature==self.signature:return self.plan
        if self.matrix is None:
            self.review_flags.clear()
            self.matrix,self.review=solve_registration(self.scouts,self.review_flags)
        details={}
        stack,search=solve_plan(self.matrix,p,self.scouts,details)
        # Fixed in-plane sample size for the whole stack. Sampling at a finer pitch does
        # not add anatomical resolution to the native input.
        pitch=max(.42,float(max(stack.fov))/320.)
        contract=stack.export(pitch)
        contract.update(scope=p['scope'],plane=p['plane'],basisName=p['basisName'],
            modality='T1w',registration='B',strategy='C',search=search,review=self.review,
            source='virtual scan only',atlasToScannerRAS=self.matrix,reviewFlags=list(self.review_flags),**details)
        ticket=secrets.token_urlsafe(20)
        response={'ticket':ticket,'stack':contract}
        self.stack=stack
        self.pitch=pitch
        self.signature=signature
        self.ticket=ticket
        self.plan=response
        self.signal=self.affine=self.output=None
        return response
    def verify(self,ticket):
        if self.ticket is None or self.ticket!=ticket:raise ValueError('规划已更新，请重新确认当前层组。')
    def scan(self,ticket):
        self.verify(ticket)
        if self.output is not None:return self.output
        signal,matrix=self.scanner.scan(self.stack,self.pitch)
        planned=self.plan['stack']
        if tuple(signal.shape)!=planned['matrixColumnsRowsSlices'] or not np.allclose(matrix,planned['voxelColumnRowLayerToScannerRAS']):
            raise RuntimeError('Image grid does not match prescription')
        subsample=signal[::2,::2,::2]
        upper=float(np.percentile(subsample,99.8))
        if not np.isfinite(upper) or upper<=0:raise ValueError('该视野缺少有效信号，请返回图谱扩大覆盖范围。')
        self.signal=signal
        self.affine=matrix
        out=np.empty((signal.shape[2],signal.shape[1],signal.shape[0]),dtype=np.uint8)
        for i in range(signal.shape[2]):
            out[i]=gray(signal[:,:,i].T,upper*1.02,low=.018*upper,gamma=.92)
        self.output=out.tobytes()
        return self.output
    def nifti(self,ticket):
        self.verify(ticket)
        if self.signal is None:raise ValueError('请先完成正式模拟扫描。')
        m=self.affine
        img=nib.Nifti1Image(self.signal,m)
        img.set_sform(m,code=1)
        img.set_qform(m,code=1)
        img.header.set_xyzt_units('mm')
        img.header['descrip']='Atlas MRI | T1 simulation | research and education only'
        return gzip.compress(img.to_bytes(),compresslevel=2,mtime=0)
