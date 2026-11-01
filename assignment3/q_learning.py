"""
BME1322 Assignment 3 - Part B: Tabular Q-Learning
===================================================

Implements QLearningAgent per "Q-Learning Protocol v1".

The main task is offline batch learning: learn() walks the given episodes
in order and calls update() on every transition, with no action sampling.
The epsilon* parameters are only used by the additional online-exploration
experiment described in the report (main.py), not by learn()/update().
"""

from typing import Dict, List


class QLearningAgent:
    """Q-Learning Protocol v1 -- loaded and called by the course grader."""

    def __init__(self, states: List[str], actions: List[str], gamma: float = 0.9,
                 alpha: float = 0.5, epsilon: float = 0.3, epsilon_decay: float = 0.995,
                 epsilon_min: float = 0.05, seed=None):
        self.states = list(states)
        self.actions = list(actions)
        self.gamma = gamma
        self.alpha = alpha

        # only used by the optional online epsilon-greedy experiment
        self.epsilon = epsilon
        self.epsilon_decay = epsilon_decay
        self.epsilon_min = epsilon_min

        self.Q: Dict[str, Dict[str, float]] = {
            s: {a: 0.0 for a in self.actions} for s in self.states
        }

    # ------------------------------------------------------------------ #
    # offline batch learning (main task)
    # ------------------------------------------------------------------ #
    def learn(self, episodes: list, mode: str = "fixed"):
        """Sweep the given episodes in order, updating Q on every transition.

        mode is kept for interface consistency; the offline main task does
        not use an exploration rate (action sampling is not performed here).
        """
        for episode in episodes:
            for (s, a, r, s2, done) in episode:
                self.update(s, a, r, s2, done)

    def update(self, state, action, reward, next_state, done: bool):
        """Single tabular Q-Learning update; if done, target has no future term."""
        if done:
            target = reward
        else:
            target = reward + self.gamma * max(self.Q[next_state][a2] for a2 in self.actions)
        q_sa = self.Q[state][action]
        self.Q[state][action] = (1 - self.alpha) * q_sa + self.alpha * target

    # ------------------------------------------------------------------ #
    # accessors
    # ------------------------------------------------------------------ #
    def get_q_value(self, state, action) -> float:
        return float(self.Q[state][action])

    def get_policy(self, state):
        """Return the current greedy action (argmax over the Q-table row); ties -> first action."""
        best_a = None
        best_q = float("-inf")
        for a in self.actions:
            q = self.Q[state][a]
            if q > best_q:
                best_q = q
                best_a = a
        return best_a
