"""Reproduce the numerical audit, without modifying the frozen models, plans, or scores."""
from audit_core import *
from check_margins import anchors
from evaluate import save_rows
from fetch_data import digest
import base64,gzip,itertools
from scipy.spatial.transform import Rotation

VIS=anchors("landmark-review.csv")
CCPLAN=Stack.from_plan(read_json(ROOT/"plans/whole-callosal.json"))
assert abs((CC[0]-CC[1])@CCPLAN.n)<.0001

def tilt(pair):
    d=pair[0]-pair[1]
    return float(np.rad2deg(np.arctan2(-d[2],d[1])))

def bounds(pair,mm=1):
    # Rectangular sensitivity exercise, not a CI. Either end can move up or down.
    values=[]
    for a,b in itertools.product([-mm,mm],repeat=2):
        q=pair.copy();q[:,2]+=[a,b]
        values.append(tilt(q))
    return min(values),max(values)

def anchored(x):
    use=np.ones(32,dtype=bool)
    use[[0,1,18,19]]=False
    # Leave AC, PC, genu and splenium out of a global fit to the other 28 landmarks.
    p=SRC[use];q=x[use]
    a,b=p.mean(0),q.mean(0)
    u,_,vh=np.linalg.svd((p-a).T@(q-b))
    sign=np.sign(np.linalg.det(vh.T@u.T))
    R=vh.T@np.diag([1,1,sign])@u.T
    return require_rigid(homogeneous(R,b-R@a))

def midpoint_normal(x):
    # Assess dependence of AC-PC normal on the two corpus callosum labels.
    pairs=np.array([6,8,12,15,17,21,23,25,27,29,31])-1
    single=np.array([1,2,3,4,5,10,11,14])-1
    cloud=np.vstack([x[single],(x[pairs]+x[pairs+1])/2])
    lr=np.linalg.eigh(np.cov(cloud.T))[1][:,0]
    return unit(np.cross(lr,x[0]-x[1]))

def compare_cc(obj,m,label):
    common=np.linalg.inv(obj.ref)@m
    hand=VIS[obj.s]
    predicted=points(common,CC)
    t0=tilt(CC)
    t1=tilt(VIS["MNI"])
    t2=tilt(hand)
    t3=tilt(predicted)
    cp=CCPLAN.transform(common)
    normal=unit(np.cross([1,0,0],hand[0]-hand[1]))
    rng=bounds(hand)
    assert abs((t0-t1)+(t1-t2)+(t3-t0)-(t3-t2))<1e-9
    return {"subject":obj.s,"method":label,"read_deg":t2,"projected_pred_deg":t3,
        "line_sagittal_error_deg":t3-t2,"template_read_difference_deg":t0-t1,
        "anatomy_vs_mni_read_deg":t1-t2,"transport_vs_acpc_deg":t3-t0,
        "prior_no_transport_error_deg":t0-t2,
        "estimated_normal_angle_deg":angle(normal,cp.n,True),
        "genu_3d_distance_mm":np.linalg.norm(predicted[0]-hand[0]),"posterior_3d_distance_mm":np.linalg.norm(predicted[1]-hand[1]),
        "genu_lr_mm":predicted[0,0],"posterior_lr_mm":predicted[1,0],
        "person_span_mm":np.linalg.norm(hand[0]-hand[1]),
        "min_abs_projected_error_for_1mm_z_shift_deg":max(0,rng[0]-t3,t3-rng[1]),
        "max_abs_projected_error_for_1mm_z_shift_deg":max(abs(t3-rng[0]),abs(t3-rng[1])),
        "pred_fiducial_19_3d_mm":np.linalg.norm(points(m,SRC[18])-obj.xyz[18]),
        "pred_fiducial_20_3d_mm":np.linalg.norm(points(m,SRC[19])-obj.xyz[19])}

