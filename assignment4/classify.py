"""Assignment 4 - Task A: classification (num > 0), SVM linear kernel vs RBF kernel.

Only scikit-learn is used (no from-scratch algorithms -- that is not the
point of this assignment). The content here is: aligning with the course
baseline, then the C/gamma hyperparameter sweeps and the AUC-scoring-method
pitfall the course explicitly warns about (decision_function, never
predict()'s hard labels).
"""

import numpy as np
from sklearn.base import clone
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
    roc_auc_score,
)
from sklearn.model_selection import cross_val_predict
from sklearn.svm import SVC

from data import SEED, cv_mean_score, load_cv, load_data, make_pipeline

# ---------------------------------------------------------------------- #
# core evaluation helpers
# ---------------------------------------------------------------------- #
def classification_report_cv(pipe, X, y, cv):
    """Full 5-fold CV report.

    The five headline numbers (accuracy/precision/recall/f1/auc) are each
    the per-fold score AVERAGED across folds (cross_val_score(...).mean()),
    exactly matching assignment4-data/baselines.py's methodology -- this is
    what "aligning with the baseline within 0.01" is checked against. AUC
    specifically uses scoring="roc_auc", which scores via decision_function
    internally (never predict()'s hard label).

    Confusion matrix / per-class breakdown additionally use a POOLED
    cross_val_predict() over all 5 held-out folds (every sample scored
    exactly once, stitched into one full-table prediction) -- convenient
    for plotting and for a single confusion matrix, but NOT used for the
    headline numbers above since it is a different (if close) quantity.
    """
    headline = {
        "accuracy": cv_mean_score(pipe, X, y, cv, "accuracy"),
        "precision": cv_mean_score(pipe, X, y, cv, "precision"),
        "recall": cv_mean_score(pipe, X, y, cv, "recall"),
        "f1": cv_mean_score(pipe, X, y, cv, "f1"),
        "auc": cv_mean_score(pipe, X, y, cv, "roc_auc"),
    }

    y_pred = cross_val_predict(pipe, X, y, cv=cv, method="predict")
    y_score = cross_val_predict(pipe, X, y, cv=cv, method="decision_function")
    prec, rec, f1, support = precision_recall_fscore_support(y, y_pred, labels=[0, 1], zero_division=0)
    cm = confusion_matrix(y, y_pred, labels=[0, 1])

    headline.update({
        "precision_neg": prec[0],
        "recall_neg": rec[0],
        "f1_neg": f1[0],
        "sensitivity": headline["recall"],   # = recall of the positive class
        "specificity": rec[0],               # = recall of the negative class (pooled)
        "confusion_matrix": cm.tolist(),
        "y_pred": y_pred,
        "y_score": y_score,
    })
    return headline


def classification_report_hard_auc(pipe, X, y, cv):
    """Same as above but AUC computed from hard predict() labels -- this is
    the WRONG way, kept only to demonstrate the pitfall in §4.4/analysis.md.
    """
    y_pred = cross_val_predict(pipe, X, y, cv=cv, method="predict")
    return roc_auc_score(y, y_pred)


def fold_train_test_auc(pipe, X, y, cv):
    """Per-gamma overfitting probe: average train-fold AUC vs average
    held-out-fold AUC, fit separately on each of the 5 folds."""
    train_aucs, test_aucs = [], []
    for train_idx, test_idx in cv:
        p = clone(pipe)
        p.fit(X[train_idx], y[train_idx])
        train_aucs.append(roc_auc_score(y[train_idx], p.decision_function(X[train_idx])))
        test_aucs.append(roc_auc_score(y[test_idx], p.decision_function(X[test_idx])))
    return float(np.mean(train_aucs)), float(np.mean(test_aucs))


# ---------------------------------------------------------------------- #
# experiments
# ---------------------------------------------------------------------- #
def align_with_baseline(X, y, cv):
    """Step 1 of §2.4: reproduce the baseline SVM numbers at fixed C=1."""
    rows = {}
    for name, model in [
        ("SVM (linear)", SVC(kernel="linear", C=1, random_state=SEED)),
        ("SVM (RBF)", SVC(C=1, gamma="scale", random_state=SEED)),
    ]:
        pipe = make_pipeline(model, scale=True)
        rep = classification_report_cv(pipe, X, y, cv)
        rows[name] = {k: v for k, v in rep.items() if k not in ("y_pred", "y_score", "confusion_matrix")}
    return rows


