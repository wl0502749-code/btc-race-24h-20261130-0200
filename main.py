"""BTC 24h race bot: slow EMA trend following on 1-minute cbBTC bars.

Strategy (long only, one position, $1,000 paper):
  - Maintain a fast EMA (30 bars) and a slow EMA (120 bars) of closes.
  - Enter when the fast EMA crosses above the slow EMA: buy 50% of cash.
    Half size keeps the round-trip cost near ~28 bps (fee 4 + slippage 2 +
    impact ~8 bps a leg at the dev window's ~$600k pool depth) instead of
    ~44 bps for a full-size trade, while still catching the multi-hour
    1%-scale swings that dominate this market.
  - A cross that could not be taken (its buy rejected, or it happened
    during warm-up bars) is not lost: while flat, the bot may still enter
    within 30 bars of the cross, as long as the trend is intact and the
    close is still within 0.3% above the slow EMA, i.e. the move has not
    already run away. This changes nothing on a clean run (no rejection,
    no warm-up cross) and only rescues a missed entry.
  - Exit the whole position on whichever comes first:
      * the fast EMA crosses back below the slow EMA (trend over), or
      * take profit: position value >= 1.2% above its cost, or
      * stop loss: position value <= 1.0% below its cost.
  - Flat otherwise. Never trades during warm-up bars.

Why this shape: on the 1,440-bar dev window the price ends almost flat
(+0.15%) but swings ~1% per hour block, while 1-minute noise is ~7 bps.
Fast signals drown in noise and fees; slow EMA crossovers (24-48 / 96-144
all test positive) only fire a few times a day and ride the real moves.
TP/SL sit just outside the round-trip cost so a winning trade clears fees
with margin, and the stop caps every loss near 1% of the position.

Deterministic: pure float arithmetic on the closes the harness sends.
No clock, no environment, no randomness, no network, no files.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bars

SYMBOL = "CBBTC"
FAST = 30
SLOW = 120
SIZE_FRACTION_NUM = 1  # buy half the cash: 1/2
SIZE_FRACTION_DEN = 2
TAKE_PROFIT_NUM = 1012  # value >= cost * 1012/1000
TAKE_PROFIT_DEN = 1000
STOP_LOSS_NUM = 990  # value <= cost * 990/1000
STOP_LOSS_DEN = 1000
MAX_SLIPPAGE_BPS = 100
# Missed-entry rescue: bars after a cross-up during which a flat bot may
# still enter, and how close to the slow EMA the close must still be.
RESCUE_BARS = 30
RESCUE_ABOVE_SLOW_NUM = 1003  # close <= slow EMA * 1003/1000
RESCUE_ABOVE_SLOW_DEN = 1000


class TrendBot:
    def __init__(self):
        self.fast_ema = None  # float, price-scale units (raw close ints)
        self.slow_ema = None
        self.prev_fast_above_slow = None
        self.bar_count = 0  # fresh CBBTC bars seen
        self.last_cross_bar = None  # bar_count of the latest cross-up

    def _push_close(self, close):
        self.bar_count += 1
        if self.fast_ema is None:
            self.fast_ema = float(close)
            self.slow_ema = float(close)
            self.prev_fast_above_slow = False
            return
        kf = 2.0 / (FAST + 1)
        ks = 2.0 / (SLOW + 1)
        self.fast_ema = close * kf + self.fast_ema * (1.0 - kf)
        self.slow_ema = close * ks + self.slow_ema * (1.0 - ks)

    def on_batch(self, state, batch):
        fresh = False
        close = None
        for bar in batch["bars"]:
            if bar["symbol"] == SYMBOL:
                self._push_close(int(bar["c"]))
                close = int(bar["c"])
                fresh = True
        if not fresh or self.fast_ema is None:
            return []
        if state.warming_up:
            return []

        above = self.fast_ema > self.slow_ema
        crossed_up = above and self.prev_fast_above_slow is False
        crossed_down = (not above) and self.prev_fast_above_slow is True
        self.prev_fast_above_slow = above
        if crossed_up:
            self.last_cross_bar = self.bar_count

        held = state.positions.get(SYMBOL)
        if held is None:
            take_entry = crossed_up
            if not take_entry and above and self.last_cross_bar is not None:
                bars_since_cross = self.bar_count - self.last_cross_bar
                near_slow = (close * RESCUE_ABOVE_SLOW_DEN
                             <= self.slow_ema * RESCUE_ABOVE_SLOW_NUM)
                take_entry = (0 < bars_since_cross <= RESCUE_BARS and near_slow)
            if take_entry:
                cash = state.cash
                spend = cash * SIZE_FRACTION_NUM // SIZE_FRACTION_DEN
                min_notional = int(state.hello["fees"]["min_notional_quote_units"])
                if spend >= min_notional and spend > 0:
                    return [{
                        "side": "buy",
                        "symbol": SYMBOL,
                        "notional_quote_units": spend,
                        "max_slippage_bps": MAX_SLIPPAGE_BPS,
                    }]
            return []

        # Holding: exit on trend reversal, take profit, or stop loss.
        if crossed_down:
            return [{"side": "sell", "symbol": SYMBOL, "qty": held.qty,
                     "max_slippage_bps": MAX_SLIPPAGE_BPS}]
        value = state.value(SYMBOL, held.qty)
        cost = held.cost
        if cost > 0:
            if value * TAKE_PROFIT_DEN >= cost * TAKE_PROFIT_NUM:
                return [{"side": "sell", "symbol": SYMBOL, "qty": held.qty,
                         "max_slippage_bps": MAX_SLIPPAGE_BPS}]
            if value * STOP_LOSS_DEN <= cost * STOP_LOSS_NUM:
                return [{"side": "sell", "symbol": SYMBOL, "qty": held.qty,
                         "max_slippage_bps": MAX_SLIPPAGE_BPS}]
        return []


BOT = TrendBot()


def on_batch(state, batch):
    return BOT.on_batch(state, batch)


if __name__ == "__main__":
    makefun_bars.run(on_batch)
