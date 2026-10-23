"""Training / evaluation entry point for Assignment 2.

Loads MNIST, trains NaiveBayesClassifier and BayesNetClassifier, and reports
Accuracy / Macro Precision / Macro Recall / Macro F1 / Confusion Matrix for
each model, plus a few misclassified examples saved to figures/.

Usage:
    python main.py --data-dir assignment2-data/assignment2-data/mnist --alpha 1.0
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np

from naive_bayes import NaiveBayesClassifier
from bayes_net import BayesNetClassifier

# The course-provided mnist_loader.py lives next to the data files, not in
# this directory, so point sys.path at --data-dir before importing it.


def load_data(data_dir: Path):
    sys.path.insert(0, str(data_dir))
    from mnist_loader import load_mnist  # type: ignore

    X_train, y_train, X_test, y_test = load_mnist(data_dir)
    X_train = X_train.reshape(X_train.shape[0], -1)  # (60000, 784)
    X_test = X_test.reshape(X_test.shape[0], -1)      # (10000, 784)
    return X_train, y_train, X_test, y_test


def confusion_matrix(y_true, y_pred, n_classes=10) -> np.ndarray:
    cm = np.zeros((n_classes, n_classes), dtype=np.int64)
    for t, p in zip(y_true, y_pred):
        cm[t, p] += 1
    return cm


def macro_precision_recall_f1(cm: np.ndarray):
    n_classes = cm.shape[0]
    precisions, recalls, f1s = [], [], []
    for c in range(n_classes):
        tp = cm[c, c]
        fp = cm[:, c].sum() - tp
        fn = cm[c, :].sum() - tp
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (
            2 * precision * recall / (precision + recall)
            if (precision + recall) > 0
            else 0.0
        )
        precisions.append(precision)
        recalls.append(recall)
        f1s.append(f1)
    return float(np.mean(precisions)), float(np.mean(recalls)), float(np.mean(f1s))


def evaluate(name: str, y_true: np.ndarray, y_pred: np.ndarray, figures_dir: Path):
    accuracy = float(np.mean(y_true == y_pred))
    cm = confusion_matrix(y_true, y_pred)
    precision, recall, f1 = macro_precision_recall_f1(cm)

    print(f"\n=== {name} ===")
    print(f"Accuracy:        {accuracy:.4f}")
    print(f"Macro Precision: {precision:.4f}")
    print(f"Macro Recall:    {recall:.4f}")
    print(f"Macro F1:        {f1:.4f}")
    print("Confusion Matrix:")
    print(cm)

    _save_confusion_matrix_figure(cm, name, figures_dir)
    _find_most_confused_pair(cm, name)

    return {
        "accuracy": accuracy,
        "macro_precision": precision,
        "macro_recall": recall,
        "macro_f1": f1,
        "confusion_matrix": cm,
    }


def _save_confusion_matrix_figure(cm: np.ndarray, name: str, figures_dir: Path):
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not installed, skipping confusion matrix figure.")
        return

    figures_dir.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(6, 5))
    im = ax.imshow(cm, cmap="Blues")
    ax.set_xticks(range(10))
    ax.set_yticks(range(10))
    ax.set_xlabel("Predicted label")
    ax.set_ylabel("True label")
    ax.set_title(f"{name} confusion matrix")
    fig.colorbar(im, ax=ax)
    for i in range(10):
        for j in range(10):
            ax.text(j, i, cm[i, j], ha="center", va="center", fontsize=7)
    fig.tight_layout()
    out_path = figures_dir / f"confusion_matrix_{name.lower().replace(' ', '_')}.png"
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    print(f"Saved confusion matrix figure to {out_path}")


def _find_most_confused_pair(cm: np.ndarray, name: str):
    off_diag = cm.copy()
    np.fill_diagonal(off_diag, 0)
    i, j = np.unravel_index(np.argmax(off_diag), off_diag.shape)
    print(f"Most confused pair for {name}: true={i} predicted={j} ({off_diag[i, j]} cases)")


def save_misclassified_examples(
    X_test: np.ndarray,
    y_true: np.ndarray,
    y_pred: np.ndarray,
    name: str,
    figures_dir: Path,
    n_examples: int = 5,
):
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not installed, skipping misclassified examples figure.")
        return

    wrong_idx = np.where(y_true != y_pred)[0]
    if len(wrong_idx) == 0:
        print(f"No misclassified examples for {name}.")
        return

    chosen = wrong_idx[: min(n_examples, len(wrong_idx))]
    fig, axes = plt.subplots(1, len(chosen), figsize=(3 * len(chosen), 3))
    if len(chosen) == 1:
        axes = [axes]
    for ax, idx in zip(axes, chosen):
        ax.imshow(X_test[idx].reshape(28, 28), cmap="gray")
        ax.set_title(f"true={y_true[idx]} pred={y_pred[idx]}")
        ax.axis("off")
    fig.tight_layout()
    figures_dir.mkdir(parents=True, exist_ok=True)
    out_path = figures_dir / f"misclassified_{name.lower().replace(' ', '_')}.png"
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    print(f"Saved misclassified examples to {out_path}")


def main():
    parser = argparse.ArgumentParser(description="Train and evaluate Assignment 2 models.")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path("assignment2-data/assignment2-data/mnist"),
        help="Path to the directory containing the MNIST IDX files and mnist_loader.py",
    )
    parser.add_argument("--alpha", type=float, default=1.0, help="Smoothing coefficient")
    parser.add_argument(
        "--figures-dir", type=Path, default=Path("figures"), help="Where to save figures"
    )
    parser.add_argument(
        "--limit-train",
        type=int,
        default=None,
        help="Optional cap on the number of training samples (useful while debugging)",
    )
    args = parser.parse_args()

    print(f"Loading MNIST from {args.data_dir} ...")
    X_train, y_train, X_test, y_test = load_data(args.data_dir)
    if args.limit_train:
        X_train, y_train = X_train[: args.limit_train], y_train[: args.limit_train]
    print(f"Train: {X_train.shape}, {y_train.shape}  Test: {X_test.shape}, {y_test.shape}")

    results = {}

    print("\nTraining Naive Bayes ...")
    t0 = time.time()
    nb = NaiveBayesClassifier(alpha=args.alpha)
    nb.fit(X_train, y_train)
    nb_pred = nb.predict(X_test)
    print(f"Naive Bayes trained + predicted in {time.time() - t0:.1f}s")
    results["naive_bayes"] = evaluate("Naive Bayes", y_test, nb_pred, args.figures_dir)
    save_misclassified_examples(X_test, y_test, nb_pred, "Naive Bayes", args.figures_dir)

    print("\nTraining Bayesian Network ...")
    t0 = time.time()
    bn = BayesNetClassifier(alpha=args.alpha)
    bn.fit(X_train, y_train)
    bn_pred = bn.predict(X_test)
    print(f"Bayesian Network trained + predicted in {time.time() - t0:.1f}s")
    results["bayes_net"] = evaluate("Bayesian Network", y_test, bn_pred, args.figures_dir)
    save_misclassified_examples(X_test, y_test, bn_pred, "Bayesian Network", args.figures_dir)

    print("\n=== Summary ===")
    for model_name, metrics in results.items():
        print(
            f"{model_name}: accuracy={metrics['accuracy']:.4f} "
            f"macro_f1={metrics['macro_f1']:.4f}"
        )


if __name__ == "__main__":
    main()
