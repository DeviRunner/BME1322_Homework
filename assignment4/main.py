"""Assignment 4 - one-click reproduction entry point.

Regenerates every table/figure referenced in report.md:
  - baseline reproduction-check table (vs assignment4-data/baseline.json)
  - Task A (classification): kernel comparison, C/gamma scans, heatmap,
    gamma-overfitting probe, confusion matrix
  - Task B (regression): tree depth scan, ccp_alpha post-pruning, tree plot,
    ridge/lasso alpha scans + coefficient paths
  - the four required ablations (§4.5)
  - cross-task feature-importance consistency check (§3.1)

Run from assignment4-data's PARENT directory, or anywhere -- paths are
resolved relative to this file (see data.py), e.g.:

    python assignment4/main.py

Requires: numpy, pandas, scikit-learn, matplotlib (see requirements.txt).
"""

import json
import os
import sys
import warnings

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if THIS_DIR not in sys.path:
    sys.path.insert(0, THIS_DIR)

import ablations  # noqa: E402
import classify  # noqa: E402
import regress  # noqa: E402
from data import DATA_DIR, INVASIVE_FEATURES, SEED, load_cv, load_data  # noqa: E402

FIGDIR = os.path.join(THIS_DIR, "figures")
os.makedirs(FIGDIR, exist_ok=True)
BASELINE_JSON = os.path.join(DATA_DIR, "baseline.json")
TOL = 0.01

warnings.filterwarnings("ignore", category=UserWarning)


# ---------------------------------------------------------------------- #
# 0. data exploration figures
# ---------------------------------------------------------------------- #
def plot_data_exploration(num, X, feats):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    vals, counts = np.unique(num, return_counts=True)
    axes[0].bar([str(int(v)) for v in vals], counts, color="#4C72B0")
    axes[0].set_xlabel("num (stenosis severity grade)")
    axes[0].set_ylabel("count")
    axes[0].set_title("Label distribution")
    for v, c in zip(vals, counts):
        axes[0].text(str(int(v)), c + 2, str(c), ha="center")

    thalach_idx = feats.index("thalach")
    groups = [X[num == v, thalach_idx][~np.isnan(X[num == v, thalach_idx])] for v in vals]
    axes[1].boxplot(groups, tick_labels=[str(int(v)) for v in vals])
    axes[1].set_xlabel("num")
    axes[1].set_ylabel("thalach (max heart rate on stress test, bpm)")
    axes[1].set_title("thalach vs num")
    plt.tight_layout()
    plt.savefig(os.path.join(FIGDIR, "data_exploration.png"), dpi=150)
    plt.close()


# ---------------------------------------------------------------------- #
# 1. reproduction-check table
# ---------------------------------------------------------------------- #
def reproduction_check(cls_aligned, reg_aligned):
    with open(BASELINE_JSON, encoding="utf-8") as f:
        baseline = json.load(f)
    mine = {}
    for name, m in cls_aligned.items():
        mine[f"cleveland/cls/{name}"] = {k: m[k] for k in ("accuracy", "precision", "recall", "f1", "auc")}
    name_map = {"Ridge (alpha=1)": "Ridge (alpha=1)", "Lasso (alpha=0.01)": "Lasso (alpha=0.01)",
                "Regression Tree (d=3)": "Regression Tree (d=3)"}
    for name, m in reg_aligned.items():
        mine[f"cleveland/reg/{name_map.get(name, name)}"] = {k: m[k] for k in ("r2", "mae", "rmse")}

    rows = []
    for key, ref in baseline.items():
        got = mine.get(key)
        if got is None:
            continue
        for metric, ref_v in ref.items():
            my_v = got.get(metric)
            if my_v is None:
                continue
            d = float(my_v) - float(ref_v)
            rows.append({"item": key, "metric": metric, "baseline": ref_v, "mine": my_v,
                         "diff": d, "within_tol": abs(d) <= TOL})
    return rows