def check_source():
    d=read_json(EX/"frozen.json")
    for f,h in d["source"].items():assert digest(ROOT/f)==h
    assert digest(ATLAS/"afids.fcsv")==d["reference_anchors"]
    assert digest(ATLAS/"T1w.nii.gz")==d["atlas"]
    assert digest(ROOT/"models/control_mean.nii.gz")==d["model"]
    # Decode the GUI display array and check the actual voxel indexing and intensities.
    js=(ROOT.parent/"atlas-agent/atlas-data.js").read_text(encoding="utf-8")
    gui=json.loads(js.split("globalThis.ATLAS_DATA = ",1)[1].strip().rstrip(";"))
    data=np.frombuffer(gzip.decompress(base64.b64decode(gui["volumes"]["t1"])),dtype="uint8").reshape(gui["shape"],order="F")
    atlas=nib.load(ATLAS/"T1w.nii.gz")
    np.testing.assert_array_equal(atlas.affine,homogeneous(translation=gui["origin"]))
    expected=np.rint(np.clip((np.asarray(atlas.dataobj,dtype="float32")-1600)*(255/(9050-1600)),0,255)).astype("uint8")
    mismatch=int(np.count_nonzero(data!=expected))
    assert not mismatch
    out={"n_voxels_checked":int(expected.size),"gui_t1_different_voxels":mismatch,
         "grid_origin":gui["origin"],"atlas_shape":gui["shape"],"space":gui["space"],
         "ap_full_acpc":SRC[:2],"ap_projected_acpc":P,"sagittal_pitch_change_deg":tilt(P)-tilt(SRC[:2]),
         "vector_3d_change_deg":angle(P[0]-P[1],SRC[0]-SRC[1]),
         "plan_acpc_deg":tilt(P),"plan_callosal_deg":tilt(CC),"afids19_20_pitch_deg":tilt(SRC[18:20]),
         "mni_cc_visual_deg":tilt(VIS["MNI"]),"mni_cc_visual_z1_sensitivity":bounds(VIS["MNI"]),
         "gui_cc_vs_afid19_mm_in_plane":np.linalg.norm((SRC[18]-CC[0])[1:]),
         "gui_cc_vs_afid20_mm_in_plane":np.linalg.norm((SRC[19]-CC[1])[1:]),
         "plan_acpc_len_mm":np.linalg.norm(P[0]-P[1]),"plan_cc_span_mm":np.linalg.norm(CC[0]-CC[1]),
         "reference_slice_offset_mm":float((TEMP.center-P.mean(0))@TEMP.n)}
    for k in ("acpc","callosal"):
        p=read_json(ROOT/f"plans/whole-{k}.json")
        assert abs(p["tiltMagnitudeDegrees"]-out[f"plan_{k}_deg"])<1.e-4
    for r in read_rows(OUT/"template-controls.csv"):
        if r["subject_pose"]=="sub-C032" and r["method"]=="C" and r["trial"]=="1":
            out["matched_C032"]={k:float(r[k]) for k in ["angle_deg","normal_offset_mm","center_mm"]}
    return out

def spread(rows,cols):
    a={}
    for k in cols:
        vals=np.asarray([r[k] for r in rows],float)
        a[k]={"median":np.median(vals),"median_abs":np.median(np.abs(vals)),"max_abs":np.max(np.abs(vals)),
              "range":[float(np.min(vals)),float(np.max(vals))]}
    return a

