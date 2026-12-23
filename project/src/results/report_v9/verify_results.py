"""Reproduce the within-item/participant and landmark summaries in report sections 4.1–4.7.
Read-only, offline. Run with Python >=3.10, NumPy and assertions enabled.
"""
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np

BASE = Path(__file__).resolve().parents[1]
R = BASE / "report_v6"
H = BASE / "protocol_guides"
sys.path.insert(0, str(R))
import recompute as fov


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def aligned(records, key, arms):
    out = defaultdict(dict)
    for r in records:
        ID = r[key]
        assert r["arm"] not in out[ID]
        out[ID][r["arm"]] = r
    assert all(set(v) == set(arms) for v in out.values())
    return out


def semantics():
    q = rows(R / "questions.csv")
    assert len(q) == len(set(r["id"] for r in q)) == 40
    plan = {"axial", "sagittal"}
    labels = plan | {"clarify", "manual"}
    assert Counter(r["gold"] for r in q) == {k: 10 for k in labels}
    for key, expected in zip(("local", "agent", "sol"), [(26, 2, .6472), (30, 1, .7614), (36, 2, .8986)]):
        ok = sum(r[key] == r["gold"] for r in q)
        false_plan = sum(r["gold"] not in plan and r[key] in plan for r in q)
        f1 = [2 * sum(r[key] == r["gold"] == c for r in q) /
              sum(int(r[key] == c) + int(r["gold"] == c) for r in q) for c in labels]
        assert (ok, false_plan, round(float(np.mean(f1)), 4)) == expected
    diff = [r for r in q if r["agent"] != r["sol"]]
    assert len(diff) == 10 and all("clarify" in (r["agent"], r["sol"]) for r in diff)
    actions = Counter((r["gold"], r["agent"], r["sol"]) for r in diff)
    assert actions == {("axial", "clarify", "axial"): 3, ("sagittal", "clarify", "sagittal"): 2,
                       ("manual", "clarify", "manual"): 2, ("clarify", "clarify", "axial"): 1,
                       ("clarify", "clarify", "sagittal"): 1, ("clarify", "axial", "clarify"): 1}
    assert any("暂不安排扫描" in r["request"] and r["gold"] == r["agent"] == "clarify"
               and r["sol"] in plan for r in diff)
    print("4.1 Agent/Sol disagreements (reference, Agent, Sol)", dict(actions))


VERSIONS = ("V1", "V2", "V3")


def protocols():
    by_id = aligned(rows(H / "by_prompt.csv"), "id", VERSIONS)
    plan = [g for g in by_id.values() if g["V1"]["family"] != "stop"]
    assert len(by_id) == 60 and len(plan) == 48
    assert Counter(g["V1"]["group"] for g in plan).most_common()[0][1] == 2
    assert len(set(g["V1"]["group"] for g in plan)) == 24
    assert [sum(int(g[v]["correct"]) for g in plan) for v in VERSIONS] == [29, 43, 45]
    assert all(g[v]["correct"] == "1" for g in by_id.values() if g["V1"]["family"] == "stop" for v in VERSIONS)
    def wins(a, b):
        return [g for g in plan if g[a]["correct"] == "1" and g[b]["correct"] == "0"]
    improved = wins("V3", "V1")
    assert len(improved) == 16 and not wins("V1", "V3")
    same = [g for g in improved if g["V1"]["plane"] == g["V3"]["plane"]]
    assert len(same) == 15
    assert all(g["V1"]["plane_ok"] == "1" and g["V1"]["reason"] == "基线"
               and g["V1"]["basis"] != g["V3"]["basis"] for g in same)
    assert [g["V3"]["group"] for g in wins("V3", "V2")] == ["06", "06"] and not wins("V2", "V3")
    subjects = aligned(rows(H / "physical_subjects.csv"), "person", VERSIONS)
    angles = np.array([[float(g[v]["angle_deg"]) for v in VERSIONS] for g in subjects.values()])
    assert angles.shape == (18, 3) and np.all(angles[:, 0] > angles[:, 2])
    np.testing.assert_allclose(angles[:, 1], angles[:, 2], rtol=0, atol=1e-9)
    np.testing.assert_allclose(angles.mean(0).round(2), [17.50, 4.30, 4.30])
    print("4.2 Corrected with same plane and changed baseline: 15/16. V3 extra task vs V2: 06.")
    print("4.2 Paired T2 angle means (18 participants)", angles.mean(0).round(2))