# ---------------------------------------------------------------------- #
# 2. classification figures
# ---------------------------------------------------------------------- #
def plot_classification(cls_results):
    auc_grid = np.array(cls_results["auc_grid"])
    C_values = cls_results["C_values"]
    gamma_values = cls_results["gamma_values"]

    plt.figure(figsize=(6, 5))
    im = plt.imshow(auc_grid, cmap="viridis", aspect="auto")
    plt.colorbar(im, label="AUC (5-fold CV)")
    plt.xticks(range(len(gamma_values)), [str(g) for g in gamma_values])
    plt.yticks(range(len(C_values)), [str(c) for c in C_values])
    plt.xlabel("gamma")
    plt.ylabel("C")
    plt.title("Task A: RBF kernel, C x gamma grid (AUC)")
    for i in range(len(C_values)):
        for j in range(len(gamma_values)):
            plt.text(j, i, f"{auc_grid[i, j]:.3f}", ha="center", va="center",
                      color="white" if auc_grid[i, j] < auc_grid.max() * 0.9 else "black", fontsize=8)
    plt.tight_layout()
    plt.savefig(os.path.join(FIGDIR, "rbf_grid_heatmap.png"), dpi=150)
    plt.close()

    overfit = cls_results["overfit_rows"]
    gammas = [str(r["gamma"]) for r in overfit]
    plt.figure(figsize=(6, 4))
    plt.plot(gammas, [r["train_auc"] for r in overfit], marker="o", label="train AUC")
    plt.plot(gammas, [r["test_auc"] for r in overfit], marker="o", label="5-fold test AUC")
    plt.xlabel("gamma (C=1)")
    plt.ylabel("AUC")
    plt.title("Task A: RBF gamma overfitting probe")
    plt.legend()
    plt.tight_layout()
    plt.savefig(os.path.join(FIGDIR, "rbf_gamma_overfit.png"), dpi=150)
    plt.close()

    lin = cls_results["linear_scan"]
    plt.figure(figsize=(6, 4))
    plt.plot([r["C"] for r in lin], [r["auc"] for r in lin], marker="o", label="AUC")
    plt.plot([r["C"] for r in lin], [r["accuracy"] for r in lin], marker="s", label="accuracy")
    plt.xscale("log")
    plt.xlabel("C (log scale)")
    plt.ylabel("score")
    plt.title("Task A: linear kernel, C scan")
    plt.legend()
    plt.tight_layout()
    plt.savefig(os.path.join(FIGDIR, "linear_C_scan.png"), dpi=150)
    plt.close()

    # linear kernel is the overall best model by AUC (see report.md §4.1), so
    # that is the confusion matrix shown as "the best model" per §4.4
    cm = np.array(cls_results["best_linear"]["report"]["confusion_matrix"])
    plt.figure(figsize=(4.5, 4))
    plt.imshow(cm, cmap="Blues")
    for i in range(2):
        for j in range(2):
            plt.text(j, i, str(cm[i, j]), ha="center", va="center", fontsize=14)
    plt.xticks([0, 1], ["pred 0", "pred 1"])
    plt.yticks([0, 1], ["true 0", "true 1"])
    plt.title(f"Confusion matrix: best model, SVM linear (C={cls_results['best_linear']['C']})")
    plt.tight_layout()
    plt.savefig(os.path.join(FIGDIR, "confusion_matrix.png"), dpi=150)
    plt.close()


# ---------------------------------------------------------------------- #
# 3. regression figures
# ---------------------------------------------------------------------- #
def plot_regression(reg_results):
    depth_scan = reg_results["depth_scan"]
    xs = [r["max_depth"] for r in depth_scan]
    fig, ax1 = plt.subplots(figsize=(7, 4.5))
    ax1.plot(range(len(xs)), [r["r2"] for r in depth_scan], marker="o", color="#4C72B0", label="R2")
    ax1.plot(range(len(xs)), [r["mae"] for r in depth_scan], marker="s", color="#DD8452", label="MAE")
    ax1.set_xticks(range(len(xs)))
    ax1.set_xticklabels([str(x) for x in xs])
    ax1.set_xlabel("max_depth")
    ax1.set_ylabel("score")
    ax1.legend(loc="center left")
    ax2 = ax1.twinx()
    ax2.plot(range(len(xs)), [r["n_leaves"] for r in depth_scan], marker="^", color="green",
              linestyle="--", label="n_leaves (avg over folds)")
    ax2.set_ylabel("avg n_leaves")
    ax2.legend(loc="center right")
    plt.title("Task B: regression tree, max_depth (pre-pruning) scan")
    plt.tight_layout()
    plt.savefig(os.path.join(FIGDIR, "tree_depth_scan.png"), dpi=150)
    plt.close()

    ccp = reg_results["ccp_scan"]
    plt.figure(figsize=(6, 4.5))
    plt.plot([r["ccp_alpha"] for r in ccp], [r["r2"] for r in ccp], marker="o")
    plt.xlabel("ccp_alpha")
    plt.ylabel("R2 (5-fold CV)")
    plt.title("Task B: regression tree, ccp_alpha (post-pruning) scan")
    plt.tight_layout()
    plt.savefig(os.path.join(FIGDIR, "tree_ccp_scan.png"), dpi=150)
    plt.close()

    for scan_key, coef_key, name in [("ridge_scan", "ridge_coefs", "Ridge"),
                                      ("lasso_scan", "lasso_coefs", "Lasso")]:
        coefs = reg_results[coef_key]
        feats = reg_results["feature_names"]
        alphas = [c["alpha"] for c in coefs]
        plt.figure(figsize=(7, 5))
        for f in feats:
            plt.plot(alphas, [c[f] for c in coefs], marker="o", label=f)
        plt.xscale("log")
        plt.xlabel("alpha (log scale)")
        plt.ylabel("coefficient")
        plt.title(f"Task B: {name} coefficient path")
        plt.legend(fontsize=6, ncol=2)
        plt.tight_layout()
        plt.savefig(os.path.join(FIGDIR, f"{name.lower()}_coef_path.png"), dpi=150)
        plt.close()


