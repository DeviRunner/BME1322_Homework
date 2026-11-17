"""Assignment 4 - Task B: regression (num, 0-4), regression tree vs a
regularized linear model (ridge + lasso, both reported since §4.3(3) asks
to verify the "ridge coefficients never hit exactly 0, lasso does" claim).
"""

import numpy as np
from sklearn.base import clone
from sklearn.linear_model import Lasso, Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import cross_val_predict
from sklearn.tree import DecisionTreeRegressor

from data import SEED, cv_mean_score, load_cv, load_data, make_pipeline

ALPHA_GRID = (0.01, 0.1, 1.0, 10.0, 100.0)
_NEG_MAE = "neg_mean_absolute_error"
_NEG_RMSE_VIA_MSE = "neg_mean_squared_error"


# ---------------------------------------------------------------------- #
# core evaluation helper
# ---------------------------------------------------------------------- #
def regression_report_cv(pipe, X, y, cv):
    """Headline r2/mae/rmse are each the per-fold score AVERAGED across
    folds (cross_val_score(...).mean()), matching baselines.py exactly --
    NOT a single metric computed on pooled cross_val_predict() predictions
    (the two disagree noticeably for a high-variance model like a small
    regression tree; see report.md's reproduction-check section).
    y_pred (pooled, one prediction per sample) is still returned for
    plotting / error-analysis purposes only.
    """
    r2 = cv_mean_score(pipe, X, y, cv, "r2")
    mae = -cv_mean_score(pipe, X, y, cv, _NEG_MAE)
    mse = -cv_mean_score(pipe, X, y, cv, _NEG_RMSE_VIA_MSE)
    y_pred = cross_val_predict(pipe, X, y, cv=cv, method="predict")
    return {
        "r2": r2,
        "mae": mae,
        "rmse": float(np.sqrt(mse)),
        "y_pred": y_pred,
    }


def fold_tree_shape(model_factory, X, y, cv):
    """Average n_leaves / depth across the 5 folds for a given tree config."""
    leaves, depths = [], []
    for train_idx, _ in cv:
        t = model_factory()
        t.fit(X[train_idx], y[train_idx])
        leaves.append(t.get_n_leaves())
        depths.append(t.get_depth())
    return float(np.mean(leaves)), float(np.mean(depths))


# ---------------------------------------------------------------------- #
# experiments
# ---------------------------------------------------------------------- #
def align_with_baseline(X, y, cv):
    rows = {}
    for name, model, scale in [
        ("Ridge (alpha=1)", Ridge(alpha=1.0), True),
        ("Lasso (alpha=0.01)", Lasso(alpha=0.01, max_iter=10000), True),
        ("Regression Tree (d=3)", DecisionTreeRegressor(max_depth=3, random_state=SEED), False),
    ]:
        pipe = make_pipeline(model, scale=scale)
        rep = regression_report_cv(pipe, X, y, cv)
        rows[name] = {k: v for k, v in rep.items() if k != "y_pred"}
    return rows


def tree_depth_scan(X, y, cv, depths=(1, 2, 3, 4, 5, 6, 8, None)):
    rows = []
    for d in depths:
        pipe = make_pipeline(DecisionTreeRegressor(max_depth=d, random_state=SEED), scale=False)
        rep = regression_report_cv(pipe, X, y, cv)
        n_leaves, mean_depth = fold_tree_shape(
            lambda d=d: DecisionTreeRegressor(max_depth=d, random_state=SEED), X, y, cv)
        rows.append({"max_depth": "None" if d is None else d, "r2": rep["r2"], "mae": rep["mae"],
                      "rmse": rep["rmse"], "n_leaves": n_leaves, "actual_depth": mean_depth})
    return rows


