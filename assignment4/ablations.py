"""Assignment 4 - §4.5: the four required ablation / control experiments.

1. Feature ablation: drop ca/thal (invasive-test-derived features).
2. Preprocessing ablation: scaled vs unscaled SVM, does the optimal C drift?
   (also empirically checks that a regression tree is scale-invariant.)
3. Single 80/20 split vs the fixed 5-fold CV, for the regression tree.
4. Model-capacity ablation: ridge + degree-2 polynomial features.
"""

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import PolynomialFeatures, StandardScaler
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeRegressor

import classify
import regress
from data import INVASIVE_FEATURES, SEED, cv_mean_score, load_cv, load_data, make_pipeline


# ---------------------------------------------------------------------- #
# 1. feature ablation (ca, thal removed)
# ---------------------------------------------------------------------- #
def feature_ablation():
    X_full, num, feats_full = load_data()
    y_full = (num > 0).astype(int)
    X_drop, num_drop, feats_drop = load_data(drop_features=INVASIVE_FEATURES)
    y_drop = (num_drop > 0).astype(int)
    cv = load_cv()

    def cls_auc(X, y, kernel, **kw):
        model = SVC(kernel=kernel, random_state=SEED, **kw)
        pipe = make_pipeline(model, scale=True)
        return cv_mean_score(pipe, X, y, cv, "roc_auc")

    def reg_r2(X, y, model, scale):
        pipe = make_pipeline(model, scale=scale)
        return cv_mean_score(pipe, X, y, cv, "r2")

    rows = {
        "SVM (linear) AUC": {
            "full": cls_auc(X_full, y_full, "linear", C=1),
            "no_ca_thal": cls_auc(X_drop, y_drop, "linear", C=1),
        },
        "SVM (RBF) AUC": {
            "full": cls_auc(X_full, y_full, "rbf", C=1, gamma="scale"),
            "no_ca_thal": cls_auc(X_drop, y_drop, "rbf", C=1, gamma="scale"),
        },
        "Regression Tree (d=3) R2": {
            "full": reg_r2(X_full, num, DecisionTreeRegressor(max_depth=3, random_state=SEED), False),
            "no_ca_thal": reg_r2(X_drop, num_drop, DecisionTreeRegressor(max_depth=3, random_state=SEED), False),
        },
        "Ridge (alpha=1) R2": {
            "full": reg_r2(X_full, num, Ridge(alpha=1.0), True),
            "no_ca_thal": reg_r2(X_drop, num_drop, Ridge(alpha=1.0), True),
        },
    }
    for v in rows.values():
        v["delta"] = v["no_ca_thal"] - v["full"]
    return rows


# ---------------------------------------------------------------------- #
# 2. preprocessing ablation: standardization vs not, for SVM AND for a tree
# ---------------------------------------------------------------------- #
def preprocessing_ablation():
    X, num, feats = load_data()
    y = (num > 0).astype(int)
    cv = load_cv()

    linear_scale_scan = classify.standardization_C_scan(X, y, cv, kernel="linear")
    rbf_scale_scan = classify.standardization_C_scan(X, y, cv, kernel="rbf")

    def best_C(rows):
        best = max(rows, key=lambda r: r["auc"])
        return best["C"], best["auc"]

    # tree is scale-invariant: splits only compare feature values against a
    # threshold, and StandardScaler is a monotone per-feature affine map, so
    # it cannot change which split is chosen -> R2 should be identical
    tree_scaled = cv_mean_score(make_pipeline(DecisionTreeRegressor(max_depth=3, random_state=SEED), scale=True),
                                 X, num, cv, "r2")
    tree_unscaled = cv_mean_score(make_pipeline(DecisionTreeRegressor(max_depth=3, random_state=SEED), scale=False),
                                   X, num, cv, "r2")

    return {
        "linear_kernel": {
            "best_C_scaled": best_C(linear_scale_scan["scaled"]),
            "best_C_unscaled": best_C(linear_scale_scan["unscaled"]),
            "scan": linear_scale_scan,
        },
        "rbf_kernel": {
            "best_C_scaled": best_C(rbf_scale_scan["scaled"]),
            "best_C_unscaled": best_C(rbf_scale_scan["unscaled"]),
            "scan": rbf_scale_scan,
        },
        "regression_tree_scale_invariance": {
            "r2_scaled": tree_scaled,
            "r2_unscaled": tree_unscaled,
            "diff": tree_scaled - tree_unscaled,
        },
    }


