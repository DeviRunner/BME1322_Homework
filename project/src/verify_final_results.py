"""Recompute the report's plotted comparisons from the supplied derived scores.

Run without arguments to check results.csv. Use --write only to regenerate that
file after the independent comparison with figures/comparisons.csv passes.
"""
import argparse
import csv
from itertools import combinations, product
from pathlib import Path

import numpy as np
from scipy.stats import ttest_rel

ROOT = Path(__file__).resolve().parents[1] / "results"
COHORTS = (("NFBS", 125, 8), ("SNSX", 20, 32), ("IXI", 40, 8))
ARMS = ("V1", "V2", "V3")


def read(name):
    with (ROOT / name).open(encoding="utf-8-sig", newline="") as fp:
        return list(csv.DictReader(fp))


def data(name):
    return read("evidence/" + name + ".csv")


def check(condition, message):
    if not condition:
        raise ValueError(message)


def close(x, y):
    np.testing.assert_allclose(float(x), float(y), rtol=1e-9, atol=1e-14, equal_nan=False)


def holm(pvalues):
    p = np.array(pvalues, float)
    check(np.all((p >= 0) & (p <= 1)), "Invalid p value")
    order = np.argsort(p)
    out = np.empty_like(p)
    out[order] = np.minimum(1, np.maximum.accumulate(p[order] * np.arange(len(p), 0, -1)))
    return out


def f1(gold, pred):
    scores = []
    for label in ("axial", "sagittal", "clarify", "manual"):
        truth, guess = gold == label, pred == label
        scores.append(2 * (truth & guess).sum(-1) / (truth.sum() + guess.sum(-1)))
    return np.mean(scores, axis=0)


def language():
    rows = data("questions")
    gold, *preds = [np.array([r[k] for r in rows]) for k in ("gold", "local", "agent", "sol")]
    check(len(set(r["question"] for r in rows)) == len(rows) == 40, "Expected 40 questions")
    check(sorted(np.unique(gold, return_counts=True)[1]) == [10] * 4, "Unbalanced labels")
    out = {}
    for (i, x), (j, y) in combinations(zip(("本地", "Agent", "Sol"), preds), 2):
        a, b = f1(gold, x), f1(gold, y)
        # Only differing predictions contribute to the exact swap distribution.
        diff = x != y
        check(diff.sum() <= 16, "Unexpected number of prediction changes")
        swaps = np.zeros((1 << int(diff.sum()), len(rows)), bool)
        swaps[:, diff] = np.array(list(product((False, True), repeat=int(diff.sum()))))
        delta = f1(gold, np.where(swaps, y, x)) - f1(gold, np.where(swaps, x, y))
        p = np.mean(np.abs(delta) >= abs(a - b) - 1e-12)
        out["2", i, j] = (a, b, 40, p)
    # Four historical contrasts are available as p values only.
    other = data("other_f1_p")
    check(len(other) == 4, "Expected four more members of the F1 family")
    adjusted = holm([v[3] for v in out.values()] + [float(r["p"]) for r in other])
    return {k: (*v, p) for (k, v), p in zip(out.items(), adjusted)}


def exact_flips(d):
    values = np.zeros(1)
    for v in d[d != 0]:
        values = np.concatenate([values + v, values - v])
    return np.mean(np.abs(values) >= abs(d.sum()) - 1e-11)


def protocols():
    tasks = data("tasks")
    groups = sorted({r["group"] for r in tasks})
    hits = {(r["group"], r["arm"], r["lang"]): int(r["correct"]) for r in tasks}
    check(len(groups) == 24 and len(hits) == len(tasks) == 144, "Incomplete bilingual tasks")
    # Each language pair is one unit, with a score of 0, 50 or 100 percent.
    values = {m: np.array([50 * (hits[g, m, "en"] + hits[g, m, "zh"]) for g in groups])
              for m in ARMS}
    raw = {(i, j): exact_flips(values[i] - values[j]) for i, j in combinations(ARMS, 2)}
    out = {("3A", i, j): (values[i].mean(), values[j].mean(), 24, raw[i, j], adj)
           for (i, j), adj in zip(raw, holm(list(raw.values()))) if i == "V1"}

    rows = data("angles")
    people = sorted({r["person"] for r in rows})
    by_id = {(r["person"], r["arm"]): r for r in rows}
    check(len(people) == 18 and len(by_id) == len(rows) == 54, "Incomplete angle data")
    columns = ("angle_deg", "pca_deg", "offset_mm", "coverage_pct")
    a, b, c = [np.array([[by_id[j, m][k] for j in people] for k in columns], float) for m in ARMS]
    np.testing.assert_array_equal(b, c)
    raw = [exact_flips(d) for d in a - b]
    for j in ("V2", "V3"):
        out["3B", "V1", j] = (a[0].mean(), b[0].mean(), 18, raw[0], holm(raw)[0])
    return out


