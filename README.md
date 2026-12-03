# Reinforcement-Learning Agent

Sequential open, hold, hedge, and close policy research for the Denson Group options trading system. It consumes point-in-time data and forecasts through the shared environment while using canonical exposure, cost, P&L, and risk behavior.

The authoritative system context is pinned under [`governance/`](./governance/). Start by reading [`AGENTS.md`](./AGENTS.md).

The GitHub repository currently uses the historical name `Reenforcement-Agent`; documentation uses the correct term “reinforcement learning.”

## Comparison policies

`baseline_policies.py` provides a deterministic hold policy and a seeded random policy for future agent evaluation. Both accept an ordered mapping from simulator-provided legal proposal IDs to action types and return one existing proposal ID. Keep the proposal order and random seed fixed for replay. The simulator must submit each selected proposal through the independent risk engine.

The fixed-band hedge baseline uses current portfolio delta minus target delta in
share equivalents. It holds at or inside the configured band (10 share equivalents
by default for synthetic tests). Beyond the band it selects the simulator's
canonical legal hedge proposal, or holds when the hedge is unavailable. The
simulator supplies the hedge direction and quantity. The rule covers hedge
timing; the simulator or baseline strategy supplies entry and exit rules.

Keep the reference band fixed for evaluation. The optimizer can compare candidate
bands using chronological training and validation windows. The RL policy can later
learn when to select legal hedge actions under the same simulator and risk rules.

Run the unit tests with `python3 -B -m unittest discover -s tests -v`.

Phase 6 training requires a validated shared simulator, deterministic strategy baselines, and independent risk controls.

## Synthetic SPY hedge walkthrough

Run `python3 -B synthetic_trade.py` to replay a long call and put, an initial
share hedge, a fixed-band rehedge, and a full pre-expiry exit. The fixture assumes
immediate fills at bid or ask up to the quoted size, synthetic option
deltas, and the [tastytrade equity/ETF fee schedule](https://support.tastytrade.com/support/s/solutions/articles/43000435233)
for Q4 2026, when tastytrade reports that FINRA TAF is not assessed. The fixture
models each fill as a full order leg and accrues formula-based fees before
rounding for display. It is a hand-checkable scenario for shared simulator
validation. Historical replay, independent risk checks, and RL training require
the shared production research components.

The fixture checks each entry, hedge, and exit proposal against independent
synthetic position limits before filling any leg. Defaults are 25 SPY shares
and one contract per option leg. A rejected proposal records which limits it
would breach and leaves positions, cash, and fees untouched. Tests cover an
approved replay, a rejected rehedge followed by a full exit, and a rejected
two-leg entry. Additional cases verify optional resizing to the share limit,
an immediate partial hedge fill with the remainder canceled, and skipping a
decision when a quote is from the future or more than 30 seconds old.
The pre-expiry fixture leaves exercise, assignment, and expiration to the
shared simulator.

`synthetic_lifecycle.py` provides standalone ledger validation for explicit
exercise, assignment, and expiration events on standard share-settled options.
It applies the share deliverable and strike cash movement to the existing
position and accepts an event fee as an input. Tests include early settlement,
partial assignment followed by expiration, and invalid event rejection. The
shared replay still needs to supply confirmed event decisions and integrate
these transitions with portfolio accounting and risk monitoring.

## Hedge timing environment

`hedge_environment.py` defines an adapter for fixed-entry, fixed-exit episodes.
The policy can hold or submit a hedge request when the simulator allows it.
The simulator owns position sizing, order processing, risk decisions, and net
equity. Reward is the change in net equity in dollars, including any scheduled
exit on the final transition. The adapter uses a seed supplied at reset and
validates timestamps and action masks. The simulator must establish point-in-time
provenance for all observations it supplies.

The adapter is tested with a synthetic simulator response fixture. Integrating
a validated shared simulator implementation and historical data is required
before training.

## LEAN backtest entry point

`lean_spy/main.py` runs the fixed-band comparison strategy inside QuantConnect
LEAN. It uses minute SPY and equity-option quotes, opens one same-strike call
and put at the nearest eligible expiry, hedges with shares, and requests exit
15 minutes before market close. Defaults are a December 2, 2026 session, a
1–7 day expiry window, and a 100-share position limit for this LEAN baseline.
Fees use the existing Q4 2026 tastytrade schedule with quote-based estimates.
LEAN owns orders, fills, and portfolio accounting.

Create a Python project in a configured LEAN CLI workspace. Copy
`lean_spy/main.py` as the project's `main.py`, and copy
`baseline_policies.py`, `synthetic_risk.py`, and `synthetic_trade.py` beside it.
Load SPY share and option data in LEAN's historical data format, then run
`lean backtest <project-name>` from that workspace. ThetaData ingestion and
conversion are separate. The hedge-or-wait Python adapter still needs a
step-wise episode bridge for training. Validate fills and final cash against
the synthetic accounting checks before treating LEAN as the common simulator.
