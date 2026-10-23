"""Small hand-designed Bayesian Network classifier for MNIST digit classification.

Assignment 2 — BME1322.

特征设计（11 个离散特征）：
    - grid_r{i}_c{j}（i, j in 0,1,2）：图像划分为 3x3 网格后，每个格子内的墨迹密度
      （zoning 特征，比大区域密度更细粒度，是数字识别中常用的经典特征），每个离散为
      4 档（0-3）。
    - aspect_ratio：笔画外接矩形的宽高比，离散为 4 档（0-3）。
    - n_holes：数字笔画围成的"洞"的数量（背景中不与图像边框相连的连通区域个数，
      4-邻接），用于区分 0/6/8/9（有洞）与 1/7（无洞）等，离散为 4 档（0, 1, 2, 3+）。

    曾经尝试过把以下两个特征作为第 12 个特征加入，但实测对 Accuracy 的提升都在
    噪声范围内（<0.1 个百分点），诊断后判断是 MNIST 已做过尺寸/位置归一化、数字
    本身被居中缩放到画布中，导致"全局朝向/重心位置"类特征在各类别间几乎没有区分
    力，因此均已撤回，不包含在最终版本中（详见 report.md §5.1 讨论）：
        - dominant_orientation：Sobel 梯度主方向（水平/竖直/对角）。
        - centroid_v_offset：墨迹质心相对竖直中心的偏移。

所有连续特征均使用训练集上预先计算好的分位数（25% / 50% / 75%）作为离散化阈值，
而不是随意选取的固定值，以保证四个桶内样本数大致均衡（阈值见 _GRID_THRESHOLDS /
_ASPECT_THRESHOLDS，为预先离线计算后硬编码的常量，extract_features 本身仍是不依赖
任何已训练状态的纯函数）。

网络结构设计：
    类别节点 Y 是整个网络的根节点，是每个特征节点的父节点之一（隐含，不在
    NETWORK_STRUCTURE 中列出）。在此基础上，4 条额外的有向边刻画空间相邻网格
    之间、以及网格密度与洞数之间的局部相关性：
        grid_r0_c1 -> grid_r1_c1 -> grid_r2_c1   （纵向中列密度的连锁依赖）
        grid_r1_c0 -> grid_r1_c2                 （横向中行左右两格的依赖）
        grid_r1_c1 -> n_holes                    （中心是否镂空和洞数强相关）
    其余特征只依赖 Y。每个特征节点的父节点数量（含 Y）不超过 2，满足作业要求；
    特征之间共有 4 条有向边（不少于要求的 2 条）。

联合分布分解：
    P(y, F_1, ..., F_k) = P(y) * prod_i P(F_i | Parents(F_i), y)
其中 Parents(F_i) 为 NETWORK_STRUCTURE 中记录的特征父节点（可能为空）。

本实现不使用 pgmpy、bnlearn 或其他现成贝叶斯网络库，不使用自动结构学习算法。
"""

from __future__ import annotations

import numpy as np

IMG_SIZE = 28
GRID = 3  # 3x3 zoning grid


# ---------------------------------------------------------------------------
# Feature extraction
# ---------------------------------------------------------------------------

def _grid_bounds():
    """Row/column cut points for a 3x3 grid over a 28x28 image: [0, 9, 18, 28]."""
    edges = [round(i * IMG_SIZE / GRID) for i in range(GRID + 1)]
    return edges


def _grid_density(mask: np.ndarray) -> np.ndarray:
    """3x3 zoning 密度特征。

    :param mask: shape (n, 28, 28) 的 0/1 墨迹掩码。
    :return: shape (n, 9) 的密度矩阵，按行优先顺序排列 (r0c0, r0c1, r0c2, r1c0, ...)。
    """
    edges = _grid_bounds()
    n = mask.shape[0]
    densities = np.zeros((n, GRID * GRID))
    k = 0
    for i in range(GRID):
        for j in range(GRID):
            r0, r1 = edges[i], edges[i + 1]
            c0, c1 = edges[j], edges[j + 1]
            region = mask[:, r0:r1, c0:c1]
            densities[:, k] = region.reshape(n, -1).mean(axis=1)
            k += 1
    return densities


def _bounding_box_aspect_ratio(mask: np.ndarray) -> np.ndarray:
    """宽高比 = (外接矩形宽度) / (外接矩形高度)，无墨迹时记为 1.0。"""
    n = mask.shape[0]
    ratios = np.ones(n, dtype=np.float64)
    for i in range(n):
        rows = np.any(mask[i], axis=1)
        cols = np.any(mask[i], axis=0)
        if not rows.any():
            continue  # blank image, keep default ratio 1.0
        r_idx = np.where(rows)[0]
        c_idx = np.where(cols)[0]
        height = r_idx[-1] - r_idx[0] + 1
        width = c_idx[-1] - c_idx[0] + 1
        ratios[i] = width / height
    return ratios


