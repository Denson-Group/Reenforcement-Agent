import unittest

from baseline_policies import Action, RandomPolicy, no_action


class BaselinePolicyTests(unittest.TestCase):
    def test_no_action_selects_hold(self):
        self.assertEqual(no_action({"hedge": Action.HEDGE, "wait": Action.HOLD}), "wait")

    def test_no_action_requires_one_hold(self):
        for proposals in ({}, {"a": Action.HOLD, "b": Action.HOLD}):
            with self.subTest(proposals=proposals):
                with self.assertRaises(ValueError):
                    no_action(proposals)

    def test_random_policy_replays_with_same_seed_and_order(self):
        proposals = {"wait": Action.HOLD, "reduce_delta": Action.HEDGE}
        first = RandomPolicy(seed=42)
        second = RandomPolicy(seed=42)
        first_run = [first.select(proposals) for _ in range(30)]
        self.assertEqual(first_run, [second.select(proposals) for _ in range(30)])
        self.assertEqual(set(first_run), set(proposals))

    def test_random_policy_requires_a_legal_proposal(self):
        with self.assertRaises(ValueError):
            RandomPolicy(seed=42).select({})