def paired():
    rows = data("paired")
    extended = data("sensitivity")
    check(len(extended) == 344, "Incomplete sensitivity family")
    sensitivity = holm([r["p_raw"] for r in extended])
    for p, r in zip(sensitivity, extended):
        close(p, r["p_holm_all"])
    series = {"4A": "reg_repeat/all/corner_rms_mm", "4B": "reg/all/pass",
              "5A": "plan/UNC/band_rel_pct", "5B": "stability/poses/symmetric_offset_mm"}
    out, extra = {}, {}
    for panel, name in series.items():
        sub = [r for r in rows if r["measure"] == name.split("/")[-1]]
        scores = {(r["person"], r["method"]): float(r["value"]) for r in sub}
        people = sorted({r["person"] for r in sub})
        methods = "AB" if panel == "4B" else "ABC"
        n = 58 if panel.startswith("4") else 10
        check(len(people) == n and len(scores) == len(sub) == n * len(methods), name)
        for i, j in combinations(methods, 2):
            x, y = [np.array([scores[k, m] for k in people]) for m in (i, j)]
            p = ttest_rel(x, y).pvalue
            r, = [v for v in extended if (v["series"], v["first"], v["second"]) == (name, j, i)]
            close(p, r["p_raw"])
            close(n, r["people"])
            out[panel, i, j] = (x.mean(), y.mean(), n, p)
            extra[panel, i, j] = float(r["p_holm_all"])
    check(len(out) == 10, "Incorrect primary family")
    adjusted = holm([v[3] for v in out.values()])
    plotted = {k: (*v, p) for (k, v), p in zip(out.items(), adjusted)
               if k[0] != "5A" or k[1:] == ("A", "C")}
    return plotted, extra


def distance(x):
    # RMS over all unordered subject pairs and corresponding landmarks.
    return np.sqrt(2 * x.var(axis=0, ddof=1).sum() / x.shape[1])


def swap_p(x, y, seed):
    n, k, _ = x.shape
    # D(y)^2 - D(x)^2 is linear in the subject-wise exchange signs.
    weights = ((x + y - (x + y).mean(axis=0)) * (y - x)).sum(axis=(1, 2)) * 2 / (k * (n - 1))
    observed = distance(y) ** 2 - distance(x) ** 2
    close(weights.sum(), observed)
    cutoff = abs(observed) - max(1e-11, abs(observed) * 1e-10)
    if n <= 20:
        totals = np.zeros(1)
        for w in weights:
            totals = np.concatenate([totals + w, totals - w])
        return np.mean(np.abs(totals) >= cutoff)
    gen = np.random.default_rng(seed)
    count = 0
    for _ in range(100):
        signs = 2 * gen.integers(0, 2, size=(2000, n), dtype=np.int8) - 1
        count += np.count_nonzero(np.abs(signs @ weights) >= cutoff)
    return (count + 1) / 200001


