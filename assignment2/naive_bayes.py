"""Naive Bayes classifier for MNIST digit classification.

Assignment 2 — BME1322.

Design choice (Bernoulli Naive Bayes on binarized pixels):
    每个像素 x_i 被二值化为 0/1（pixel > 127 记为 1，即"有墨迹"）。
    给定类别 y，784 个像素相互条件独立，每个像素服从伯努利分布：
        P(x_i = 1 | y) = theta_{i,y}
        P(x_i = 0 | y) = 1 - theta_{i,y}
    theta_{i,y} 使用训练集中类别为 y 的样本估计，并用 Laplace (add-alpha)
    平滑避免零概率：
        theta_{i,y} = (count(x_i = 1, y) + alpha) / (count(y) + 2 * alpha)
    预测时使用对数概率，避免 784 项连乘下溢：
        log P(y | X) ~ log P(y) + sum_i [ x_i * log theta_{i,y}
                                           + (1 - x_i) * log(1 - theta_{i,y}) ]
    该求和在实现中被改写为两次矩阵乘法（X @ log(theta).T 以及
    (1-X) @ log(1-theta).T），从而避免对 784 个像素做 Python 级别的循环。

本实现不调用 sklearn.naive_bayes.* 或其他现成朴素贝叶斯实现。
"""

from __future__ import annotations

import numpy as np

# Binarization threshold: pixel > BINARIZE_THRESHOLD -> 1 ("ink"), else 0.
BINARIZE_THRESHOLD = 127


class NaiveBayesClassifier:
    """Naive Bayes Protocol v1 —— 课程评测程序将按此接口加载并调用你的模型。"""

    def __init__(self, alpha: float = 1.0):
        """
        :param alpha: 平滑系数。默认为 1.0，对应 Laplace smoothing。
        """
        self.alpha = alpha

        # Parameters learned in fit(), used in predict():
        self.classes_: np.ndarray | None = None  # shape (n_classes,)
        self.log_prior_: np.ndarray | None = None  # shape (n_classes,)
        # log P(x_i = 1 | y) and log P(x_i = 0 | y), each shape (n_classes, 784)
        self.log_prob_1_: np.ndarray | None = None
        self.log_prob_0_: np.ndarray | None = None

    def _preprocess(self, X: np.ndarray) -> np.ndarray:
        """将原始 0-255 像素值二值化为 0/1。

        :param X: shape 为 (n_samples, 784) 的原始像素矩阵。
        :return: shape 与 X 相同的 0/1 矩阵（float64）。
        """
        X = np.asarray(X, dtype=np.float64)
        return (X > BINARIZE_THRESHOLD).astype(np.float64)

    def fit(self, X, y):
        """
        使用训练数据训练模型。
        :param X: shape 为 (n_samples, 784) 的图像特征矩阵。
        :param y: shape 为 (n_samples,) 的数字标签，取值为 0-9。
        :return: 返回 self。
        """
        X_bin = self._preprocess(np.asarray(X))
        y = np.asarray(y)

        self.classes_ = np.unique(y)
        n_classes = len(self.classes_)
        n_samples, n_features = X_bin.shape

        self.log_prior_ = np.zeros(n_classes, dtype=np.float64)
        self.log_prob_1_ = np.zeros((n_classes, n_features), dtype=np.float64)
        self.log_prob_0_ = np.zeros((n_classes, n_features), dtype=np.float64)

        for idx, c in enumerate(self.classes_):
            X_c = X_bin[y == c]
            n_c = X_c.shape[0]

            # Prior: P(y = c) = n_c / n_samples
            self.log_prior_[idx] = np.log(n_c / n_samples)

            # Likelihood with Laplace (add-alpha) smoothing.
            count_1 = X_c.sum(axis=0)  # number of samples with x_i = 1, for each pixel
            theta = (count_1 + self.alpha) / (n_c + 2 * self.alpha)
            theta = np.clip(theta, 1e-12, 1 - 1e-12)  # numerical safety

            self.log_prob_1_[idx] = np.log(theta)
            self.log_prob_0_[idx] = np.log(1.0 - theta)

        return self

    def predict_proba(self, X):
        """返回每个类别对应的对数联合概率（未归一化）。

        :param X: shape 为 (n_samples, 784) 的图像特征矩阵。
        :return: shape 为 (n_samples, n_classes) 的对数联合概率矩阵。
        """
        if self.log_prior_ is None:
            raise RuntimeError("Model has not been fit yet. Call fit(X, y) first.")

        X_bin = self._preprocess(np.asarray(X))

        # log P(y) + sum_i [ x_i * log P(x_i=1|y) + (1-x_i) * log P(x_i=0|y) ]
        # Vectorized over all samples and classes via two matrix multiplications.
        scores = (
            X_bin @ self.log_prob_1_.T
            + (1.0 - X_bin) @ self.log_prob_0_.T
            + self.log_prior_[np.newaxis, :]
        )
        return scores

    def predict(self, X):
        """
        预测输入图像的数字类别。
        :param X: shape 为 (n_samples, 784) 的图像特征矩阵。
        :return: shape 为 (n_samples,) 的预测标签数组。
        """
        scores = self.predict_proba(X)
        return self.classes_[np.argmax(scores, axis=1)]


if __name__ == "__main__":
    # Quick smoke test on random data; real training happens via main.py.
    rng = np.random.default_rng(0)
    X_dummy = rng.integers(0, 256, size=(200, 784))
    y_dummy = rng.integers(0, 10, size=200)
    clf = NaiveBayesClassifier(alpha=1.0)
    clf.fit(X_dummy, y_dummy)
    preds = clf.predict(X_dummy)
    print(preds[:20])
    print("train accuracy on random data (expect ~chance):", np.mean(preds == y_dummy))