def rbf_grid_scan(X, y, cv, C_values=(0.1, 1, 10, 100),
                   gamma_values=("scale", 0.01, 0.1, 1)):
    """C x gamma grid for the RBF kernel: AUC heatmap + train/test AUC gap."""
    auc_grid = np.zeros((len(C_values), len(gamma_values)))
    overfit_rows = []
    for i, C in enumerate(C_values):
        for j, gamma in enumerate(gamma_values):
            pipe = make_pipeline(SVC(C=C, gamma=gamma, random_state=SEED), scale=True)
            rep = classification_report_cv(pipe, X, y, cv)
            auc_grid[i, j] = rep["auc"]
            if C == 1:  # overfitting probe only needs one C slice (gamma is the driver)
                train_auc, test_auc = fold_train_test_auc(pipe, X, y, cv)
                overfit_rows.append({"gamma": gamma, "train_auc": train_auc, "test_auc": test_auc,
                                      "gap": train_auc - test_auc})
    return auc_grid, list(C_values), list(gamma_values), overfit_rows


def linear_C_scan(X, y, cv, C_values=(0.01, 0.1, 1, 10, 100)):
    rows = []
    for C in C_values:
        pipe = make_pipeline(SVC(kernel="linear", C=C, random_state=SEED), scale=True)
        rep = classification_report_cv(pipe, X, y, cv)
        rows.append({"C": C, **{k: v for k, v in rep.items()
                                 if k not in ("y_pred", "y_score", "confusion_matrix")}})
    return rows


def standardization_C_scan(X, y, cv, kernel="rbf", C_values=(0.01, 0.1, 1, 10, 100),
                            gamma="scale"):
    """§4.2(4) / §4.5(2): does the optimal C drift when features are not scaled?"""
    out = {"scaled": [], "unscaled": []}
    for scale in (True, False):
        key = "scaled" if scale else "unscaled"
        for C in C_values:
            kw = dict(kernel=kernel, C=C, random_state=SEED)
            if kernel == "rbf":
                kw["gamma"] = gamma
            pipe = make_pipeline(SVC(**kw), scale=scale)
            rep = classification_report_cv(pipe, X, y, cv)
            out[key].append({"C": C, "auc": rep["auc"], "accuracy": rep["accuracy"]})
    return out


def best_rbf_params(auc_grid, C_values, gamma_values):
    i, j = np.unravel_index(np.argmax(auc_grid), auc_grid.shape)
    return C_values[i], gamma_values[j], float(auc_grid[i, j])


def run_all(X=None, y=None, cv=None):
    if X is None:
        X, num, feats = load_data()
        y = (num > 0).astype(int)
    if cv is None:
        cv = load_cv()

    baseline_aligned = align_with_baseline(X, y, cv)
    auc_grid, C_values, gamma_values, overfit_rows = rbf_grid_scan(X, y, cv)
    best_C, best_gamma, best_auc = best_rbf_params(auc_grid, C_values, gamma_values)
    linear_scan = linear_C_scan(X, y, cv)
    best_linear = max(linear_scan, key=lambda r: r["auc"])
    scale_scan = standardization_C_scan(X, y, cv, kernel="rbf")

    best_rbf_pipe = make_pipeline(SVC(C=best_C, gamma=best_gamma, random_state=SEED), scale=True)
    best_rbf_report = classification_report_cv(best_rbf_pipe, X, y, cv)
    best_linear_pipe = make_pipeline(SVC(kernel="linear", C=best_linear["C"], random_state=SEED), scale=True)
    best_linear_report = classification_report_cv(best_linear_pipe, X, y, cv)

    hard_auc_linear = classification_report_hard_auc(
        make_pipeline(SVC(kernel="linear", C=1, random_state=SEED), scale=True), X, y, cv)
    hard_auc_rbf = classification_report_hard_auc(
        make_pipeline(SVC(C=1, gamma="scale", random_state=SEED), scale=True), X, y, cv)

    majority_frac = max(y.mean(), 1 - y.mean())

    return {
        "baseline_aligned": baseline_aligned,
        "auc_grid": auc_grid.tolist(),
        "C_values": C_values,
        "gamma_values": gamma_values,
        "overfit_rows": overfit_rows,
        "best_rbf": {"C": best_C, "gamma": best_gamma, "auc": best_auc,
                     "report": {k: v for k, v in best_rbf_report.items()
                                if k not in ("y_pred", "y_score")}},
        "linear_scan": linear_scan,
        "best_linear": {"C": best_linear["C"], "auc": best_linear["auc"],
                         "report": {k: v for k, v in best_linear_report.items()
                                    if k not in ("y_pred", "y_score")}},
        "standardization_scan": scale_scan,
        "hard_vs_soft_auc": {
            "SVM (linear)": {"hard": hard_auc_linear, "soft": baseline_aligned["SVM (linear)"]["auc"]},
            "SVM (RBF)": {"hard": hard_auc_rbf, "soft": baseline_aligned["SVM (RBF)"]["auc"]},
        },
        "majority_baseline_accuracy": float(majority_frac),
    }


if __name__ == "__main__":
    import json
    results = run_all()
    print(json.dumps({k: v for k, v in results.items() if k not in ("auc_grid",)},
                      indent=2, ensure_ascii=False, default=str))