# ---------------------------------------------------------------------- #
# 3. single random 80/20 split vs fixed 5-fold, for the regression tree
# ---------------------------------------------------------------------- #
def split_stability_ablation(n_seeds=10, test_size=0.2, max_depth=3):
    X, num, feats = load_data()
    cv = load_cv()

    fixed_cv_r2 = cv_mean_score(
        make_pipeline(DecisionTreeRegressor(max_depth=max_depth, random_state=SEED), scale=False),
        X, num, cv, "r2")

    single_split_r2 = []
    for seed in range(n_seeds):
        X_tr, X_te, y_tr, y_te = train_test_split(X, num, test_size=test_size, random_state=seed)
        pipe = make_pipeline(DecisionTreeRegressor(max_depth=max_depth, random_state=SEED), scale=False)
        pipe.fit(X_tr, y_tr)
        single_split_r2.append(float(pipe.score(X_te, y_te)))

    single_split_r2 = np.array(single_split_r2)
    return {
        "fixed_5fold_r2": fixed_cv_r2,
        "single_split_r2_values": single_split_r2.tolist(),
        "single_split_min": float(single_split_r2.min()),
        "single_split_max": float(single_split_r2.max()),
        "single_split_mean": float(single_split_r2.mean()),
        "single_split_std": float(single_split_r2.std(ddof=1)),
    }


# ---------------------------------------------------------------------- #
# 4. model-capacity ablation: ridge + degree-2 polynomial features
# ---------------------------------------------------------------------- #
def model_capacity_ablation(poly_alphas=(1.0, 10.0, 100.0)):
    X, num, feats = load_data()
    cv = load_cv()

    plain_ridge_r2 = cv_mean_score(make_pipeline(Ridge(alpha=1.0), scale=True), X, num, cv, "r2")

    rows = []
    for alpha in poly_alphas:
        pipe = Pipeline([
            ("impute", make_pipeline(Ridge(), scale=False).named_steps["impute"]),
            ("poly", PolynomialFeatures(degree=2, include_bias=False)),
            ("scale", StandardScaler()),
            ("model", Ridge(alpha=alpha)),
        ])
        r2 = cv_mean_score(pipe, X, num, cv, "r2")
        mae = -cv_mean_score(pipe, X, num, cv, "neg_mean_absolute_error")
        rows.append({"alpha": alpha, "r2": r2, "mae": mae, "n_poly_features": None})

    # record the expanded feature count once, for context (needs imputed
    # data since PolynomialFeatures cannot handle NaN)
    from sklearn.impute import SimpleImputer
    X_imputed = SimpleImputer(strategy="median").fit_transform(X)
    n_poly_features = PolynomialFeatures(degree=2, include_bias=False).fit_transform(X_imputed).shape[1]
    for r in rows:
        r["n_poly_features"] = n_poly_features

    return {
        "plain_ridge_r2": plain_ridge_r2,
        "n_original_features": X.shape[1],
        "poly_scan": rows,
        "best_poly": max(rows, key=lambda r: r["r2"]),
    }


def run_all():
    return {
        "feature_ablation": feature_ablation(),
        "preprocessing_ablation": preprocessing_ablation(),
        "split_stability_ablation": split_stability_ablation(),
        "model_capacity_ablation": model_capacity_ablation(),
    }


if __name__ == "__main__":
    import json
    print(json.dumps(run_all(), indent=2, ensure_ascii=False, default=str))
