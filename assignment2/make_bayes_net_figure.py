"""Render the hand-designed Bayesian Network DAG to figures/bayes_net_structure.png.

Not part of the graded model code — a one-off plotting script for report.md.
Run: python make_bayes_net_figure.py
"""

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch

from bayes_net import NETWORK_STRUCTURE, FEATURE_NAMES

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei"]
plt.rcParams["axes.unicode_minus"] = False

# Manual layout: 3x3 grid nodes placed to mirror their spatial position in the
# image, aspect_ratio and n_holes placed off to the sides, Y at the top as root.
POS = {
    "Y": (5.0, 6.3),
    "grid_r0_c0": (1.5, 4.6), "grid_r0_c1": (5.0, 4.6), "grid_r0_c2": (8.5, 4.6),
    "grid_r1_c0": (1.5, 3.2), "grid_r1_c1": (5.0, 3.2), "grid_r1_c2": (8.5, 3.2),
    "grid_r2_c0": (1.5, 1.8), "grid_r2_c1": (5.0, 1.8), "grid_r2_c2": (8.5, 1.8),
    "aspect_ratio": (1.5, 0.3),
    "n_holes": (8.5, 0.3),
}

LABELS = {
    "Y": "Y\n(类别 0-9)",
    "grid_r0_c0": "grid_r0_c0\n左上密度",
    "grid_r0_c1": "grid_r0_c1\n上中密度",
    "grid_r0_c2": "grid_r0_c2\n右上密度",
    "grid_r1_c0": "grid_r1_c0\n左中密度",
    "grid_r1_c1": "grid_r1_c1\n正中密度",
    "grid_r1_c2": "grid_r1_c2\n右中密度",
    "grid_r2_c0": "grid_r2_c0\n左下密度",
    "grid_r2_c1": "grid_r2_c1\n下中密度",
    "grid_r2_c2": "grid_r2_c2\n右下密度",
    "aspect_ratio": "aspect_ratio\n宽高比",
    "n_holes": "n_holes\n洞数",
}

fig, ax = plt.subplots(figsize=(11, 8))
ax.set_xlim(0, 10)
ax.set_ylim(-0.6, 7.2)
ax.axis("off")
ax.set_title("小型贝叶斯网络结构 (Y 为根节点，隐含边用虚线表示)", fontsize=14)

NODE_W, NODE_H = 1.5, 0.75


def draw_node(name, color):
    x, y = POS[name]
    box = plt.Rectangle(
        (x - NODE_W / 2, y - NODE_H / 2), NODE_W, NODE_H,
        facecolor=color, edgecolor="black", linewidth=1.2, zorder=3,
    )
    ax.add_patch(box)
    ax.text(x, y, LABELS[name], ha="center", va="center", fontsize=9, zorder=4)


def draw_edge(src, dst, style="solid", color="black", rad=0.0):
    x1, y1 = POS[src]
    x2, y2 = POS[dst]
    # Shrink endpoints so the arrow starts/ends at the box border, not its center.
    arrow = FancyArrowPatch(
        (x1, y1), (x2, y2),
        connectionstyle=f"arc3,rad={rad}",
        arrowstyle="-|>", mutation_scale=14,
        linestyle=style, color=color, linewidth=1.3,
        shrinkA=22, shrinkB=22, zorder=2,
    )
    ax.add_patch(arrow)


# Implicit edges: Y -> every feature node (dashed, since they are not listed
# explicitly in NETWORK_STRUCTURE but are always present).
for name in FEATURE_NAMES:
    draw_edge("Y", name, style=(0, (4, 3)), color="gray")

# Explicit feature-feature edges from NETWORK_STRUCTURE.
for child, parents in NETWORK_STRUCTURE.items():
    for parent in parents:
        draw_edge(parent, child, style="solid", color="tab:red", rad=0.08)

draw_node("Y", "#ffd27f")
for name in FEATURE_NAMES:
    draw_node(name, "#bcdffb")

# Legend
ax.plot([], [], color="gray", linestyle=(0, (4, 3)), label="Y → 特征（隐含边，所有特征节点共有）")
ax.plot([], [], color="tab:red", linestyle="solid", label="特征 → 特征（手工设计的依赖边）")
ax.legend(loc="lower center", bbox_to_anchor=(0.5, -0.12), ncol=1, fontsize=10, frameon=False)

fig.tight_layout()
fig.savefig("figures/bayes_net_structure.png", dpi=160, bbox_inches="tight")
print("Saved figures/bayes_net_structure.png")