def tree_ccp_alpha_scan(X, y, cv, n_points=14):
    """Cost-complexity post-pruning: path computed on the FULL dataset (for
    picking representative alpha candidates), each candidate then scored by
    5-fold CV."""
    full_tree = DecisionTreeRegressor(random_state=SEED)
    path = full_tree.cost_complexity_pruning_path(X, y)
    ccp_alphas = path.ccp_alphas
    # representative alphas: evenly spaced percentile indices, plus the
    # unpruned (alpha=0) and most-pruned ends
    idx = np.unique(np.linspace(0, len(ccp_alphas) - 1, n_points).astype(int))
    candidate_alphas = [0.0] + [float(ccp_alphas[i]) for i in idx]
    candidate_alphas = sorted(set(round(a, 6) for a in candidate_alphas))

    rows = []
    for alpha in candidate_alphas:
        pipe = make_pipeline(DecisionTreeRegressor(ccp_alpha=alpha, random_state=SEED), scale=False)
        rep = regression_report_cv(pipe, X, y, cv)
        n_leaves, mean_depth = fold_tree_shape(
            lambda alpha=alpha: DecisionTreeRegressor(ccp_alpha=alpha, random_state=SEED), X, y, cv)
        rows.append({"ccp_alpha": alpha, "r2": rep["r2"], "mae": rep["mae"], "rmse": rep["rmse"],
                      "n_leaves": n_leaves, "actual_depth": mean_depth})
    return rows, candidate_alphas


def ridge_alpha_scan(X, y, cv, feature_names, alphas=ALPHA_GRID):
    rows, coefs = [], []
    for a in alphas:
        pipe = make_pipeline(Ridge(alpha=a), scale=True)
        rep = regression_report_cv(pipe, X, y, cv)
        pipe.fit(X, y)  # full-data fit purely to report coefficients
        coef = pipe.named_steps["model"].coef_
        rows.append({"alpha": a, "r2": rep["r2"], "mae": rep["mae"], "rmse": rep["rmse"]})
        coefs.append({"alpha": a, **dict(zip(feature_names, coef.tolist()))})
    return rows, coefs


def lasso_alpha_scan(X, y, cv, feature_names, alphas=ALPHA_GRID):
    rows, coefs = [], []
    for a in alphas:
        pipe = make_pipeline(Lasso(alpha=a, max_iter=10000), scale=True)
        rep = regression_report_cv(pipe, X, y, cv)
        pipe.fit(X, y)
        coef = pipe.named_steps["model"].coef_
        rows.append({"alpha": a, "r2": rep["r2"], "mae": rep["mae"], "rmse": rep["rmse"],
                      "n_nonzero": int(np.sum(np.abs(coef) > 1e-8))})
        coefs.append({"alpha": a, **dict(zip(feature_names, coef.tolist()))})
    return rows, coefs


def run_all(X=None, y=None, feature_names=None, cv=None):
    if X is None:
        X, y, feature_names = load_data()
    if cv is None:
        cv = load_cv()

    baseline_aligned = align_with_baseline(X, y, cv)
    depth_scan = tree_depth_scan(X, y, cv)
    best_depth_row = max(
        (r for r in depth_scan if r["max_depth"] != "None"), key=lambda r: r["r2"])
    ccp_rows, ccp_alphas = tree_ccp_alpha_scan(X, y, cv)
    best_ccp_row = max(ccp_rows, key=lambda r: r["r2"])

    ridge_rows, ridge_coefs = ridge_alpha_scan(X, y, cv, feature_names)
    best_ridge = max(ridge_rows, key=lambda r: r["r2"])
    lasso_rows, lasso_coefs = lasso_alpha_scan(X, y, cv, feature_names)
    best_lasso = max(lasso_rows, key=lambda r: r["r2"])

    # matches baselines.py's printed reference line exactly: predict the
    # GLOBAL training-set mean for every sample (not a per-fold mean)
    mean_ref = {
        "r2": 0.0,
        "mae": float(np.abs(y - y.mean()).mean()),
        "rmse": float(y.std(ddof=0)),
    }

    return {
        "baseline_aligned": baseline_aligned,
        "depth_scan": depth_scan,
        "best_depth": best_depth_row,
        "ccp_scan": ccp_rows,
        "ccp_candidate_alphas": ccp_alphas,
        "best_ccp": best_ccp_row,
        "ridge_scan": ridge_rows,
        "ridge_coefs": ridge_coefs,
        "best_ridge": best_ridge,
        "lasso_scan": lasso_rows,
        "lasso_coefs": lasso_coefs,
        "best_lasso": best_lasso,
        "mean_reference": mean_ref,
        "feature_names": feature_names,
    }


if __name__ == "__main__":
    import json
    results = run_all()
    print(json.dumps(results, indent=2, ensure_ascii=False, default=str))
