import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from synthetic_lifecycle import Contract, Ledger, LifecycleEvent, OptionRight, apply_lifecycle_event


EXPIRY = datetime(2026, 12, 4, 21, tzinfo=timezone.utc)


class LifecycleTests(unittest.TestCase):
    def test_call_and_put_deliveries_reconcile_at_strike(self):
        cases = (
            (OptionRight.CALL, 1, LifecycleEvent.EXERCISE, 100),
            (OptionRight.PUT, 1, LifecycleEvent.EXERCISE, -100),
            (OptionRight.CALL, -1, LifecycleEvent.ASSIGNMENT, -100),
            (OptionRight.PUT, -1, LifecycleEvent.ASSIGNMENT, 100),
        )
        for right, position, event, delivered in cases:
            with self.subTest(right=right, event=event):
                ledger = Ledger(Decimal("60000"), -12, position)
                result = apply_lifecycle_event(
                    ledger, Contract(right, Decimal(500), EXPIRY), event,
                    time=EXPIRY - timedelta(days=1), contracts=1, fee=Decimal(5),
                )
                self.assertEqual(result, Ledger(Decimal(59995 - delivered * 500), -12 + delivered, 0))

    def test_partial_assignment_then_remaining_contract_expires(self):
        contract = Contract(OptionRight.PUT, Decimal(500), EXPIRY)
        assigned = apply_lifecycle_event(
            Ledger(Decimal("120000"), 0, -2), contract, LifecycleEvent.ASSIGNMENT,
            time=EXPIRY, contracts=1, fee=Decimal(0),
        )
        self.assertEqual(assigned, Ledger(Decimal("70000"), 100, -1))
        expired = apply_lifecycle_event(
            assigned, contract, LifecycleEvent.EXPIRATION, time=EXPIRY,
            contracts=1, fee=Decimal(0),
        )
        self.assertEqual(expired, Ledger(Decimal("70000"), 100, 0))

    def test_wrong_side_oversize_and_wrong_time_are_rejected(self):
        contract = Contract(OptionRight.CALL, Decimal(500), EXPIRY)
        ledger = Ledger(Decimal("60000"), 0, 1)
        cases = (
            (LifecycleEvent.ASSIGNMENT, EXPIRY, 1),
            (LifecycleEvent.EXERCISE, EXPIRY, 2),
            (LifecycleEvent.EXERCISE, EXPIRY + timedelta(seconds=1), 1),
            (LifecycleEvent.EXPIRATION, EXPIRY - timedelta(seconds=1), 1),
        )
        for event, time, size in cases:
            with self.subTest(event=event, time=time, size=size):
                with self.assertRaises(ValueError):
                    apply_lifecycle_event(ledger, contract, event, time=time, contracts=size, fee=Decimal(0))