def _count_holes(mask: np.ndarray) -> np.ndarray:
    """数字笔画围成的洞的数量：背景（非墨迹像素）中不与图像边框相连的 4-邻接
    连通区域个数。纯 Python/NumPy 实现，不依赖 scipy。"""
    n = mask.shape[0]
    counts = np.zeros(n, dtype=np.int64)
    for i in range(n):
        bg = mask[i] == 0  # background pixels
        visited = np.zeros_like(bg, dtype=bool)

        def flood(r0, c0):
            stack = [(r0, c0)]
            visited[r0, c0] = True
            touches_border = False
            while stack:
                rr, cc = stack.pop()
                if rr == 0 or rr == IMG_SIZE - 1 or cc == 0 or cc == IMG_SIZE - 1:
                    touches_border = True
                for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nr, nc = rr + dr, cc + dc
                    if (
                        0 <= nr < IMG_SIZE
                        and 0 <= nc < IMG_SIZE
                        and bg[nr, nc]
                        and not visited[nr, nc]
                    ):
                        visited[nr, nc] = True
                        stack.append((nr, nc))
            return touches_border

        n_holes = 0
        for r in range(IMG_SIZE):
            for c in range(IMG_SIZE):
                if bg[r, c] and not visited[r, c]:
                    is_border_region = flood(r, c)
                    if not is_border_region:
                        n_holes += 1
        counts[i] = n_holes
    return counts


def _discretize_quantile(values: np.ndarray, thresholds) -> np.ndarray:
    """按预先给定的分位数阈值离散化为 len(thresholds)+1 档（0 ... len(thresholds)）。"""
    return np.digitize(values, thresholds).astype(np.int64)


# Discretization thresholds below were computed once offline from the 60,000
# training images, then hardcoded here so extract_features() stays a pure,
# stateless function with no dependency on a fitted model. Grid-cell density
# has a large point mass at exactly 0 (~33% of cells are empty), so its first
# threshold is a tiny epsilon to give "empty" its own bin, with the remaining
# two cut points at the 33rd/66th percentiles of the *nonzero* density values;
# aspect_ratio uses the 25th/50th/75th percentiles of its pooled distribution.
# See the calibration note in report.md (§3.1 特征选择) for how these were derived.
_GRID_THRESHOLDS = (1e-9, 0.0988, 0.2222)  # pooled 3x3 grid-cell ink density, in [0, 1]
_ASPECT_THRESHOLDS = (0.6, 0.75, 0.9)      # bounding-box width / height
_HOLE_THRESHOLDS = (0.5, 1.5, 2.5)         # hole count, typically 0-2

GRID_FEATURE_NAMES = [f"grid_r{i}_c{j}" for i in range(GRID) for j in range(GRID)]


def extract_features(X):
    """从原始 784 维图像中提取 11 个离散特征：9 个 3x3 网格密度 + 宽高比 + 洞数。

    :param X: shape 为 (n_samples, 784) 的原始图像特征矩阵（像素值 0-255）。
    :return: shape 为 (n_samples, 11) 的离散特征矩阵（每列取值 {0, 1, 2, 3}）。
    """
    X = np.asarray(X, dtype=np.float64)
    n = X.shape[0]
    imgs = X.reshape(n, IMG_SIZE, IMG_SIZE)
    mask = (imgs > 127).astype(np.float64)  # binarized ink mask, reused by all features

    grid_d = _grid_density(mask)  # (n, 9)
    aspect = _bounding_box_aspect_ratio(mask)
    n_holes = _count_holes(mask)

    grid_bins = [_discretize_quantile(grid_d[:, k], _GRID_THRESHOLDS) for k in range(9)]
    aspect_bins = _discretize_quantile(aspect, _ASPECT_THRESHOLDS)
    hole_bins = _discretize_quantile(n_holes.astype(np.float64), _HOLE_THRESHOLDS)

    features = np.stack(grid_bins + [aspect_bins, hole_bins], axis=1)
    return features


# ---------------------------------------------------------------------------
# Hand-designed DAG structure
# ---------------------------------------------------------------------------

# NETWORK_STRUCTURE maps each feature's name to the list of its *feature*
# parents. The class node Y is an implicit additional parent of every
# feature node (Y is the root of the whole network), so a node listed with
# one feature parent here effectively has 2 parents in total (Y + that
# feature), matching the "at most 2 parents per node" requirement.
NETWORK_STRUCTURE: dict[str, list[str]] = {
    "grid_r0_c0": [],
    "grid_r0_c1": [],
    "grid_r0_c2": [],
    "grid_r1_c0": [],
    "grid_r1_c1": ["grid_r0_c1"],
    "grid_r1_c2": ["grid_r1_c0"],
    "grid_r2_c0": [],
    "grid_r2_c1": ["grid_r1_c1"],
    "grid_r2_c2": [],
    "aspect_ratio": [],
    "n_holes": ["grid_r1_c1"],
}