def plot_pruned_tree(X, num, feats, ccp_alpha):
    from sklearn.tree import DecisionTreeRegressor, plot_tree
    tree = DecisionTreeRegressor(max_depth=None, ccp_alpha=ccp_alpha, random_state=SEED)
    from sklearn.impute import SimpleImputer
    X_imp = SimpleImputer(strategy="median").fit_transform(X)
    tree.fit(X_imp, num)
    plt.figure(figsize=(16, 8))
    plot_tree(tree, feature_names=feats, filled=True, fontsize=7, max_depth=3)
    plt.title(f"Pruned regression tree (ccp_alpha={ccp_alpha:.4f}, fit on full data, "
              f"shown to depth 3)")
    plt.tight_layout()
    plt.savefig(os.path.join(FIGDIR, "tree_structure.png"), dpi=150)
    plt.close()
    return tree.get_n_leaves(), tree.get_depth()


# ---------------------------------------------------------------------- #
# 4. cross-task feature-importance consistency check
# ---------------------------------------------------------------------- #
def feature_importance_consistency(X, num, feats, cv, cls_results, reg_results):
    from sklearn.svm import SVC
    from sklearn.linear_model import Ridge
    from sklearn.tree import DecisionTreeRegressor
    from data import make_pipeline

    y = (num > 0).astype(int)
    svm_pipe = make_pipeline(SVC(kernel="linear", C=cls_results["best_linear"]["C"], random_state=SEED), scale=True)
    svm_pipe.fit(X, y)
    svm_importance = np.abs(svm_pipe.named_steps["model"].coef_[0])

    ridge_pipe = make_pipeline(Ridge(alpha=reg_results["best_ridge"]["alpha"]), scale=True)
    ridge_pipe.fit(X, num)
    ridge_importance = np.abs(ridge_pipe.named_steps["model"].coef_)

    tree_pipe = make_pipeline(DecisionTreeRegressor(max_depth=3, random_state=SEED), scale=False)
    tree_pipe.fit(X, num)
    tree_importance = tree_pipe.named_steps["model"].feature_importances_

    def top_k(importance, k=5):
        order = np.argsort(-importance)
        return [feats[i] for i in order[:k]]

    svm_top = top_k(svm_importance)
    ridge_top = top_k(ridge_importance)
    tree_top = top_k(tree_importance)

    plt.figure(figsize=(9, 5))
    x = np.arange(len(feats))
    width = 0.27
    plt.bar(x - width, svm_importance / svm_importance.max(), width, label="SVM(linear) |coef| (norm.)")
    plt.bar(x, ridge_importance / ridge_importance.max(), width, label="Ridge |coef| (norm.)")
    plt.bar(x + width, tree_importance / tree_importance.max(), width, label="Tree feature_importances_ (norm.)")
    plt.xticks(x, feats, rotation=45, ha="right")
    plt.ylabel("normalized importance")
    plt.title("Cross-task feature-importance consistency check")
    plt.legend()
    plt.tight_layout()
    plt.savefig(os.path.join(FIGDIR, "feature_importance_consistency.png"), dpi=150)
    plt.close()

    return {"svm_top5": svm_top, "ridge_top5": ridge_top, "tree_top5": tree_top,
            "svm_ridge_overlap": len(set(svm_top) & set(ridge_top)),
            "svm_tree_overlap": len(set(svm_top) & set(tree_top))}


