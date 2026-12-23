"""Bounded anatomical relations. Only the *anchors* have masks.

RAS+, mm. Priors are constructed from the teaching atlas and its AC/PC
baseline. No point file, native image, subject ID, or network is needed.
Run python -m scan_agent.indirect to refresh the browser catalogue.
"""
from dataclasses import replace
from functools import lru_cache
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter1d

from geometry import Stack, array, points, require_rigid
from targeting import regions

HERE = Path(__file__).resolve().parent
MASKS = json.loads((HERE / "masks.json").read_text(encoding="utf8"))
# Same two projected endpoints as atlas-agent/planner.js. No target fiducial.
AC, PC = array([[0, 2.5665, -5.31275], [0, -25.46675, -2.261]])
VERSION = "relations-1"


def recipe(name, english, aliases, plane, anchors, span, relation):
    return dict(name=name, english=english, aliases=[name, english, *aliases],
                plane=plane, anchors=anchors, spanRAS=span, relation=relation)


# Span is a context window in mm, NOT organ dimensions or a prediction interval.
RECIPES = {
    "pineal": recipe("松果体", "Pineal gland", ["松果腺", "松果體", "松果体区", "pineal region", "pineal"],
        "sagittal", ["thalamus"], [18, 24, 20],
        "以双侧丘脑内缘确定中线，在后连合与丘脑后缘之间、后连合上方估计中心。"),
    "thirdVentricle": recipe("第三脑室", "Third ventricle",
        ["第三腦室", "第3脑室", "三脑室", "3rd ventricle", "third ventricular cavity"],
        "coronal", ["thalamus"], [16, 36, 28],
        "在双侧丘脑相对的内缘之间取中线，用前后连合确定前后范围和高度。"),
    "hypothalamus": recipe("下丘脑", "Hypothalamus",
        ["下視丘", "下视丘", "下丘腦", "hypothalamic region", "hypothalamic"],
        "coronal", ["thalamus"], [30, 26, 24],
        "沿双侧丘脑之间的中线，在前连合后下方估计下丘脑区，覆盖两侧。"),
    "pons": recipe("脑桥", "Pons", ["桥脑", "腦橋", "橋腦", "pontine region"],
        "sagittal", ["brainstem"], [44, 40, 36],
        "从脑干正中轮廓找到腹侧隆起最明显的一段，在其前后缘间取中心。"),
    "fourthVentricle": recipe("第四脑室", "Fourth ventricle",
        ["第四腦室", "第4脑室", "四脑室", "4th ventricle", "fourth ventricular cavity"],
        "sagittal", ["brainstem", "cerebellum"], [28, 28, 32],
        "在脑桥水平，寻找脑干后缘与小脑前缘之间较宽的中线间隙。"),
    "pmj": recipe("中脑脑桥交界", "Pontomesencephalic junction",
        ["中脑与脑桥交界", "中脑和脑桥交界", "脑桥中脑交界", "脑桥与中脑交界",
         "桥脑中脑交界", "中脑桥脑交界", "桥中脑交界", "pontomesencephalic sulcus",
         "midbrain-pons junction", "pontomesencephalic junction", "PMJ"],
        "sagittal", ["brainstem"], [18, 22, 22],
        "沿脑干腹侧正中轮廓，取脑桥隆起上缘转入中脑的位置。")
}


@lru_cache(None)
def parts(key):
    mask = MASKS[key]
    side = "both" if "both" in mask["labels"] else "none"
    return regions._coords(mask["source"], tuple(mask["labels"][side]), side)


def contour(key):
    """Median anterior and posterior edges of the central 7 sagittal sections."""
    g = np.vstack(parts(key))
    g = g[np.abs(g[:, 0]) <= 3]
    lo, hi = int(g[:, 2].min()), int(g[:, 2].max())
    edges = {}
    for z in range(lo, hi + 1):
        section = g[g[:, 2] == z]
        rows = [section[section[:, 0] == x, 1] for x in np.unique(section[:, 0])]
        if len(rows) >= 3:
            edges[z] = np.median([[v.min(), v.max()] for v in rows], axis=0)
    return edges


@lru_cache(None)
def stem_points():
    stem = contour("brainstem")
    z = np.array(sorted(stem))
    back, front = np.stack([stem[k] for k in z]).T
    # The broad pontine bulge separates midbrain and upper medulla. Work
    # relative to that bulge, without assigning an absolute slice number.
    front = gaussian_filter1d(front, 1.4)
    crest = int(np.argmax(front))
    band = np.where(front >= front[crest] - 1.5)[0]
    j = int(np.median(band))
    pons = [0, (front[j] + back[j]) / 2, z[j]]
    # Superior flank of the bulge, at steepest recession of the ventral edge.
    k = j + int(np.argmin(np.gradient(front, z)[j:]))
    junction = [0, front[k], z[k]]
    cb = contour("cerebellum")
    gap = [(t, stem[t][0], cb[t][1]) for t in z
           if abs(t - z[j]) <= (z.max() - z.min()) / 5 and t in cb and stem[t][0] > cb[t][1]]
    a = array(gap)
    w = (a[:, 1] - a[:, 2]) ** 2
    fourth = [0, np.average(a[:, 1:].mean(1), weights=w), np.average(a[:, 0], weights=w)]
    return dict(pons=pons, pmj=junction, fourthVentricle=fourth)


