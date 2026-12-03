"""Hedge-or-wait interface backed by a shared simulator episode."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Optional, Protocol, Tuple

from baseline_policies import Action


@dataclass(frozen=True)
class Observation:
    decision_time: datetime
    available_at: datetime
    residual_delta: Decimal
    legal_actions: Tuple[Action, ...]


@dataclass(frozen=True)
class Transition:
    observation: Observation
    net_equity: Decimal
    terminated: bool = False
    truncated: bool = False
    risk_reason: Optional[str] = None


class SimulatorEpisode(Protocol):
    """Owns data provenance, orders, risk decisions, fees, and ledger marks."""

    def reset(self, *, seed: int) -> Transition:
        ...

    def advance(self, action: Action) -> Transition:
        """Advance one decision, including any scheduled entry or exit."""
        ...


@dataclass(frozen=True)
class StepResult:
    state: Transition
    reward: Decimal


class HedgeEnvironment:
    """Expose masked hedge timing with reward from net equity changes."""

    def __init__(self, simulator: SimulatorEpisode) -> None:
        self._simulator = simulator
        self._state: Optional[Transition] = None

    @staticmethod
    def _validate(state: Transition) -> None:
        observation = state.observation
        decision_time = observation.decision_time
        available_at = observation.available_at
        if (
            decision_time.utcoffset() is None
            or available_at.utcoffset() is None
            or available_at > decision_time
        ):
            raise ValueError("Observation must be available by its timezone-aware decision time")
        if not state.net_equity.is_finite() or not observation.residual_delta.is_finite():
            raise ValueError("Expected finite equity and residual delta")
        actions = observation.legal_actions
        if state.terminated or state.truncated:
            if actions:
                raise ValueError("Completed episodes must have an empty action mask")
        elif (
            Action.HOLD not in actions
            or len(set(actions)) != len(actions)
            or any(action is not Action.HOLD and action is not Action.HEDGE for action in actions)
        ):
            raise ValueError("Expected hold and optionally hedge at an active decision")

    def reset(self, *, seed: int) -> Transition:
        self._state = None
        state = self._simulator.reset(seed=seed)
        self._validate(state)
        if state.terminated or state.truncated:
            raise ValueError("Expected an active episode after reset")
        self._state = state
        return state

    def step(self, action: Action) -> StepResult:
        previous = self._state
        if previous is None or previous.terminated or previous.truncated:
            raise RuntimeError("Reset the environment before stepping")
        if not any(action is legal for legal in previous.observation.legal_actions):
            raise ValueError("Action is masked at this decision")

        # An adapter failure may have advanced its ledger. Require a fresh reset.
        self._state = None
        state = self._simulator.advance(action)
        self._validate(state)
        if state.observation.decision_time <= previous.observation.decision_time:
            raise ValueError("Simulator must advance the decision clock")
        self._state = state
        return StepResult(state, state.net_equity - previous.net_equity)