# ---------------------------------------------------------------------- #
# 5. regression-model-as-classifier (discussion Q3 support)
# ---------------------------------------------------------------------- #
def regressor_as_classifier(X, num, cv, cls_results, reg_results):
    from sklearn.linear_model import Ridge
    from sklearn.tree import DecisionTreeRegressor
    from sklearn.metrics import roc_auc_score, accuracy_score, f1_score
    from sklearn.model_selection import cross_val_predict
    from data import make_pipeline

    y = (num > 0).astype(int)
    rows = {}
    for name, model, scale, alpha_or_depth in [
        ("Ridge", Ridge(alpha=reg_results["best_ridge"]["alpha"]), True, None),
        ("Regression Tree", DecisionTreeRegressor(max_depth=3, random_state=SEED), False, None),
    ]:
        pipe = make_pipeline(model, scale=scale)
        y_score = cross_val_predict(pipe, X, num, cv=cv, method="predict")
        auc = roc_auc_score(y, y_score)

        threshold_rows = []
        for thr in (0.3, 0.5, 0.7, 1.0):
            y_hat = (y_score >= thr).astype(int)
            threshold_rows.append({
                "threshold": thr,
                "accuracy": accuracy_score(y, y_hat),
                "f1": f1_score(y, y_hat, zero_division=0),
            })
        rows[name] = {"auc_as_score": auc, "threshold_scan": threshold_rows}

    rows["SVM (best linear)"] = {"auc": cls_results["best_linear"]["auc"],
                                  "accuracy": cls_results["best_linear"]["report"]["accuracy"],
                                  "f1": cls_results["best_linear"]["report"]["f1"]}
    rows["SVM (best RBF)"] = {"auc": cls_results["best_rbf"]["auc"],
                               "accuracy": cls_results["best_rbf"]["report"]["accuracy"],
                               "f1": cls_results["best_rbf"]["report"]["f1"]}
    return rows


# ---------------------------------------------------------------------- #
# main
# ---------------------------------------------------------------------- #
def main():
    X, num, feats = load_data()
    cv = load_cv()

    print("Data exploration figures...")
    plot_data_exploration(num, X, feats)

    print("Task A: classification (this includes the RBF C x gamma grid, can take ~1 min)...")
    cls_results = classify.run_all(X, (num > 0).astype(int), cv)
    plot_classification(cls_results)

    print("Task B: regression...")
    reg_results = regress.run_all(X, num, feats, cv)
    plot_regression(reg_results)
    show_alpha = reg_results["best_ccp"]["ccp_alpha"]
    n_leaves, depth = plot_pruned_tree(X, num, feats, show_alpha)

    print("Reproduction check vs assignment4-data/baseline.json...")
    repro_rows = reproduction_check(cls_results["baseline_aligned"], reg_results["baseline_aligned"])
    n_bad = sum(1 for r in repro_rows if not r["within_tol"])
    print(f"  {len(repro_rows)} items checked, {n_bad} outside tolerance ({TOL}).")

    print("Feature-importance consistency check (Task A vs Task B)...")
    consistency = feature_importance_consistency(X, num, feats, cv, cls_results, reg_results)

    print("Regressor-as-classifier comparison (for analysis.md Q3)...")
    reg_as_cls = regressor_as_classifier(X, num, cv, cls_results, reg_results)

    print("Running the four required ablations (§4.5, this is the slowest part, ~2-3 min "
          "because of the unscaled-SVM grid)...")
    ablation_results = ablations.run_all()

    summary = {
        "reproduction_check": repro_rows,
        "classification": {k: v for k, v in cls_results.items() if k != "auc_grid"},
        "regression": reg_results,
        "feature_importance_consistency": consistency,
        "regressor_as_classifier": reg_as_cls,
        "ablations": ablation_results,
        "pruned_tree_shown": {"ccp_alpha": show_alpha, "n_leaves": n_leaves, "depth": depth},
    }
    out_path = os.path.join(THIS_DIR, "results_summary.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2, default=str)
    print(f"\nSaved summary to {out_path}")
    print(f"Figures saved to {FIGDIR}")


if __name__ == "__main__":
    main()
