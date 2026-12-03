"""Independent position-limit check for the synthetic replay fixture."""

from dataclasses import dataclass
from typing import Mapping, Tuple


@dataclass(frozen=True)
class PositionLimits:
    max_shares: int = 25
    max_contracts_per_leg: int = 1

    def __post_init__(self) -> None:
        if self.max_shares < 0 or self.max_contracts_per_leg < 0:
            raise ValueError("Position limits must be nonnegative")

    def resize_share_order(self, shares: int, requested: int) -> int:
        """Clip a share order to the permitted position range."""
        lower = -self.max_shares - shares
        upper = self.max_shares - shares
        if requested > 0:
            return min(requested, max(0, upper))
        return max(requested, min(0, lower))

    def violations(
        self, positions: Mapping[str, int], changes: Mapping[str, int]
    ) -> Tuple[str, ...]:
        """Check projected positions before any leg of a proposal fills."""
        return tuple(
            instrument
            for instrument, quantity in changes.items()
            if abs(positions[instrument] + quantity)
            > (self.max_shares if instrument == "SPY" else self.max_contracts_per_leg)
        )