def execute():
    info={"source":check_source()}
    ac=[];cc=[];cross=[];rep=[]
    for c in ["original","external"]:
        roster=read_json(ER/(c+".json"))["participants"]
        tab={(r["subject"],r["method"]):r for r in read_rows(ER/(c+".csv"))}
        for s in roster:
            obj=Case(s)
            assert abs(np.linalg.norm(obj.mid-obj.xyz[0])-np.linalg.norm(obj.mid-obj.xyz[1]))<1e-7
            d=angle(midpoint_normal(obj.xyz),obj.plan.n,True)
            if c=="original":assert s in VIS
            methods={"A":obj.matrices.get("A"),"B":obj.matrices.get("B"),"C":obj.matrices.get("C"),"fit28":anchored(obj.xyz)}
            for k,m in methods.items():
                if m is None:continue
                row={"cohort":c,"subject":s,"method":k,**scores(obj,m),"change_omitting_19_20_deg":d}
                if k in ["A","C"]:
                    old=tab[s,k]
                    for key in ["angle_deg","normal_offset_mm","center_mm","ac_tre","pc_tre"]:
                        col=key[:2].upper()+"_raw_fiducial_tre_mm" if key.endswith("tre") else key
                        assert abs(row[col]-float(old[key]))<1.e-5,(k,s,key)
                    assert row["joint_pass"]==(old["joint_pass"]=="True")
                ac.append(row)
                if c=="original" and k!="fit28":
                    cc.append(compare_cc(obj,m,k))
            if c=="original":
                a0=Case(s,0)
                for run in (0,1,2):
                    a=Case(s,run) if run!=1 else obj
                    for k in ("A","B","C"):
                        T=a.matrices[k]
                        restored=TEMP.transform(np.linalg.inv(a.motion)@T)
                        base=TEMP.transform(np.linalg.inv(a0.motion)@a0.matrices[k])
                        rh=compare(restored,base)
                        rep.append({"subject":s,"trial":run,"method":k,**scores(a,T),
                           "angle_change_from_still_deg":rh["angle_deg"],"center_change_from_still_mm":rh["center_mm"]})
    info["controls"]=read_json(OUT/"template-controls.json")
    for c in ("original","external"):
        info[c]={}
        for k in ("A","B","C","fit28"):
            these=[r for r in ac if r["method"]==k and r["cohort"]==c]
            if not these:continue
            values={"n":len(these),"passed":sum(x["joint_pass"] for x in these),
              "acpc":spread(these,["angle_deg","pitch_deg","roll_deg","AC_error_mm","PC_error_mm","AC_normal_mm","PC_normal_mm",
                                "change_omitting_19_20_deg","acpc_length_mm","delta_length_mm","normal_offset_mm"])}
            if c=="original" and k!="fit28":
                tmp=[r for r in cc if r["method"]==k]
                values["callosal"]=spread(tmp,["read_deg","line_sagittal_error_deg","prior_no_transport_error_deg",
                    "transport_vs_acpc_deg","estimated_normal_angle_deg","person_span_mm","posterior_3d_distance_mm","genu_3d_distance_mm"])
                values["pose_repeatability"]=spread([r for r in rep if r["method"]==k and r["trial"]==1],["angle_change_from_still_deg","center_change_from_still_mm"])
            info[c][k]=values
    assert len(rep)==180 and len(cc)==60 and len(ac)==198
    save_rows(OUT/"acpc-audit.csv",ac)
    save_rows(OUT/"callosal-audit.csv",cc)
    save_rows(OUT/"pose-comparison.csv",rep)
    write_json(OUT/"evidence.json",info)
    print("Outputs",len(ac),len(cc),len(rep),"GUI voxels differ",info["source"]["gui_t1_different_voxels"])
    for table,cols in [(ac,["angle_deg","pitch_deg","roll_deg","AC_normal_mm","PC_normal_mm","acpc_length_mm"]),
                       (cc,["read_deg","projected_pred_deg","line_sagittal_error_deg","prior_no_transport_error_deg",
                                "transport_vs_acpc_deg","estimated_normal_angle_deg","posterior_3d_distance_mm","genu_3d_distance_mm"])]:
        print(cols)
        for r in table:
            if r["subject"] in ["sub-C032","sub-C034","sub-C018"] and r["method"] in ["C","fit28"]:
                print(r["subject"],r["method"],np.round([r[k] for k in cols],3))

if __name__=="__main__":execute()