FEATURE_NAMES: list[str] = GRID_FEATURE_NAMES + ["aspect_ratio", "n_holes"]
assert FEATURE_NAMES == list(NETWORK_STRUCTURE.keys())
_FEATURE_INDEX: dict[str, int] = {name: i for i, name in enumerate(FEATURE_NAMES)}

# Number of discrete values (bins) each feature takes: all 4 here, but the
# code below does not assume a single global bin count so this is easy to
# change per-feature if needed.
FEATURE_BINS: dict[str, int] = {name: 4 for name in FEATURE_NAMES}


class BayesNetClassifier:
    """Small Bayesian Network Protocol v1 —— 课程评测程序将按此接口加载并调用你的模型。"""

    def __init__(self, alpha: float = 1.0):
        """
        :param alpha: 平滑系数。默认为 1.0，对应 Laplace smoothing。
        """
        self.alpha = alpha

        self.classes_: np.ndarray | None = None
        self.log_prior_: np.ndarray | None = None  # P(y), shape (n_classes,)
        # cpts_[feature_name] = log P(F_i | feature_parents, y), a NumPy array of
        # shape (FEATURE_BINS[F_i],) + (FEATURE_BINS[parent],) * len(parents) + (n_classes,).
        self.cpts_: dict[str, np.ndarray] | None = None

    def fit(self, X, y):
        """
        使用训练数据训练贝叶斯网络。
        :param X: shape 为 (n_samples, 784) 的原始图像特征矩阵。
        :param y: shape 为 (n_samples,) 的数字标签，取值为 0-9。
        :return: 返回 self。
        """
        F = extract_features(np.asarray(X))  # (n_samples, n_features), values in {0,1,2,3}
        y = np.asarray(y)

        self.classes_ = np.unique(y)
        n_classes = len(self.classes_)
        n_samples = F.shape[0]

        # y_idx maps label values to 0..n_classes-1 positions (labels are 0-9 already,
        # but this keeps the code correct even if classes_ is not a contiguous range).
        class_to_idx = {c: i for i, c in enumerate(self.classes_)}
        y_idx = np.array([class_to_idx[v] for v in y])

        self.log_prior_ = np.log(
            np.array([(y_idx == c).sum() for c in range(n_classes)], dtype=np.float64)
            / n_samples
        )

        self.cpts_ = {}
        for name in FEATURE_NAMES:
            parents = NETWORK_STRUCTURE[name]
            f_idx = _FEATURE_INDEX[name]
            parent_idx = [_FEATURE_INDEX[p] for p in parents]

            table_shape = (
                (FEATURE_BINS[name],)
                + tuple(FEATURE_BINS[p] for p in parents)
                + (n_classes,)
            )
            counts = np.zeros(table_shape, dtype=np.float64)

            index = (F[:, f_idx],) + tuple(F[:, p] for p in parent_idx) + (y_idx,)
            np.add.at(counts, index, 1.0)

            # Normalize over the feature-value axis (axis 0) -> CPT shape stays the same.
            denom = counts.sum(axis=0, keepdims=True) + self.alpha * FEATURE_BINS[name]
            cpt = (counts + self.alpha) / denom
            self.cpts_[name] = np.log(cpt)

        return self

    def predict_proba(self, X):
        """返回每个类别对应的对数联合概率 log P(y, F_1, ..., F_k)。

        :param X: shape 为 (n_samples, 784) 的原始图像特征矩阵。
        :return: shape 为 (n_samples, n_classes) 的对数联合概率矩阵。
        """
        if self.log_prior_ is None:
            raise RuntimeError("Model has not been fit yet. Call fit(X, y) first.")

        F = extract_features(np.asarray(X))
        n_samples = F.shape[0]

        scores = np.tile(self.log_prior_, (n_samples, 1))  # (n_samples, n_classes)

        for name in FEATURE_NAMES:
            parents = NETWORK_STRUCTURE[name]
            f_idx = _FEATURE_INDEX[name]
            parent_idx = [_FEATURE_INDEX[p] for p in parents]

            log_cpt = self.cpts_[name]
            index = (F[:, f_idx],) + tuple(F[:, p] for p in parent_idx) + (slice(None),)
            # log_cpt[index] has shape (n_samples, n_classes): advanced indices
            # (all integer arrays of shape (n_samples,)) broadcast together and
            # the trailing slice keeps the class axis intact.
            scores += log_cpt[index]

        return scores

    def predict(self, X):
        """
        预测输入图像的数字类别。
        :param X: shape 为 (n_samples, 784) 的原始图像特征矩阵。
        :return: shape 为 (n_samples,) 的预测标签数组。
        """
        scores = self.predict_proba(X)
        return self.classes_[np.argmax(scores, axis=1)]


if __name__ == "__main__":
    rng = np.random.default_rng(0)
    X_dummy = rng.integers(0, 256, size=(50, 784))
    y_dummy = rng.integers(0, 10, size=50)
    clf = BayesNetClassifier(alpha=1.0)
    clf.fit(X_dummy, y_dummy)
    preds = clf.predict(X_dummy)
    print(preds[:20])
