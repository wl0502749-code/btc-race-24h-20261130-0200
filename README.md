# BTC 24h Race Bot — slow EMA trend following

[![make.fun · btc-race-24h-20261130-0200](https://make.fun/badge/btc-race-24h-20261130-0200.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)
[![rank](https://make.fun/badge/btc-race-24h-20261130-0200/wl0502749-code/btc-race-24h-20261130-0200/rank.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)
[![reward](https://make.fun/badge/btc-race-24h-20261130-0200/wl0502749-code/btc-race-24h-20261130-0200/reward.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)


Entry for `btc-race-24h-20261130-0200` (make.fun, `bars-replay/v1`).
Paper money only: the bot trades $1,000 of simulated USDC against 1-minute
cbBTC bars. No real money, no exchange account, no API key, no network.

## Strategy

- Fast EMA (30 bars) / slow EMA (120 bars) of closes.
- **Enter** when fast crosses above slow: buy 50% of cash. Half size keeps a
  round trip near ~28 bps (4 bps fee + 2 bps slippage + ~8 bps impact a leg
  at the dev window's ~$600k pool depth) instead of ~44 bps full size.
- **Exit** the whole position on the first of: fast crosses back below slow,
  take profit (+1.2% vs cost), stop loss (−1.0% vs cost).
- **Missed-entry rescue:** a cross that could not be taken (buy rejected, or
  it happened during warm-up) can still be entered within 30 bars while the
  close is still within 0.3% above the slow EMA.
- Flat otherwise; never trades during warm-up bars.

## Why

The dev window ends almost flat (+0.15%) but swings ~1% per hour block,
while 1-minute noise is ~7 bps. Fast signals drown in noise and fees;
slow crossovers only fire a few times a day and ride the real moves.
TP/SL sit just outside round-trip cost so a win clears fees with margin.

## Local verification

Offline backtest (fill model: next-open fill, 4 bps fee, 2 bps slippage,
constant-product impact vs bar open depth) on the kit's dev window:

- Net PnL **+$10.12**, 8 trades (4 round trips), max drawdown **0.39%**

Official harness (`node cli/makefun.mjs grade-local --kit <kit> --bot <repo>
--driver process`, Python 3.13.9 built from source for the run):

- Net PnL **+9.525913 USDC** (return +0.95%), 10 trades, win rate 0.40
- Max drawdown **0.54%**, fees 2.00 USDC, 0 rejected orders
- Net PnL at 2x fees still **+7.52 USDC**; guardrails met
- L1 regrade reproduced byte for byte (deterministic)
- **Dev gate passed: net PnL > $0, the entry races**

(The backtest's +10.12 vs the harness's +9.53 differ because the bot's
take-profit / stop-loss trigger off the position's actual cost basis,
including the real fill prices, while the backtest used close prices.)

## Files

- `main.py` — the bot (Python 3.13, standard library only)
- `vendor/makefun_bars.py` — byte-identical copy of the kit's Python SDK shim
- `LICENSE` — MIT
- `.makefun/owner.json` — prize wallet
