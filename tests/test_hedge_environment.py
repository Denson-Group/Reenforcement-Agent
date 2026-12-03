import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from baseline_policies import Action
from hedge_environment import HedgeEnvironment, Observation, Transition


START = datetime(2026, 12, 2, 15, tzinfo=timezone.utc)


class EpisodeFixture:
    initial = Transition(
        Observation(START, START, Decimal(19), (Action.HOLD, Action.HEDGE)),
        Decimal("10000"),
    )
    final = Transition(
        Observation(START + timedelta(minutes=1), START, Decimal(0), ()),
        Decimal("9963.26"),
        terminated=True,
        risk_reason="position limit",
    )

    def reset(self, *, seed):
        self.seed = seed
        self.actions = []
        return self.initial

    def advance(self, action):
        self.actions.append(action)
        return self.final


class HedgeEnvironmentTests(unittest.TestCase):
    def test_reward_includes_final_equity_and_preserves_risk_outcome(self):
        simulator = EpisodeFixture()
        env = HedgeEnvironment(simulator)
        env.reset(seed=42)
        result = env.step(Action.HEDGE)
        self.assertEqual(simulator.seed, 42)
        self.assertEqual(simulator.actions, [Action.HEDGE])
        self.assertEqual(result.reward, Decimal("-36.74"))
        self.assertTrue(result.state.terminated)
        self.assertEqual(result.state.risk_reason, "position limit")
        with self.assertRaises(RuntimeError):
            env.step(Action.HOLD)

    def test_masked_hedge_does_not_advance_simulator(self):
        simulator = EpisodeFixture()
        observation = replace(simulator.initial.observation, legal_actions=(Action.HOLD,))
        simulator.initial = replace(simulator.initial, observation=observation)
        env = HedgeEnvironment(simulator)
        env.reset(seed=42)
        with self.assertRaises(ValueError):
            env.step(Action.HEDGE)
        self.assertEqual(simulator.actions, [])
        env.step(Action.HOLD)
        self.assertEqual(simulator.actions, [Action.HOLD])

    def test_future_observation_requires_reset_after_failed_step(self):
        simulator = EpisodeFixture()
        observation = replace(simulator.final.observation, available_at=START + timedelta(minutes=2))
        simulator.final = replace(simulator.final, observation=observation)
        env = HedgeEnvironment(simulator)
        env.reset(seed=42)
        with self.assertRaises(ValueError):
            env.step(Action.HOLD)
        with self.assertRaises(RuntimeError):
            env.step(Action.HOLD)
        self.assertEqual(simulator.actions, [Action.HOLD])
