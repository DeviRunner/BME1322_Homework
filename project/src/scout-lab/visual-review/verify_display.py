"""Cross-check every displayed overlay and PNG in the delivered offline document."""
from audit_core import *
from summarize_review import VIS,tilt,bounds
from PIL import Image
from io import BytesIO
import re,base64

html=(ROOT.parent/"Atlas-MRI-landmark-review.html").read_text(encoding="utf8")
items=json.loads(html.split('<script type="application/json" id="reviewData">')[1].split("</script>")[0])
assert len(items)==21 and "__LICENSE__" not in html and "__AUDITDATA__" not in html
n=0
for s,item in items.items():
    for name,shape in [("sag",(849,489)),("orth",(189,189))]:
        for src in item[name]:
            buf=BytesIO(base64.b64decode(src.split(",",1)[1],validate=True))
            x=Image.open(buf)
            assert x.size==shape and x.mode=="L"
            x.verify()
            n+=1
assert n==189
a={(r["subject"],r["method"]):r for r in read_rows(OUT/"acpc-audit.csv")}
c={(r["subject"],r["method"]):r for r in read_rows(OUT/"callosal-audit.csv")}
assert len(c)==60
tested=0
for s in read_json(ER/"original.json")["participants"]:
    record=items[s]
    for key,d in record["models"].items():
        for b,span in [("cc",CC),("ac",P)]:
            q=array(d[b])
            assert abs(np.linalg.norm(q[0]-q[1])-np.linalg.norm(span[0]-span[1]))<1e-6
            assert np.max(abs(q[:,1]))<50 and np.max(abs(q[:,2]))<23
        if key=="ref":
            assert d["ac_angle"]<1e-6 and d["ac_offset"]<1e-6
            continue
        p=a[s,key];r=c[s,key]
        for k,col in (("ac_angle","angle_deg"),("ac_offset","normal_offset_mm")):
            assert abs(d[k]-float(p[col]))<1e-5
        assert abs(d["cc_tilt"]-float(r["line_sagittal_error_deg"]))<1e-5
        for i,col in enumerate(("AC_normal_mm","PC_normal_mm")):
            assert abs(d["ac_deltas"][i]-float(p[col]))<1e-5
        y=tilt(array(d["cc"]))-tilt(array(record["cc"]))
        assert abs(y-d["cc_tilt"])<1e-6
        tested+=1
assert tested==60
assert len(read_rows(OUT/"template-controls.csv"))==126
assert len(read_rows(OUT/"pose-comparison.csv"))==180
print("Verified",tested,"model-case pairs, 20 anatomy controls,",n,"embedded images and rigid baselines")

