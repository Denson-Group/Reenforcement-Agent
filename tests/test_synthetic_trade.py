import unittest
from decimal import Decimal
from datetime import datetime, timedelta, timezone

from synthetic_risk import PositionLimits
from synthetic_trade import Quote, run_trade, tastytrade_fee


class SyntheticTradeTests(unittest.TestCase):
    def test_replay_matches_hand_calculation(self):
        trade = run_trade()
        self.assertEqual(
            [(fill.instrument, fill.quantity) for fill in trade.fills],
            [("CALL", 1), ("PUT", 1), ("SPY", -5), ("SPY", -19),
             ("SPY", 24), ("CALL", -1), ("PUT", -1)],
        )
        self.assertEqual(trade.option_pnl, Decimal("-18.00"))
        self.assertEqual(trade.hedge_pnl, Decimal("-15.96"))
        self.assertEqual(trade.fees, Decimal("2.778423912"))
        self.assertEqual(trade.net_pnl, Decimal("-36.738423912"))
        self.assertEqual(trade.final_cash, Decimal("9963.261576088"))
        self.assertEqual(trade, run_trade())

    def test_tastytrade_opening_commission_cap(self):
        self.assertEqual(
            tastytrade_fee(12, Decimal("3"), 100, option=True, opening=True),
            Decimal("11.44"),
        )

    def test_rejected_rehedge_has_no_fill_or_fee(self):
        trade = run_trade(PositionLimits(max_shares=10))
        rejected = [decision for decision in trade.risk_decisions if decision.breached_limits]
        self.assertEqual(len(rejected), 1)
        self.assertEqual(rejected[0].proposal, (("SPY", -19),))
        self.assertEqual(rejected[0].breached_limits, ("SPY",))
        self.assertEqual([fill.quantity for fill in trade.fills if fill.instrument == "SPY"], [-5, 5])
        self.assertFalse(any(fill.time == rejected[0].time for fill in trade.fills))
        self.assertEqual(trade.fees, Decimal("2.551157540"))

    def test_rejected_entry_leaves_initial_cash_and_no_fills(self):
        trade = run_trade(PositionLimits(max_contracts_per_leg=0))
        self.assertEqual(trade.risk_decisions[0].breached_limits, ("CALL", "PUT"))
        self.assertEqual(trade.fills, ())
        self.assertEqual(trade.final_cash, Decimal("10000"))

    def test_position_limit_resizes_share_hedge(self):
        trade = run_trade(PositionLimits(max_shares=10), resize_hedges=True)
        decision = next(item for item in trade.risk_decisions if item.breached_limits)
        self.assertEqual(decision.proposal, (("SPY", -19),))
        self.assertEqual(decision.approved, (("SPY", -5),))
        self.assertEqual([fill.quantity for fill in trade.fills if fill.instrument == "SPY"], [-5, -5, 10])

    def test_partial_fill_closes_only_actual_share_position(self):
        time = datetime(2026, 12, 2, 15, 1, tzinfo=timezone.utc)
        quote = Quote(Decimal("502.98"), Decimal("503.02"), Decimal(1), time, bid_size=7)
        trade = run_trade(rehedge_quote=quote)
        self.assertEqual([fill.quantity for fill in trade.fills if fill.instrument == "SPY"], [-5, -7, 12])
        self.assertEqual(trade.hedge_pnl, Decimal("-15.48"))

    def test_stale_and_future_quotes_skip_rehedge(self):
        time = datetime(2026, 12, 2, 15, 1, tzinfo=timezone.utc)
        for offset in (-31, 1):
            with self.subTest(offset=offset):
                quote = Quote(
                    Decimal("502.98"), Decimal("503.02"), Decimal(1),
                    time + timedelta(seconds=offset),
                )
                trade = run_trade(rehedge_quote=quote)
                self.assertEqual(trade.skipped_decisions, (time,))
                self.assertFalse(any(fill.time == time for fill in trade.fills))
