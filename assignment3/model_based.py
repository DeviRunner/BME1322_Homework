"""
BME1322 Assignment 3 - Part A: Model-Based RL (learn P/R from experience + Value Iteration)
=============================================================================================

Implements ModelBasedAgent per "Model-Based RL Protocol v1".

Design notes
------------
* Transition/reward models are estimated purely by counting from the given
  episodes (no access to the simulator's internal tables).
* For an unvisited (s, a) pair we fall back to a uniform distribution over
  all states for P_hat and 0.0 for R_hat. This keeps get_transition/
  get_reward well-defined everywhere and gives value iteration a neutral
  (non-informative) estimate to propagate through, rather than crashing or
  silently biasing toward any particular outcome. See report.md for the
  discussion required by the assignment.
* B1 is the environment's terminal state (severe hypoglycemia): ANY
  transition into B1 ends the episode right after that step, regardless of
  when it happens. B1 can still appear as a *current* state s in the data,
  but only at the very first step of an episode (when reset() happens to
  sample an initial glucose inside the B1 bin) -- it is never revisited
  later within an episode, since re-entering B1 immediately terminates.
  So we DO get real (s=B1, a, r, s', done) experience and estimate
  P_hat/R_hat for B1 from it like any other state.
  For value iteration we still fix V(B1) = 0 on every sweep instead of
  letting it float freely: whenever a transition's next_state is B1 the
  episode stops with no further reward, so "the value of being in B1
  after it has just been entered" is exactly 0 by construction -- the -10
  entry penalty is already paid by R(s,a) for the step that produced it,
  and gamma * V(B1) must not add anything more on top. Clamping V(B1) to 0
  makes that absorbing behaviour exact, while get_policy("B1") still uses
  the learned P_hat/R_hat for B1 (relevant for the rare case where an
  episode genuinely starts inside B1 and the agent must still choose an
  action).
"""

from typing import Dict, List, Optional


class ModelBasedAgent:
    """Model-Based RL Protocol v1 -- loaded and called by the course grader."""

    TERMINAL_STATE = "B1"

    def __init__(self, states: List[str], actions: List[str], gamma: float = 0.9, seed=None):
        self.states = list(states)
        self.actions = list(actions)
        self.gamma = gamma

        # counts: N_sa[s][a] = visit count, N_sas[s][a][s'] = transition count
        self.N_sa: Dict[str, Dict[str, int]] = {s: {a: 0 for a in self.actions} for s in self.states}
        self.N_sas: Dict[str, Dict[str, Dict[str, int]]] = {
            s: {a: {} for a in self.actions} for s in self.states
        }
        self.R_sum: Dict[str, Dict[str, float]] = {s: {a: 0.0 for a in self.actions} for s in self.states}

        # estimated model, filled in by learn_model()
        self.P_hat: Dict[str, Dict[str, Dict[str, float]]] = {
            s: {a: {} for a in self.actions} for s in self.states
        }
        self.R_hat: Dict[str, Dict[str, float]] = {s: {a: 0.0 for a in self.actions} for s in self.states}

        # value table, filled in by run_value_iteration()
        self.V: Dict[str, float] = {s: 0.0 for s in self.states}

    # ------------------------------------------------------------------ #
    # model estimation
    # ------------------------------------------------------------------ #
    def learn_model(self, episodes: list):
        """Estimate P_hat(s'|s,a) and R_hat(s,a) from experience by counting.

        :param episodes: list of episodes; each episode is a list of
            (state, action, reward, next_state, done) tuples.
        """
        for episode in episodes:
            for (s, a, r, s2, done) in episode:
                self.N_sa[s][a] += 1
                self.N_sas[s][a][s2] = self.N_sas[s][a].get(s2, 0) + 1
                self.R_sum[s][a] += r

        uniform_prob = 1.0 / len(self.states)
        for s in self.states:
            for a in self.actions:
                n = self.N_sa[s][a]
                if n == 0:
                    # never observed this (s,a): no information -> uniform
                    # transition and zero reward (documented above / in report.md)
                    self.P_hat[s][a] = {s2: uniform_prob for s2 in self.states}
                    self.R_hat[s][a] = 0.0
                else:
                    self.P_hat[s][a] = {
                        s2: count / n for s2, count in self.N_sas[s][a].items()
                    }
                    self.R_hat[s][a] = self.R_sum[s][a] / n

    # ------------------------------------------------------------------ #
    # planning
    # ------------------------------------------------------------------ #
    def _q_value(self, s: str, a: str, V: Dict[str, float]) -> float:
        return sum(
            p * (self.R_hat[s][a] + self.gamma * V[s2])
            for s2, p in self.P_hat[s][a].items()
        )

    def run_value_iteration(self, theta: float = 1e-4, max_iterations: int = 1000):
        """Synchronous-sweep value iteration on the learned P_hat/R_hat."""
        V = {s: 0.0 for s in self.states}
        for _ in range(max_iterations):
            new_V = {}
            delta = 0.0
            for s in self.states:
                if s == self.TERMINAL_STATE:
                    # absorbing: the entering reward for B1 is already paid
                    # by the transition that ended the episode, no future
                    # value accrues beyond that.
                    new_V[s] = 0.0
                    continue
                best_q = max(self._q_value(s, a, V) for a in self.actions)
                new_V[s] = best_q
                delta = max(delta, abs(new_V[s] - V[s]))
            V = new_V
            if delta < theta:
                break
        self.V = V

    # ------------------------------------------------------------------ #
    # accessors
    # ------------------------------------------------------------------ #
    def get_transition(self, state, action) -> dict:
        return dict(self.P_hat[state][action])

    def get_reward(self, state, action) -> float:
        return float(self.R_hat[state][action])

    def get_value(self, state) -> float:
        return float(self.V.get(state, 0.0))

    def get_policy(self, state):
        """Return argmax_a Q_hat(s,a); ties broken by the first action in self.actions.

        Uses the same formula for every state, including B1: self.V["B1"]
        is clamped to 0 by run_value_iteration (see module docstring), so
        this still reflects the learned P_hat/R_hat for acting out of B1
        in the rare case an episode starts there.
        """
        best_a: Optional[str] = None
        best_q = float("-inf")
        for a in self.actions:
            q = self._q_value(state, a, self.V)
            if q > best_q:
                best_q = q
                best_a = a
        return best_a

    def get_q_value(self, state, action) -> float:
        """Convenience accessor (not required by the protocol but used by main.py)."""
        return self._q_value(state, action, self.V)
