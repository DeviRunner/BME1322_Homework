"""
BME1322 Assignment 3 - Experiment entry point
================================================

Reproduces every table/figure referenced in report.md:
  1. Part A: model estimation, visit-count histogram, policy/value table,
     500-episode evaluation, data-size ablation (500/1000/2000 episodes).
  2. Part B: Q-table, greedy policy table, 500-episode evaluation, online
     epsilon-greedy experiment (fixed vs decaying epsilon, 5 seeds).
  3. Cross comparison: per-state policy agreement, performance comparison.

Run from the directory that *contains* assignment3/ (one level above this
file), e.g.:

    cd ..
    python assignment3/main.py

so that `import glucose_env` resolves to the course-provided simulator
placed alongside assignment3/.
"""

import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

# make sure both "glucose_env" (sibling to assignment3/) and the local
# assignment3 modules are importable regardless of the cwd this is run from
THIS_DIR = os.path.dirname(os.path.abspath(__file__))
PARENT_DIR = os.path.dirname(THIS_DIR)
for p in (THIS_DIR, PARENT_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from glucose_env import GlucoseEnv, STATE_NAMES, ACTION_NAMES, collect_random_episodes  # noqa: E402

from model_based import ModelBasedAgent  # noqa: E402
from q_learning import QLearningAgent  # noqa: E402

FIGDIR = os.path.join(THIS_DIR, "figures")
os.makedirs(FIGDIR, exist_ok=True)

GAMMA = 0.9
N_EPISODES = 2000
DATA_SEED = 2026
EVAL_EPISODES = 500
EVAL_SEED_BASE = 10_000
NON_TERMINAL_STATES = [s for s in STATE_NAMES if s != "B1"]


# ---------------------------------------------------------------------- #
# evaluation helper (shared by Part A / Part B)
# ---------------------------------------------------------------------- #
def evaluate_policy(agent, n_episodes=EVAL_EPISODES, seed_base=EVAL_SEED_BASE):
    returns = []
    b3_steps = 0
    total_steps = 0
    terminations = 0
    for i in range(n_episodes):
        env = GlucoseEnv(seed=seed_base + i)
        s = env.reset()
        done = False
        ep_return = 0.0
        while not done:
            a = agent.get_policy(s)
            s2, r, done, info = env.step(a)
            ep_return += r  # undiscounted cumulative return
            total_steps += 1
            if s2 == "B3":
                b3_steps += 1
            if done and s2 == "B1":
                terminations += 1
            s = s2
        returns.append(ep_return)
    avg_return = float(np.mean(returns))
    b3_fraction = b3_steps / total_steps if total_steps else 0.0
    termination_rate = terminations / n_episodes
    return {
        "avg_return": avg_return,
        "b3_fraction": b3_fraction,
        "termination_rate": termination_rate,
        "returns": returns,
    }


def policy_table(agent, states=STATE_NAMES):
    return {s: agent.get_policy(s) for s in states}


# ---------------------------------------------------------------------- #
# Part A
# ---------------------------------------------------------------------- #
def run_part_a(episodes):
    agent = ModelBasedAgent(states=list(STATE_NAMES), actions=list(ACTION_NAMES), gamma=GAMMA)
    agent.learn_model(episodes)
    agent.run_value_iteration(theta=1e-4, max_iterations=1000)

    visit_counts = {
        f"{s}-{a}": agent.N_sa[s][a] for s in STATE_NAMES for a in ACTION_NAMES
    }

    plt.figure(figsize=(14, 5))
    labels = list(visit_counts.keys())
    values = list(visit_counts.values())
    plt.bar(range(len(labels)), values)
    plt.xticks(range(len(labels)), labels, rotation=90, fontsize=7)
    plt.ylabel("visit count N(s,a)")
    plt.title("Part A: (s,a) visit-count distribution (2000-episode dataset)")
    plt.tight_layout()
    plt.savefig(os.path.join(FIGDIR, "part_a_visit_counts.png"), dpi=150)
    plt.close()

    policy = policy_table(agent)
    values_table = {s: agent.get_value(s) for s in STATE_NAMES}
    eval_result = evaluate_policy(agent)

    return {
        "agent": agent,
        "visit_counts": visit_counts,
        "policy": policy,
        "values": values_table,
        "eval": eval_result,
    }


def run_part_a_ablation(all_episodes):
    sizes = [500, 1000, 2000]
    rows = []
    for n in sizes:
        subset = all_episodes[:n]
        agent = ModelBasedAgent(states=list(STATE_NAMES), actions=list(ACTION_NAMES), gamma=GAMMA)
        agent.learn_model(subset)
        agent.run_value_iteration(theta=1e-4, max_iterations=1000)
        res = evaluate_policy(agent, seed_base=EVAL_SEED_BASE + 50_000)
        rows.append({"n_episodes": n, **{k: v for k, v in res.items() if k != "returns"}})

    plt.figure(figsize=(6, 4))
    xs = [r["n_episodes"] for r in rows]
    plt.plot(xs, [r["avg_return"] for r in rows], marker="o", label="avg return")
    plt.xlabel("# training episodes")
    plt.ylabel("avg undiscounted return (500 eval episodes)")
    plt.title("Part A: data-size ablation")
    plt.legend()
    plt.tight_layout()
    plt.savefig(os.path.join(FIGDIR, "part_a_ablation.png"), dpi=150)
    plt.close()

    return rows


# ---------------------------------------------------------------------- #
# Part B
# ---------------------------------------------------------------------- #
def run_part_b(episodes):
    agent = QLearningAgent(states=list(STATE_NAMES), actions=list(ACTION_NAMES),
                            gamma=GAMMA, alpha=0.5)
    agent.learn(episodes, mode="fixed")

    q_table = {s: {a: agent.get_q_value(s, a) for a in ACTION_NAMES} for s in STATE_NAMES}
    policy = policy_table(agent)
    eval_result = evaluate_policy(agent)

    return {
        "agent": agent,
        "q_table": q_table,
        "policy": policy,
        "eval": eval_result,
    }


def moving_average(x, window=50):
    x = np.asarray(x, dtype=float)
    if len(x) < window:
        return x
    c = np.cumsum(np.insert(x, 0, 0.0))
    return (c[window:] - c[:-window]) / window


def run_online_epsilon_experiment(n_episodes=1500, seeds=(0, 1, 2, 3, 4)):
    """Additional report-only experiment: online epsilon-greedy Q-learning,
    fixed epsilon=0.3 vs decaying epsilon (eps0=0.3, decay=0.995, min=0.05)."""
    results = {"fixed": [], "decay": []}

    for mode in ("fixed", "decay"):
        for seed in seeds:
            rng = np.random.RandomState(seed)
            agent = QLearningAgent(states=list(STATE_NAMES), actions=list(ACTION_NAMES),
                                    gamma=GAMMA, alpha=0.5, epsilon=0.3,
                                    epsilon_decay=0.995, epsilon_min=0.05)
            eps = 0.3
            episode_returns = []
            for ep in range(n_episodes):
                env = GlucoseEnv(seed=1_000_000 + seed * 100_000 + ep)
                s = env.reset()
                done = False
                ep_return = 0.0
                while not done:
                    if rng.rand() < eps:
                        a = ACTION_NAMES[rng.randint(len(ACTION_NAMES))]
                    else:
                        a = agent.get_policy(s)
                    s2, r, done, _ = env.step(a)
                    agent.update(s, a, r, s2, done)
                    ep_return += r
                    s = s2
                episode_returns.append(ep_return)
                if mode == "decay":
                    eps = max(agent.epsilon_min, eps * agent.epsilon_decay)
            results[mode].append(episode_returns)

    plt.figure(figsize=(7, 5))
    for mode, style in (("fixed", "-"), ("decay", "--")):
        curves = np.array(results[mode])  # (n_seeds, n_episodes)
        smoothed = np.array([moving_average(c, window=50) for c in curves])
        mean_curve = smoothed.mean(axis=0)
        std_curve = smoothed.std(axis=0)
        xs = np.arange(len(mean_curve))
        plt.plot(xs, mean_curve, style, label=f"epsilon {mode}")
        plt.fill_between(xs, mean_curve - std_curve, mean_curve + std_curve, alpha=0.2)
    plt.xlabel("episode (after 50-window smoothing)")
    plt.ylabel("undiscounted episode return")
    plt.title("Part B: online Q-learning, fixed vs decaying epsilon (5 seeds)")
    plt.legend()
    plt.tight_layout()
    plt.savefig(os.path.join(FIGDIR, "part_b_epsilon_curves.png"), dpi=150)
    plt.close()

    return results


# ---------------------------------------------------------------------- #
# Part B -- additional, report-only ablations (do NOT change the
# submitted QLearningAgent/learn() semantics; these only call the public
# protocol methods learn()/update() multiple times from main.py, so the
# graded q_learning.py file itself still does exactly one sequential pass
# per learn() call, as the protocol specifies).
# ---------------------------------------------------------------------- #
def run_qlearning_epoch_ablation(episodes, epoch_counts=(1, 2, 3, 5, 10), alpha=0.5):
    """How much does sweeping the SAME fixed dataset multiple times help?

    Single-pass tabular Q-learning over a batch of episodes only propagates
    a reward one step backward per pass (the bootstrap target for an early
    transition uses Q(s') values that later transitions in the same pass
    have not updated yet). Re-sweeping the same fixed data (still no new
    environment interaction, still the unmodified update() rule) lets value
    information propagate further back along each trajectory.
    """
    rows = []
    for n_epochs in epoch_counts:
        agent = QLearningAgent(states=list(STATE_NAMES), actions=list(ACTION_NAMES),
                                gamma=GAMMA, alpha=alpha)
        for _ in range(n_epochs):
            agent.learn(episodes, mode="fixed")
        res = evaluate_policy(agent, seed_base=EVAL_SEED_BASE + 70_000)
        rows.append({"n_epochs": n_epochs, **{k: v for k, v in res.items() if k != "returns"}})

    plt.figure(figsize=(6, 4))
    xs = [r["n_epochs"] for r in rows]
    plt.plot(xs, [r["avg_return"] for r in rows], marker="o")
    plt.xlabel("# sweeps over the fixed 2000-episode dataset")
    plt.ylabel("avg undiscounted return (500 eval episodes)")
    plt.title("Part B (extra): Q-learning, repeated sweeps over the same data")
    plt.tight_layout()
    plt.savefig(os.path.join(FIGDIR, "part_b_epoch_ablation.png"), dpi=150)
    plt.close()

    return rows


def run_qlearning_alpha_ablation(episodes, alphas=(0.1, 0.3, 0.5, 0.7, 0.9)):
    """Sweep the learning rate alpha (an officially exposed constructor
    parameter) over the single-pass offline main task, and report how it
    affects evaluated performance."""
    rows = []
    for alpha in alphas:
        agent = QLearningAgent(states=list(STATE_NAMES), actions=list(ACTION_NAMES),
                                gamma=GAMMA, alpha=alpha)
        agent.learn(episodes, mode="fixed")
        res = evaluate_policy(agent, seed_base=EVAL_SEED_BASE + 80_000)
        rows.append({"alpha": alpha, **{k: v for k, v in res.items() if k != "returns"}})

    plt.figure(figsize=(6, 4))
    xs = [r["alpha"] for r in rows]
    plt.plot(xs, [r["avg_return"] for r in rows], marker="o")
    plt.xlabel("alpha (learning rate)")
    plt.ylabel("avg undiscounted return (500 eval episodes)")
    plt.title("Part B (extra): single-pass Q-learning, alpha sweep")
    plt.tight_layout()
    plt.savefig(os.path.join(FIGDIR, "part_b_alpha_ablation.png"), dpi=150)
    plt.close()

    return rows


# ---------------------------------------------------------------------- #
# cross comparison
# ---------------------------------------------------------------------- #
def compare_policies(policy_a, policy_b):
    agree = sum(1 for s in NON_TERMINAL_STATES if policy_a[s] == policy_b[s])
    rate = agree / len(NON_TERMINAL_STATES)
    diffs = {s: (policy_a[s], policy_b[s]) for s in NON_TERMINAL_STATES if policy_a[s] != policy_b[s]}
    return rate, diffs


def plot_performance_comparison(eval_a, eval_b):
    metrics = ["avg_return", "b3_fraction", "termination_rate"]
    labels = ["avg return", "B3 fraction", "B1 termination rate"]
    a_vals = [eval_a[m] for m in metrics]
    b_vals = [eval_b[m] for m in metrics]

    fig, axes = plt.subplots(1, 3, figsize=(12, 4))
    for ax, label, av, bv in zip(axes, labels, a_vals, b_vals):
        ax.bar(["Model-Based", "Q-Learning"], [av, bv], color=["#4C72B0", "#DD8452"])
        ax.set_title(label)
    plt.tight_layout()
    plt.savefig(os.path.join(FIGDIR, "performance_comparison.png"), dpi=150)
    plt.close()


# ---------------------------------------------------------------------- #
# main
# ---------------------------------------------------------------------- #
def main():
    print(f"Collecting unified dataset: {N_EPISODES} episodes (seed={DATA_SEED}) ...")
    episodes = collect_random_episodes(n_episodes=N_EPISODES, seed=DATA_SEED)

    print("Running Part A (model-based)...")
    part_a = run_part_a(episodes)
    print("  avg_return={avg_return:.3f} b3_fraction={b3_fraction:.3f} "
          "termination_rate={termination_rate:.3f}".format(**part_a["eval"]))

    print("Running Part A data-size ablation...")
    ablation = run_part_a_ablation(episodes)
    for row in ablation:
        print(f"  n={row['n_episodes']:>4}: avg_return={row['avg_return']:.3f} "
              f"b3_fraction={row['b3_fraction']:.3f} termination_rate={row['termination_rate']:.3f}")

    print("Running Part B (Q-learning)...")
    part_b = run_part_b(episodes)
    print("  avg_return={avg_return:.3f} b3_fraction={b3_fraction:.3f} "
          "termination_rate={termination_rate:.3f}".format(**part_b["eval"]))

    print("Running Part B online epsilon-greedy experiment (this can take a while)...")
    run_online_epsilon_experiment()

    print("Running Part B extra ablation: repeated sweeps over fixed data...")
    epoch_ablation = run_qlearning_epoch_ablation(episodes)
    for row in epoch_ablation:
        print(f"  epochs={row['n_epochs']:>2}: avg_return={row['avg_return']:.3f} "
              f"b3_fraction={row['b3_fraction']:.3f} termination_rate={row['termination_rate']:.3f}")

    print("Running Part B extra ablation: alpha sweep (single pass)...")
    alpha_ablation = run_qlearning_alpha_ablation(episodes)
    for row in alpha_ablation:
        print(f"  alpha={row['alpha']:.1f}: avg_return={row['avg_return']:.3f} "
              f"b3_fraction={row['b3_fraction']:.3f} termination_rate={row['termination_rate']:.3f}")

    print("Comparing Part A vs Part B policies...")
    rate, diffs = compare_policies(part_a["policy"], part_b["policy"])
    print(f"  policy agreement on non-terminal states: {rate:.2%}")
    print(f"  disagreements: {diffs}")

    plot_performance_comparison(part_a["eval"], part_b["eval"])

    summary = {
        "part_a": {
            "policy": part_a["policy"],
            "values": part_a["values"],
            "visit_counts": part_a["visit_counts"],
            "eval": {k: v for k, v in part_a["eval"].items() if k != "returns"},
            "ablation": ablation,
        },
        "part_b": {
            "policy": part_b["policy"],
            "q_table": part_b["q_table"],
            "eval": {k: v for k, v in part_b["eval"].items() if k != "returns"},
            "epoch_ablation": epoch_ablation,
            "alpha_ablation": alpha_ablation,
        },
        "comparison": {
            "agreement_rate": rate,
            "disagreements": diffs,
        },
    }
    out_path = os.path.join(THIS_DIR, "results_summary.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print(f"\nSaved summary to {out_path}")
    print(f"Figures saved to {FIGDIR}")


if __name__ == "__main__":
    main()