@lru_cache(None)
def prior(key):
    if key not in RECIPES:
        raise ValueError("没有可用的间接定位规则。")
    if key in ("pineal", "thirdVentricle", "hypothalamus"):
        left, right = parts("thalamus")
        # Medial envelopes, rather than a centroid of the visible side.
        x = (left[:, 0].max() + right[:, 0].min()) / 2
        posterior = (left[:, 1].min() + right[:, 1].min()) / 2
        height = (left[:, 2].mean() + right[:, 2].mean()) / 2
        if key == "pineal":
            pt = [x, (PC[1] + posterior) / 2, (PC[2] + height) / 2]
        elif key == "thirdVentricle":
            pt = [x, (AC[1] + PC[1]) / 2, (height + (AC[2] + PC[2]) / 2) / 2]
        else:
            pt = [x, AC[1] + (PC[1] - AC[1]) / 3, AC[2] - (height - AC[2]) / 2]
    else:
        pt = stem_points()[key]
    result = array(pt)
    result.setflags(write=False)
    return result


def catalogue():
    return {key: dict(**r, key=key, version=VERSION, source="indirect", ids={"all": []},
                      anchorNames=[("双侧" if k == "thalamus" else "") + MASKS[k]["name"] for k in r["anchors"]],
                      paired=False, pointRAS=prior(key).round(6).tolist())
            for key, r in RECIPES.items()}


def script():
    return ('"use strict";\n// Generated by python -m scan_agent.indirect\n'
            'globalThis.IndirectData = ' + json.dumps(catalogue(), ensure_ascii=False, indent=2) + ';\n')


def nearest(stack, q):
    d = (q - stack.center) @ stack.n / stack.thickness
    return int(np.clip(np.floor(d + (stack.count-1)/2 + .5), 0, stack.count-1)) + 1


def check_contract(p, stack):
    target = p["target"]
    key = target["key"]
    r = RECIPES[key]
    q = prior(key)
    if (target != dict(key=key, name=r['name'], side='none', source='indirect', labels=[], hasMask=False)
            or p.get("relationVersion") != VERSION or p["basis"] not in ("acpc", "midline", "callosal", "stem")
            or not np.allclose(array(p["estimatedPointRAS"]), q, atol=1.e-5, rtol=0)
            or np.shape(p["estimatedPointRAS"]) != (3,)
            or p.get("anchorKeys") != r["anchors"] or stack.preview != nearest(stack, q)):
        raise ValueError("间接定位的参照、位置或推荐层与本地图谱不符。")
    axes = np.stack([stack.u, stack.v, stack.n])
    if p["scope"] == "target":
        margin = float(p['inPlaneMargin'])
        span = np.abs(axes) @ array(r["spanRAS"])
        fov = np.maximum(64., np.ceil((span[:2] + margin*2 - 1.e-4)/4)*4)
        count = int(np.ceil((span[2] - 1.e-4) / stack.thickness)) | 1
        if (not 0 <= margin <= 40 or not np.allclose(stack.center, q, atol=1.e-5, rtol=0)
                or not np.array_equal(stack.fov, fov) or stack.count != count):
            raise ValueError("间接定位的观察窗不符合规则。")
    elif np.any(abs(axes @ (q-stack.center)) > np.r_[stack.fov, stack.count*stack.thickness]/2):
        raise ValueError("全脑视野没有覆盖估计位置。")


def combine(matches):
    """Each part votes once. Missing evidence stays at zero, never mirrored."""
    good = [m["delta"] for m in matches if not m["flags"]]
    if not good:
        return np.zeros(3), "insufficient"
    if any(np.linalg.norm(a-b) > 4 for a in good for b in good):
        return np.zeros(3), "disagreement"
    shift = np.sum(good, axis=0) / len(matches)
    if np.linalg.norm(shift) > 4:
        return np.zeros(3), "displacement_limit"
    return shift, ("complete" if len(good) == len(matches) else "partial")


def locate(M, p, scouts):
    """Frozen B projection + a single common displacement from accepted anchor matches.

    Translation-equivariant relations carry the unobservable AC/PC frame along
    with the local structures. No target intensities or shape label are supplied.
    """
    M = require_rigid(M)
    if not isinstance(scouts, dict) or set(scouts) != {"images", "pixel_to_scanner"}:
        raise ValueError("间接定位只接受三张定位像及其几何信息。")
    key = p["target"]["key"]
    stack = Stack.from_plan(p)
    check_contract(p, stack)
    xyz, signal, plane, strict = regions.pixels(M, p, scouts)
    matches = []
    for anchor in RECIPES[key]["anchors"]:
        groups = parts(anchor)
        for i, g in enumerate(groups):
            result = regions.lookup(g, xyz, signal, plane, strict)
            matches.append(dict(anchor=anchor, side=("left", "right")[i] if len(groups)==2 else "none",
                                views=result["observed_planes"], flags=result["flags"],
                                deltaAtlasMM=result["delta"], delta=result["delta"]))
    shift, status = combine(matches)
    for match in matches:
        del match["delta"]
    q = prior(key) + shift
    if p["scope"] == "target":
        stack = replace(stack, center=q)
    stack = replace(stack, preview=nearest(stack, q)).transform(M)
    evidence = dict(method="indirect", version=VERSION, rule=key, hasTargetMask=False,
                    anchors=matches, status=status, applied=status in ("complete", "partial"),
                    estimatedPointRAS=points(M, q), priorPointRAS=points(M, prior(key)),
                    shiftMM=float(np.linalg.norm(shift)), relation=RECIPES[key]["relation"])
    return stack, evidence


if __name__ == "__main__":
    (HERE / "web" / "indirect-data.js").write_text(script(), encoding="utf8", newline="\n")
    for k in RECIPES:
        print(k, prior(k).round(2))
