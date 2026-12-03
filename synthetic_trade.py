"""Deterministic, pre-expiry SPY trade fixture using synthetic quotes."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Dict, List, NamedTuple, Optional, Tuple

from baseline_policies import Action, fixed_delta_band
from synthetic_risk import PositionLimits


@dataclass(frozen=True)
class Quote:
    bid: Decimal
    ask: Decimal
    delta: Decimal
    available_at: datetime
    bid_size: int = 100
    ask_size: int = 100

    def usable(self, time: datetime) -> bool:
        return (
            timedelta(0) <= time - self.available_at <= timedelta(seconds=30)
            and self.bid.is_finite()
            and self.ask.is_finite()
            and self.delta.is_finite()
            and 0 <= self.bid_size
            and 0 <= self.ask_size
            and 0 < self.bid <= self.ask
        )


class Fill(NamedTuple):
    time: datetime
    instrument: str
    quantity: int
    price: Decimal
    fee: Decimal


class RiskDecision(NamedTuple):
    time: datetime
    proposal: Tuple[Tuple[str, int], ...]
    breached_limits: Tuple[str, ...]
    approved: Tuple[Tuple[str, int], ...]


@dataclass(frozen=True)
class TradeResult:
    fills: Tuple[Fill, ...]
    risk_decisions: Tuple[RiskDecision, ...]
    skipped_decisions: Tuple[datetime, ...]
    option_pnl: Decimal
    hedge_pnl: Decimal
    fees: Decimal
    final_cash: Decimal

    @property
    def net_pnl(self) -> Decimal:
        return self.option_pnl + self.hedge_pnl - self.fees


def tastytrade_fee(
    quantity: int, price: Decimal, multiplier: int, *, option: bool, opening: bool
) -> Decimal:
    """Apply the published tastytrade ETF schedule for Q4 2026, per full order leg."""
    units = abs(quantity)
    if option:
        commission = Decimal(min(units, 10) if opening else 0)
        fee = commission + units * Decimal("0.12")  # Clearing and ORF
    else:
        fee = units * Decimal("0.0008")

    # FINRA TAF is suspended for this schedule. SEC fees apply to sales.
    if quantity < 0:
        fee += units * price * multiplier * Decimal("0.0000206")
    return fee


def run_trade(
    limits: PositionLimits = PositionLimits(),
    *,
    resize_hedges: bool = False,
    rehedge_quote: Optional[Quote] = None,
) -> TradeResult:
    """Replay one long straddle with an initial hedge and a fixed-band rehedge."""
    start = datetime(2026, 12, 2, 15, tzinfo=timezone.utc)
    # Each row is available at its own decision time. Option deltas are fixture inputs.
    rows = (
        ("499.98 500.02 1", "2.98 3.02 .54", "2.78 2.82 -.49"),
        ("502.98 503.02 1", "4.08 4.12 .68", "1.58 1.62 -.44"),
        ("502.98 503.02 1", "4.08 4.12 .68", "1.58 1.62 -.44"),
    )
    multipliers = {"SPY": 1, "CALL": 100, "PUT": 100}
    positions = dict.fromkeys(multipliers, 0)
    fills: List[Fill] = []
    decisions: List[RiskDecision] = []
    skipped: List[datetime] = []
    starting_cash = Decimal("10000")
    cash = starting_cash

    for minute, row in enumerate(rows):
        time = start + timedelta(minutes=minute)
        quotes = {
            instrument: Quote(*map(Decimal, fields.split()), available_at=time)
            for instrument, fields in zip(multipliers, row)
        }

        if minute == 1 and rehedge_quote is not None:
            quotes["SPY"] = rehedge_quote
        if any(not quote.usable(time) for quote in quotes.values()):
            skipped.append(time)
            continue

        def submit(changes: Dict[str, int], *, hedge: bool = False) -> None:
            nonlocal cash
            changes = {instrument: quantity for instrument, quantity in changes.items() if quantity}
            if not changes:
                return
            breaches = limits.violations(positions, changes)
            approved = changes if not breaches else {}
            if breaches and hedge and resize_hedges:
                sized = limits.resize_share_order(positions["SPY"], changes["SPY"])
                if sized:
                    approved = {"SPY": sized}
            decisions.append(RiskDecision(time, tuple(changes.items()), breaches, tuple(approved.items())))
            for instrument, quantity in approved.items():
                quote = quotes[instrument]
                size = quote.ask_size if quantity > 0 else quote.bid_size
                quantity = max(-size, min(size, quantity))
                if quantity == 0:
                    continue
                price = quote.ask if quantity > 0 else quote.bid
                fee = tastytrade_fee(
                    quantity, price, multipliers[instrument],
                    option=instrument != "SPY", opening=minute == 0,
                )
                cash -= quantity * price * multipliers[instrument] + fee
                positions[instrument] += quantity
                fills.append(Fill(time, instrument, quantity, price, fee))

        if minute == 0:
            submit({"CALL": 1, "PUT": 1})

        if minute == len(rows) - 1:
            submit({instrument: -quantity for instrument, quantity in positions.items()})
            break

        delta = sum(
            quantity * multipliers[instrument] * quotes[instrument].delta
            for instrument, quantity in positions.items()
        )
        action = fixed_delta_band(
            {Action.HOLD: Action.HOLD, Action.HEDGE: Action.HEDGE},
            residual_delta=float(delta),
        )
        if minute == 0 or action is Action.HEDGE:
            submit({"SPY": round(-delta)}, hedge=True)

    option_pnl = sum(
        -fill.quantity * fill.price * multipliers[fill.instrument]
        for fill in fills
        if fill.instrument != "SPY"
    )
    hedge_pnl = sum(-fill.quantity * fill.price for fill in fills if fill.instrument == "SPY")
    fees = sum(fill.fee for fill in fills)
    result = TradeResult(tuple(fills), tuple(decisions), tuple(skipped), option_pnl, hedge_pnl, fees, cash)
    if any(positions.values()) or cash - starting_cash != result.net_pnl:
        raise RuntimeError("Synthetic trade failed to reconcile")
    return result


if __name__ == "__main__":
    trade = run_trade()
    for entry in trade.fills:
        print(f"{entry.time.isoformat()}  {entry.instrument:4}  {entry.quantity:+3} @ {entry.price}")
    print(f"Options P&L: {trade.option_pnl:.2f}")
    print(f"Share hedge P&L: {trade.hedge_pnl:.2f}")
    print(f"Fees: {trade.fees:.2f}")
    print(f"Net P&L: {trade.net_pnl:.2f}")
    print(f"Final cash: {trade.final_cash:.2f}")