def paired():
    people = defaultdict(dict)
    for r in rows(R / "paired.csv"):
        pid = (r["experiment"], r["person"])
        k = (r["measure"], r["method"])
        assert k not in people[pid]
        people[pid][k] = float(r["value"])
    def change(experiment, measure, method):
        return np.array([x[measure, method] - x[measure, "A"] for (exp, _), x in sorted(people.items())
                         if exp == experiment])
    corner = change("registration", "corner_rms_mm", "B")
    passes = change("registration", "pass", "B")
    at_max = np.array([np.isclose(x["pass", "A"], 100) for (e, _), x in sorted(people.items())
                       if e == "registration"])
    better = corner < -1e-9
    assert len(corner) == 58 and better.sum() == 53
    assert Counter(np.sign(passes[better].round(9))) == {1: 31, 0: 12, -1: 10}
    assert (better & at_max & np.isclose(passes, 0)).sum() == 8
    print("4.3 Corner RMS lower for 53 of 58. Of 53, pass rate up 31, tied 12 (8 at 100%), down 10.")
    band = change("planning", "band_rel_pct", "C")
    offset = change("planning", "symmetric_offset_mm", "C")
    assert len(band) == len(offset) == 10 and (band > 1e-9).sum() == 9 and (offset > 1e-9).all()
    tests = {(r["measure"], r["left"]): r for r in rows(R / "results.csv") if r["right"] == "A"}
    for k, v in [(("pass", "B"), passes), (("corner_rms_mm", "B"), corner),
                 (("band_rel_pct", "C"), band), (("symmetric_offset_mm", "C"), offset)]:
        np.testing.assert_allclose(v.mean(), float(tests[k]["difference"]), atol=1e-10)
    np.testing.assert_allclose([round(v.mean(), 2) for v in (corner, band, offset)], [-13.29, 2.91, 1.40])
    assert round(float(tests["pass", "B"]["p_holm"]), 3) == .077
    assert round(float(tests["band_rel_pct", "C"]["p_holm"]), 3) == .031
    assert float(tests["band_rel_pct", "C"]["p_all_source"]) > .05
    assert float(tests["symmetric_offset_mm", "C"]["p_all_source"]) < .05
    print("4.4 Target content increased for 9 of 10. Offset increased for all 10.")


def frames():
    relative = {r["cohort"]: r for r in rows(R / "relative.csv")}
    physical = {r["cohort"]: r for r in rows(R / "frames.csv")}
    points = {(r["cohort"], r["reference"]): r for r in rows(R / "relative_by_point.csv")}
    def components(x):
        mid = x.mean(axis=1, keepdims=True)
        sq = np.array([fov.manual(a)**2 for a in (x, mid, x-mid)])
        np.testing.assert_allclose(sq[0], sq[1] + sq[2], rtol=1e-11)
        return sq
    expected = {"NFBS": 95.0, "SNSX": 86.9, "IXI": 97.3}
    for name, n, k in fov.GROUPS:
        [(before, u, _), (after, v, _)], labels = fov.cohort(name)
        assert u.shape == v.shape == (n, k, 2)
        a, b = components(u), components(v)
        row = relative[name]
        for cols, vals in [(("original_pp", "demeaned_original_pp"), a),
                           (("agent_pp", "demeaned_agent_pp"), b)]:
            np.testing.assert_allclose([float(row[c])**2 for c in cols], vals[[0, 2]], rtol=1e-11)
        delta = a - b
        assert (delta > 0).all()
        share = 100 * delta[1] / delta[0]
        assert round(share, 1) == expected[name]
        print(f"4.5 {name} reduction in D² = {delta[0]:.5f}, centroid = {delta[1]:.5f}, "
              f"within-frame residual = {delta[2]:.5f}, centroid share = {share:.1f}%")
        # The millimetre comparison uses the brain mask centroid only for NFBS.
        if name == "NFBS":
            [(before, _, _), (after, _, _)], labels = fov.cohort(name, mask=True)
        mm = np.array([fov.manual(m) for m in (before, after)])
        np.testing.assert_allclose(mm, [float(physical[name][c]) for c in ("acquired_D_mm", "gui_D_mm")])
        assert mm[0] > mm[1] and float(physical[name]["p_holm"]) < .05
        per = np.array([[fov.manual(m[:, j:j+1]) for m in (before, after)] for j in range(len(labels))])
        if name != "NFBS":
            stored = [[float(points[name, label][col]) for col in ("original_mm", "agent_mm")] for label in labels]
            np.testing.assert_allclose(per, stored, rtol=1e-10)
        reduced = int((per[:, 0] > per[:, 1]).sum())
        assert reduced == len(labels) == {"NFBS": 1, "SNSX": 32, "IXI": 8}[name]
        print(f"4.6 {name} pooled D in mm {mm[0]:.2f} to {mm[1]:.2f}, decreased for {reduced}/{len(labels)} landmarks.")


def replay():
    papers = aligned(rows(H / "papers.csv"), "id", VERSIONS)
    assert len(papers) == 12
    windows = rows(H / "paper_windows.csv")
    for v in VERSIONS:
        assert [sum(int(g[v][k]) for g in papers.values()) for k in ("output", "correct_plane")] == [8, 5]
        req = papers["TU-EN"][v]
        assert req["plane"] == "axial" and req["basis"] == "acpc"
        win = sorted([r for r in windows if r["id"] == "TU-EN" and r["arm"] == v and r["same_plane"] == "1"],
                     key=lambda r: int(r["trial"]))
        assert [w["trial"] for w in win] == ["1", "2", "3"]
        assert all(w["window"] == "TU_axial" for w in win)
        assert [int(w["strict"]) for w in win] == [1, 0, 1]
        angles = np.array([float(w["angle_deg"]) for w in win])
        offsets = np.array([float(w["offset_mm"]) for w in win])
        np.testing.assert_allclose(angles.round(2), [4.72, 5.31, 1.57])
        np.testing.assert_allclose(offsets.round(2), [.82, 10.16, 1.29])
        assert angles[1] > 5 and offsets[1] > 3
    print("4.7 TU-EN, all three versions: orientation 3/3, window-centre match 2/3. Trial 2 missed both thresholds.")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O so that checks remain enabled.")
    semantics()
    protocols()
    paired()
    frames()
    replay()
    print("PASS. All seven descriptive analyses match the archived measurements.")
