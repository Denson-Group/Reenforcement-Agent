"""Reference policies for simulator-backed comparisons."""

from enum import Enum
from math import isfinite
from random import Random
from typing import Mapping, TypeVar


class Action(str, Enum):
    OPEN = "open"
    HOLD = "hold"
    HEDGE = "hedge"
    CLOSE = "close"


ProposalId = TypeVar("ProposalId")


def no_action(legal_proposals: Mapping[ProposalId, Action]) -> ProposalId:
    """Return the simulator's single legal hold proposal."""
    holds = [
        proposal_id
        for proposal_id, action in legal_proposals.items()
        if action is Action.HOLD
    ]
    if len(holds) != 1:
        raise ValueError("Expected exactly one legal hold proposal")
    return holds[0]


def fixed_delta_band(
    legal_proposals: Mapping[ProposalId, Action],
    *,
    residual_delta: float,
    band: float = 10.0,
) -> ProposalId:
    """Choose a hedge outside the band around target delta, in share equivalents."""
    if not isfinite(residual_delta):
        raise ValueError("Expected a finite residual delta")
    if not isfinite(band) or band < 0:
        raise ValueError("Expected a finite, nonnegative delta band")

    if abs(residual_delta) > band:
        hedges = [
            proposal_id
            for proposal_id, action in legal_proposals.items()
            if action is Action.HEDGE
        ]
        if len(hedges) > 1:
            raise ValueError("Expected at most one canonical hedge proposal")
        if hedges:
            return hedges[0]

    return no_action(legal_proposals)


class RandomPolicy:
    """Sample uniformly from legal proposals using a policy-local seed."""

    def __init__(self, seed: int) -> None:
        self._random = Random(seed)

    def select(self, legal_proposals: Mapping[ProposalId, Action]) -> ProposalId:
        """Return an existing proposal ID in the supplied decision order."""
        proposal_ids = tuple(legal_proposals)
        if not proposal_ids:
            raise ValueError("Expected at least one legal proposal")
        return self._random.choice(proposal_ids)
