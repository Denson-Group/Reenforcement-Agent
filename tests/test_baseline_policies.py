import unittest

from baseline_policies import Action, RandomPolicy, fixed_delta_band, no_action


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

    def test_fixed_band_holds_at_boundary_and_hedges_beyond_it(self):
        proposals = {"wait": Action.HOLD, "hedge": Action.HEDGE}
        for delta, expected in ((0, "wait"), (-10, "wait"), (10, "wait"),
                                (-10.1, "hedge"), (10.1, "hedge")):
            with self.subTest(delta=delta):
                self.assertEqual(fixed_delta_band(proposals, residual_delta=delta), expected)

    def test_fixed_band_uses_configured_threshold(self):
        proposals = {"wait": Action.HOLD, "hedge": Action.HEDGE}
        self.assertEqual(fixed_delta_band(proposals, residual_delta=3, band=2), "hedge")

    def test_fixed_band_holds_when_hedge_is_unavailable(self):
        proposals = {"wait": Action.HOLD, "entry": Action.OPEN}
        self.assertEqual(fixed_delta_band(proposals, residual_delta=11), "wait")

    def test_fixed_band_rejects_invalid_inputs_and_ambiguous_hedges(self):
        proposals = {"a": Action.HEDGE, "b": Action.HEDGE, "wait": Action.HOLD}
        for delta, band in ((float("nan"), 10), (0, -1), (0, float("inf")), (11, 10)):
            with self.subTest(delta=delta, band=band):
                with self.assertRaises(ValueError):
                    fixed_delta_band(proposals, residual_delta=delta, band=band)