def positions():
    pts, grids = data("points"), data("grids")
    out = {}
    for idx, (name, n, k) in enumerate(COHORTS):
        samples = [r for r in pts if r["cohort"] == name]
        subjects = sorted({r["person"] for r in samples})
        points = {(r["person"], int(r["point"])): r for r in samples}
        ids = sorted({j for i, j in points if name != "NFBS" or j != 1})
        check(len(subjects) == n and len(ids) == k and len(points) == len(samples), name)
        wh = {(r["person"], r["method"]): (r["width_mm"], r["height_mm"])
              for r in grids if r["cohort"] == name}
        planes, centroids = [], []
        for method in ("acquired", "gui"):
            def coords(j):
                return [[points[s, j][method + "_" + axis + "_mm"] for axis in "xy"] for s in subjects]
            xy = np.array([coords(j) for j in ids], float).transpose(1, 0, 2)
            size = np.array([wh[s, method] for s in subjects], float)
            check((size > 0).all() and (method != "gui" or (size == 220).all()), name)
            planes.append(50 + xy * [100, -100] / size[:, None, :])
            if name == "NFBS":
                centroids.append(distance(np.array(coords(1), float)[:, None, :]))
        if name == "NFBS":
            nfbs = centroids
        for panel, base in (("6A", 91320), ("6B", 81320)):
            x, y = planes
            if panel == "6B":
                x = x - x.mean(1, keepdims=True)
                y = y - y.mean(1, keepdims=True)
            p = swap_p(x, y, base + idx)
            out[panel, name + " 原始实采", name + " Agent"] = (distance(x), distance(y), n, p)
    for panel in ("6A", "6B"):
        keys = [k for k in out if k[0] == panel]
        for k, p in zip(keys, holm([out[k][3] for k in keys])):
            out[k] = (*out[k], p)
    return out, nfbs

META = {
    "2": ("四类中文请求", "F1", "questions other_f1_p"),
    "3A": ("双语规划任务", "%", "tasks"),
    "3B": ("Chu", "deg", "angles"),
    "4A": ("IXI+Leipzig", "mm", "paired sensitivity"),
    "4B": ("IXI+Leipzig", "%", "paired sensitivity"),
    "5A": ("UNC", "%", "paired sensitivity"),
    "5B": ("UNC", "mm", "paired sensitivity"),
    "6A": ("", "%FOV", "points grids"),
    "6B": ("", "%FOV", "points grids"),
}


def files(names):
    return "|".join("evidence/" + f + ".csv" for f in names.split())


def comparisons():
    ab, sensitivity = paired()
    locations, nfbs = positions()
    scores = {**language(), **protocols(), **ab, **locations}
    table = read("figures/comparisons.csv")
    check(len(scores) == len(table) == 21, "Expected 21 comparisons")
    rows = []
    for item in table:
        panel = item["报告图号"].split()[-1]
        left, right = item["第一组"], item["第二组"]
        key = (panel, left, right)
        a, b, n, p, adj = scores.pop(key)
        for actual, col in zip((a, b, n, p, adj), ("第一组值", "第二组值", "样本量", "原始p", "校正p")):
            close(actual, item[col])
        name, unit, source = META[panel]
        reused = key == ("3B", "V1", "V3")
        test = "3B-V1-V2" if reused else "-".join(key)
        rows.append(dict(panel=panel, kind="reused" if reused else "comparison", test_id=test,
                         cohort=name or left.split()[0], metric=item["指标"], unit=unit,
                         first=left, first_value=a, second=right, second_value=b, n=n,
                         sample_unit=item["统计单位"], method=item["检验方法"], family=item["Holm校正范围"],
                         p_raw=p, p_holm=adj, p_holm_344=sensitivity.get(key, ""), source=files(source)))
    check(len({r["test_id"] for r in rows}) == 20, "Duplicate test identifiers")
    return rows, nfbs


