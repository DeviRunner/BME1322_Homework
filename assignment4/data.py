"""Shared data-loading / preprocessing / CV-splitting helpers for Assignment 4.

Mirrors assignment4-data/baselines.py's conventions (median impute -> scale
(optional) -> model, all inside one Pipeline, fit inside each CV fold) so
that classify.py / regress.py / ablations.py reproduce the course baseline
exactly before any hyperparameter tuning.
"""

import json
import os

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

SEED = 42

THIS_DIR = os.path.dirname(os.path.abspath(__file__))
PARENT_DIR = os.path.dirname(THIS_DIR)
DATA_DIR = os.path.join(PARENT_DIR, "assignment4-data")
CSV_PATH = os.path.join(DATA_DIR, "heart_cleveland.csv")
SPLITS_PATH = os.path.join(DATA_DIR, "splits.json")

FULL_FEATURE_NAMES = [
    "age", "sex", "cp", "trestbps", "chol", "fbs", "restecg",
    "thalach", "exang", "oldpeak", "slope", "ca", "thal",
]
# ca, thal only come from angiography / perfusion imaging -- see §4.5(1)
INVASIVE_FEATURES = ["ca", "thal"]


def load_data(csv_path: str = CSV_PATH, drop_features=None):
    """Return (X, num, feature_names). num is the raw 0-4 severity label.

    drop_features: optional list of columns to exclude (used by the
    feature-ablation experiment in ablations.py).
    """
    df = pd.read_csv(csv_path)
    feats = [c for c in FULL_FEATURE_NAMES if c not in (drop_features or [])]
    X = df[feats].to_numpy(dtype=float)  # empty cells -> NaN via pandas
    num = df["num"].to_numpy(dtype=float)
    return X, num, feats


def make_pipeline(model, scale: bool, impute: bool = True):
    steps = []
    if impute:
        steps.append(("impute", SimpleImputer(strategy="median")))
    if scale:
        steps.append(("scale", StandardScaler()))
    steps.append(("model", model))
    return Pipeline(steps)


def cv_mean_score(pipe, X, y, cv, scoring):
    """Per-fold score averaged across folds -- this is exactly what
    baselines.py does (cross_val_score(...).mean()), and is NOT the same as
    computing one metric on pooled cross_val_predict() predictions (the two
    can disagree by several hundredths on a high-variance model/small
    dataset, especially for R^2). Used for every "headline" number that must
    align with the course baseline within the 0.01 tolerance.
    """
    from sklearn.model_selection import cross_val_score
    return float(cross_val_score(pipe, X, y, cv=cv, scoring=scoring).mean())


def load_cv(key: str = "cleveland", splits_path: str = SPLITS_PATH):
    """Course-fixed 5-fold split: [(train_idx, test_idx), ...]."""
    with open(splits_path, encoding="utf-8") as f:
        folds = json.load(f)[key]["folds"]
    n = sum(len(f) for f in folds)
    all_idx = np.arange(n)
    return [(np.setdiff1d(all_idx, np.asarray(test)), np.asarray(test)) for test in folds]
