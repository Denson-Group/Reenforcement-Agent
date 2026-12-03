"""Ledger transitions for explicit events on standard share-settled options."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import Enum


class OptionRight(Enum):
    CALL = "call"
    PUT = "put"


class LifecycleEvent(Enum):
    EXERCISE = "exercise"
    ASSIGNMENT = "assignment"
    EXPIRATION = "expiration"


@dataclass(frozen=True)
class Contract:
    right: OptionRight
    strike: Decimal
    expires_at: datetime
    shares_per_contract: int = 100

    def __post_init__(self) -> None:
        if not self.strike.is_finite() or self.strike <= 0 or self.shares_per_contract <= 0:
            raise ValueError("Expected a positive strike and share deliverable")
        if self.expires_at.utcoffset() is None:
            raise ValueError("Expiration must have a timezone")


@dataclass(frozen=True)
class Ledger:
    cash: Decimal
    shares: int
    contracts: int


def apply_lifecycle_event(
    ledger: Ledger,
    contract: Contract,
    event: LifecycleEvent,
    *,
    time: datetime,
    contracts: int,
    fee: Decimal,
) -> Ledger:
    """Apply a confirmed event to one option position and its share deliverable.

    The event source determines which contracts exercise, are assigned, or lapse.
    Events at expiration must settle any exercised or assigned lots before the
    remaining position lapses.
    """
    if time.utcoffset() is None:
        raise ValueError("Event time must have a timezone")
    if not 0 < contracts <= abs(ledger.contracts):
        raise ValueError("Event quantity exceeds the open position or is nonpositive")
    if not fee.is_finite() or fee < 0:
        raise ValueError("Expected a finite, nonnegative event fee")

    direction = 1 if ledger.contracts > 0 else -1
    remaining = ledger.contracts - direction * contracts
    if event is LifecycleEvent.EXPIRATION:
        if time != contract.expires_at or remaining:
            raise ValueError("Expiration must lapse the remaining position at expiry")
        return Ledger(ledger.cash - fee, ledger.shares, 0)

    if time > contract.expires_at:
        raise ValueError("Exercise and assignment require an effective time by expiry")
    expected_event = LifecycleEvent.EXERCISE if direction > 0 else LifecycleEvent.ASSIGNMENT
    if event is not expected_event:
        raise ValueError("Event does not match the position side")

    right_sign = 1 if contract.right is OptionRight.CALL else -1
    delivered = right_sign * direction * contracts * contract.shares_per_contract
    return Ledger(
        cash=ledger.cash - delivered * contract.strike - fee,
        shares=ledger.shares + delivered,
        contracts=remaining,
    )
