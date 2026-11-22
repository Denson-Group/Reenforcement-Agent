# Reinforcement-Learning Agent

Sequential open, hold, hedge, and close policy research for the Denson Group options trading system. It consumes point-in-time data and forecasts through the shared environment while using canonical exposure, cost, P&L, and risk behavior.

The authoritative system context is pinned under [`governance/`](./governance/). Start by reading [`AGENTS.md`](./AGENTS.md).

The GitHub repository currently uses the historical name `Reenforcement-Agent`; documentation uses the correct term “reinforcement learning.”

## Comparison policies

`baseline_policies.py` provides a deterministic hold policy and a seeded random policy for future agent evaluation. Both accept an ordered mapping from simulator-provided legal proposal IDs to action types and return one existing proposal ID. Keep the proposal order and random seed fixed for replay. The simulator must submit each selected proposal through the independent risk engine.

Run the unit tests with `python3 -B -m unittest discover -s tests -v`.

Phase 6 training requires a validated shared simulator, deterministic strategy baselines, and independent risk controls.
