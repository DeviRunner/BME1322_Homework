"""Manual checks in a separate evaluation-only module. Not an inference dependency."""
import csv
import io
import numpy as np
from geometry import (ATLAS, DATA, RAS_TO_LPS, array, points, homogeneous,
                      unit, angle, relative_rotation, require_rigid)


def landmarks(path):
    lines=path.read_text(encoding="utf-8-sig").splitlines()
    system=next(x.split("=")[1].strip().upper() for x in lines if "CoordinateSystem" in x)
    if system not in {"0","1","RAS","LPS"}:
        raise ValueError("Unrecognized fiducial coordinate system")
    lines=[x for x in lines if x.strip() and not x.startswith("#")]
    rows=list(csv.reader(lines))
    table={int(row[11]):array(row[1:4]) for row in rows}
    if len(table)!=32 or set(table)!=set(range(1,33)):
        raise ValueError("Expected the 32 AFIDs")
    x=np.stack([table[i] for i in range(1,33)])
    return x@RAS_TO_LPS if system in {"LPS","1"} else x


def frame(ac,pc,lr):
    """Right, anterior, superior. AC-PC and the fitted sagittal plane define the frame."""
    ap=unit(array(ac)-array(pc))
    superior=unit(np.cross(lr,ap))
    return np.column_stack([unit(np.cross(ap,superior)),ap,superior])


def acpc_transform(coords):
    # AFIDs labeled right and left are consecutive (right first).
    pairs=np.array([6,8,12,15,17,21,23,25,27,29,31])-1
    single=np.array([1,2,3,4,5,10,11,14,19,20])-1
    mid=np.vstack([coords[single],(coords[pairs]+coords[pairs+1])/2])
    _,_,vh=np.linalg.svd(mid-mid.mean(axis=0),full_matrices=False)
    lr=vh[-1]
    if lr@(coords[pairs]-coords[pairs+1]).mean(axis=0)<0:
        lr=-lr
    atlas=landmarks(ATLAS/"afids.fcsv")
    template_pair=atlas[:2].copy()
    template_pair[:,0]=0   # exactly the projected baseline of the original GUI
    target=frame(coords[0],coords[1],lr)
    source=frame(template_pair[0],template_pair[1],array([1,0,0]))
    R=target@source.T
    return require_rigid(homogeneous(R,coords[:2].mean(axis=0)-R@template_pair.mean(axis=0)))


def manual(subject,scanner_from_native):
    ref=landmarks(DATA/"ds004470"/(subject+"_afids.fcsv"))
    actual=points(scanner_from_native,ref)
    return actual,acpc_transform(actual)


def metrics(m,actual,ref):
    atlas=landmarks(ATLAS/"afids.fcsv")
    errors=np.linalg.norm(points(m,atlas)-actual,axis=1)
    anchor=atlas[:2].mean(axis=0)
    anchor[0]=0.
    rotation=frame([0,*atlas[0,1:]],[0,*atlas[1,1:]],array([1.,0.,0.]))
    n=m[:3,:3]@rotation[:,2]
    resid=np.abs((actual[:2]-points(m,anchor))@n)
    return {"ac_deg":angle(m[:3,:3]@rotation[:,1],actual[0]-actual[1]),
            "rotation_deg":relative_rotation(m,ref),
            "acpc_mid_mm":float(np.linalg.norm(points(m,anchor)-actual[:2].mean(axis=0))),
            "anchor_plane_mae_mm":float(resid.mean()),
            "ac_tre":float(errors[0]),"pc_tre":float(errors[1]),
            "tre32_med":float(np.median(errors)),"tre32_mean":float(np.mean(errors))}