def examples(rows, nfbs):
    def add(panel, cohort, metric, unit, first, value, n, sample, source, second="", other=""):
        rows.append(dict(panel=panel, kind="case" if panel in ("8", "10") or n == 1 else "descriptive",
                         test_id="", cohort=cohort, metric=metric, unit=unit, first=first,
                         first_value=value, second=second, second_value=other, n=n,
                         sample_unit=sample, method="", family="", p_raw="", p_holm="",
                         p_holm_344="", source=files(source)))

    add("7", "NFBS", "全脑质心跨人距离 D", "mm", "原始实采", nfbs[0],
        125, "人", "points", "Agent", nfbs[1])

    windows = data("paper")
    check(len(windows) == 9, "Expected three versions and three trials")
    hits = []
    for trial in ("1", "2", "3"):
        sub = [r for r in windows if r["trial"] == trial]
        check(sorted(r["arm"] for r in sub) == list(ARMS), "Incomplete versions")
        check(len({tuple(v for k, v in r.items() if k != "arm") for r in sub}) == 1, "Versions differ")
        row = sub[0]
        check(row["plane"] == row["ref"] == "axial" and row["same_plane"] == "1", "Plane mismatch")
        if row["strict"] == "1":
            check(float(row["angle_deg"]) <= 5 and float(row["offset_mm"]) <= 3, "Paper thresholds")
        hits.append(int(row["strict"]))
    check(hits == [1, 0, 1], "Unexpected paper trial sequence")
    add("8", "Tullo", "轴位图窗匹配次数", "次", "方向匹配", len(hits), 3, "同一影像的摆位",
        "paper", "中心达标", sum(hits))

    regular = data("transfer")
    for cohort, n in (("LHSCPD", 40), ("SNSX", 20)):
        sub = [r for r in regular if r["cohort"] == cohort]
        ids = {r["person"] for r in sub}
        check(len(ids) == n and len(sub) == n * 3, "Unexpected transfer cohort")
        check(all(sorted(r["trial"] for r in sub if r["person"] == i) == ["1", "2", "3"] for i in ids),
              "Missing trial")
        err = np.array([r["pineal_agent"] for r in sub], float)
        hits = np.array([r["pineal_within5"] for r in sub], int)
        np.testing.assert_array_equal(err <= 5, hits)
        wrong = sum(r["auto_route"] != "T1" for r in sub)
        label = "文件原点自动选模板"
        add("9", cohort, "松果体平均三维误差", "mm", label, err.mean(), n, "人，每人三次", "transfer")
        add("9", cohort, "松果体误差≤5 mm", "%", label, 100 * hits.mean(), len(sub), "次摆位", "transfer")
        add("9", cohort, "模板误选", "次", label, wrong, len(sub), "次摆位", "transfer")

    geo, = data("geometry")
    case = max(regular, key=lambda r: float(r["pineal_agent"]))
    replay = data("replay")
    check(all((x["person"], x["trial"]) == (case["person"], case["trial"]) for x in [geo, *replay]),
          "Case replay does not match maximum error")
    check(case["cohort"] == "LHSCPD" and case["used"] == "T2", "Unexpected failure example")
    close(np.linalg.norm([float(geo[f]) for f in ("du_mm", "dv_mm", "dn_mm")]), case["pineal_agent"])
    add("9", "LHSCPD", "扰动前 AC-PC 中点距原点", "mm", "失败例", float(case["acpc_before_motion_mm"]),
        1, "次摆位", "transfer geometry")
    add("9", "LHSCPD", "失败例横向距离", "mm", "标志距中心", abs(float(geo["du_mm"])), 1,
        "次摆位", "geometry", "半视野宽", float(geo["width_mm"]) / 2)
    for run, origin in (("new", "文件原点"), ("grid", "网格中心")):
        for setting, method in (("auto", "自动 T2"), ("t1", "指定 T1")):
            row, = [r for r in replay if r["run"] == run and r["setting"] == setting]
            check(row["used"] == method[-2:], "Template mismatch")
            if run == "new" and setting == "auto":
                close(row["pineal_agent"], case["pineal_agent"])
            add("10", "LHSCPD", "松果体三维误差", "mm", origin + " / " + method,
                float(row["pineal_agent"]), 1, "同一次摆位", "replay")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="regenerate results.csv")
    args = parser.parse_args()
    rows, nfbs = comparisons()
    examples(rows, nfbs)
    report = (ROOT.parent / "report.md").read_text(encoding="utf-8-sig")
    for index in range(1, 11):
        png, = (ROOT.parent / "figures/report_final").glob(f"{index:02d}_*.png")
        check(png.relative_to(ROOT.parent).as_posix() in report, f"Image link missing: {png.name}")
        check((ROOT / "figures" / png.name).read_bytes() == png.read_bytes(),
              f"Result figure differs from report: {png.name}")
    if args.write:
        with (ROOT / "results.csv").open("w", encoding="utf-8-sig", newline="") as fp:
            writer = csv.DictWriter(fp, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    saved = read("results.csv")
    check(len(saved) == len(rows), "Wrong row count")
    for actual, ref in zip(rows, saved):
        check(actual.keys() == ref.keys(), "Unexpected CSV headers")
        for key, value in actual.items():
            if isinstance(value, str):
                check(value == ref[key], "CSV mismatch at " + key)
            else:
                close(value, ref[key])
    print("OK: 21 plotted comparisons (20 distinct tests), 344-test sensitivity correction,")
    print(f"    {len(rows)-21} descriptive/case rows, and 10 report figure links.")


if __name__ == "__main__":
    main()

