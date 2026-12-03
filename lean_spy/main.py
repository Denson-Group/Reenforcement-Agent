"""LEAN backtest entry point for the fixed-band SPY baseline."""

from AlgorithmImports import (
    CashAmount, DataNormalizationMode, FeeModel, Leg, OptionRight, OrderFee,
    QCAlgorithm, Resolution, SecurityType,
)

from baseline_policies import Action, fixed_delta_band
from synthetic_risk import PositionLimits
from synthetic_trade import tastytrade_fee
from decimal import Decimal


class TastytradeFixtureFees(FeeModel):
    """Estimate Q4 2026 fees using the order-side quote at fee evaluation."""

    def get_order_fee(self, parameters):
        order = parameters.order
        security = parameters.security
        quantity = int(order.quantity)
        price = security.ask_price if quantity > 0 else security.bid_price
        fee = tastytrade_fee(
            quantity, Decimal(str(price)),
            int(security.symbol_properties.contract_multiplier),
            option=security.type == SecurityType.OPTION,
            opening=order.tag == "straddle entry",
        )
        return OrderFee(CashAmount(float(fee), "USD"))


class SpyFixedBand(QCAlgorithm):
    def initialize(self):
        self.set_start_date(2026, 12, 2)
        self.set_end_date(2026, 12, 2)
        self.set_cash(100000)
        self.add_security_initializer(
            lambda security: security.set_fee_model(TastytradeFixtureFees())
        )
        self.spy = self.add_equity(
            "SPY", Resolution.MINUTE, fill_forward=False,
            data_normalization_mode=DataNormalizationMode.RAW,
        ).symbol
        option = self.add_option("SPY", Resolution.MINUTE, fill_forward=False)
        option.set_filter(lambda universe: universe.strikes(-4, 4).expiration(1, 7))
        self.chain_symbol = option.symbol
        self.legs = ()
        self.entry_submitted = False
        self.limits = PositionLimits(max_shares=100)
        self.exiting = False
        self.schedule.on(
            self.date_rules.every_day(self.spy),
            self.time_rules.before_market_close(self.spy, 15),
            self.close_trade,
        )

    def on_data(self, data):
        if self.exiting or self.transactions.get_open_orders():
            return
        if self.time.hour < 10 or self.time.hour >= 15:
            return
        chain = data.option_chains.get(self.chain_symbol)
        spy_quote = data.quote_bars.get(self.spy)
        if chain is None or spy_quote is None or not spy_quote.bid or not spy_quote.ask:
            return

        if not self.entry_submitted:
            contracts = {}
            for contract in chain:
                if contract.bid_price > 0 and contract.ask_price >= contract.bid_price:
                    if data.quote_bars.get(contract.symbol) is not None:
                        contracts.setdefault((contract.expiry, contract.strike), {})[
                            contract.right
                        ] = contract
            pairs = [
                key for key, rights in contracts.items()
                if OptionRight.CALL in rights and OptionRight.PUT in rights
            ]
            if not pairs:
                return
            midpoint = (spy_quote.bid.close + spy_quote.ask.close) / 2
            key = min(pairs, key=lambda pair: (pair[0], abs(pair[1] - midpoint), pair[1]))
            rights = contracts[key]
            self.legs = (rights[OptionRight.CALL].symbol, rights[OptionRight.PUT].symbol)
            if self.limits.violations(dict.fromkeys(self.legs, 0), dict.fromkeys(self.legs, 1)):
                return
            self.entry_submitted = True
            self.initial_hedge = True
            self.combo_market_order([Leg.create(symbol, 1) for symbol in self.legs], 1,
                                    tag="straddle entry")
            return

        if any(self.portfolio[symbol].quantity != 1 for symbol in self.legs):
            return
        shares = int(self.portfolio[self.spy].quantity)
        delta = shares
        for symbol in self.legs:
            contract = chain.contracts.get(symbol)
            if contract is None or data.quote_bars.get(symbol) is None:
                return
            delta += float(contract.greeks.delta) * int(
                self.securities[symbol].symbol_properties.contract_multiplier
            )
        action = fixed_delta_band(
            {Action.HOLD: Action.HOLD, Action.HEDGE: Action.HEDGE},
            residual_delta=delta,
        )
        if self.initial_hedge or action is Action.HEDGE:
            self.initial_hedge = False
            quantity = self.limits.resize_share_order(shares, round(-delta))
            if quantity:
                self.market_order(self.spy, quantity, tag="share hedge")

    def close_trade(self):
        self.exiting = True
        self.liquidate(tag="scheduled exit")
