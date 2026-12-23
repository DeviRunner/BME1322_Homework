"""Create offline indicator overlays for the 20 SNSX cases. Stored candidate outputs are read-only."""
from read_planes import *
from summarize_review import VIS,CCPLAN,tilt,bounds
from inspect_acpc import orth
from io import BytesIO
import base64,hashlib
from html.parser import HTMLParser

DEST=ROOT.parent/"Atlas-MRI-landmark-review.html"
DB=OUT/"work/visual-data.json"
ASSETS=OUT/"work/images"
ASSETS.mkdir(exist_ok=True,parents=True)

def encode(im):
    data=BytesIO()
    im.convert("L").save(data,format="PNG")
    return "data:image/png;base64,"+base64.b64encode(data.getvalue()).decode("ascii")

def rasters(s):
    file=ASSETS/(s+".json")
    if file.exists():return read_json(file)
    d={"sag":[encode(sagittal(s,50,-56,38,-23,8,x0)) for x0 in (-1.25,0,1.25)],
       "orth":[encode(orth(s,i//3,i%3,189,24)) for i in range(6)]}
    write_json(file,d)
    return d

def predicted(m):
    a=TEMP.transform(m)
    b=CCPLAN.transform(m)
    return {"ac":points(m,P),"cc":points(m,CC),
            "ac_center":[a.center,a.n],"cc_center":[b.center,b.n]}

def reference(s):
    if s=="MNI":
        return {"ac":SRC[:2],"cc":VIS[s],"fid":SRC[18:20],"models":{"atlas":predicted(np.eye(4))},**rasters(s)}
    obj=Case(s)
    x=points(np.linalg.inv(obj.ref),obj.xyz)
    view={"ac":x[:2],"cc":VIS[s],"fid":x[18:20],"models":{}}
    hand=unit(np.cross([1,0,0],VIS[s][0]-VIS[s][1]))
    for k,m in {**obj.matrices,"ref":obj.ref}.items():
        h=np.linalg.inv(obj.ref)@m
        p=predicted(h)
        metric=scores(obj,m)
        p["ac_angle"]=metric["angle_deg"] if k!="ref" else 0.
        p["ac_offset"]=metric["normal_offset_mm"]
        p["ac_deltas"]=[metric["AC_normal_mm"],metric["PC_normal_mm"]]
        p["cc_angle"]=angle(p["cc_center"][1],hand,True)
        p["cc_tilt"]=tilt(p["cc"])-tilt(VIS[s])
        p["cc_interval"]=sorted([tilt(p["cc"])-a for a in bounds(VIS[s])])
        if k!="ref":
            rec=next(t for t in read_rows(OUT/"callosal-audit.csv") if t["method"]==k and t["subject"]==s)
            assert abs(p["cc_angle"]-float(rec["estimated_normal_angle_deg"]))<1e-5
            assert abs(p["cc_tilt"]-float(rec["line_sagittal_error_deg"]))<1e-5
        view["models"][k]=p
    # Independently check that visualization voxel coordinates really are native scan coordinates.
    np.testing.assert_allclose(points(frame_for(s),x),obj.raw,atol=1e-5)
    for k,m in obj.matrices.items():
        for part,p0 in (("ac",P),("cc",CC)):
            p=view["models"][k][part]
            np.testing.assert_allclose(points(obj.ref,p),points(m,p0),atol=1.e-6)
    return {**view,**rasters(s)}

def pack():
    subjects=read_json(ER/"original.json")["participants"]
    data={s:reference(s) for s in ["MNI"]+subjects}
    write_json(DB,data)
    return data

def render():
    txt=(OUT/"review-template.html").read_text(encoding="utf8")
    from html import escape
    txt=txt.replace("__LICENSE__",escape((ATLAS/"LICENSE.txt").read_text(encoding="utf8")))
    data=read_json(DB)
    encoded=json.dumps(data,ensure_ascii=False,separators=(",",":"),allow_nan=False)
    assert len(data)==21 and txt.count("__AUDITDATA__")==1
    text=txt.replace("__AUDITDATA__",encoded)
    assert not any(w in text for w in ("undefined mm","nan mm","__AUDITDATA__","file:///","/Users/"))
    assert text.count("data:image/png;base64,")==21*9
    DEST.write_text(text,encoding="utf-8")
    print(DEST,DEST.stat().st_size)

if __name__=="__main__":
    if "--html-only" not in sys.argv:pack()
    if "--data-only" not in sys.argv:render()
