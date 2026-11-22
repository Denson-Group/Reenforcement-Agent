"""Reference policies for simulator-backed comparisons."""

from enum import Enum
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
