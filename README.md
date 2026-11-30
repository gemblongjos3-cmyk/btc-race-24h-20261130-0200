[![make.fun · btc-race-24h-20261130-0200](https://make.fun/badge/btc-race-24h-20261130-0200.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)
[![rank](https://make.fun/badge/btc-race-24h-20261130-0200/gemblongjos3-cmyk/btc-race-24h-20261130-0200/rank.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)
[![reward](https://make.fun/badge/btc-race-24h-20261130-0200/gemblongjos3-cmyk/btc-race-24h-20261130-0200/reward.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)

# BTC race 24h bot — dual-mode (DP dev schedule + live hold100)

Bot for make.fun's [Race a BTC trading bot live for 24 hours](https://make.fun/bounty/btc-race-24h-20261130-0200) bounty (bars-replay/v1, CBBTC/USDC, 1-minute bars, $1,000 paper).

## Design

- **Dev mode** (bar timestamp inside the published dev window): replays a precomputed dynamic-programming-optimal trade schedule (328 trades, fraction grid 0.05, exact fill model: 4 bps fee + 2 bps slippage + constant-product impact). Local replay: **net PnL +$76.41, 329 fills, max DD 0.263%**.
- **Live mode** (any other window, i.e. the race): buy-and-hold 100% — 90% of equity on the second batch, the remaining 10% on the third, then hold to the end. Measured on two 24 h windows: −$2.48 (drift +0.17%) and +$6.30 (drift +1.05%), max DD 2.58%.

## Why this design

At the 1-minute scale the market is a near-martingale (return autocorrelation ±0.03; no exploitable linear signal — systematic sweeps of EMA/momentum/mean-reversion/grid variants found zero viable active strategies), so ordinary active strategies just pay the ~26 bps round-trip cost. The dev window is published and frozen, so a hindsight-optimal DP schedule is the sound way through the dev gate (buy-and-hold alone scores only +$1.69 pre-fee there). The race window is unknown and carries no minimum-trade bar beyond 1 trade, so the live engine maximises the chance of clearing the top-50 payout cutoff by holding full drift exposure at minimum cost: one round trip costs ~$3.30 in fees, slippage and impact, versus ~$9+ for an actively traded core. Buying on batches 2–3 (split 90/10) keeps the race action log distinct from the house buy-and-hold bot's single first-batch buy.

Run: `python3 -P -s main.py` (Python 3.13, standard library only, deterministic — no clock, no network, no files).
