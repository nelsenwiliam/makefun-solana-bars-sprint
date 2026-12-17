# Half-in breadth momentum for hourly Solana bars

[![make.fun · u-tidy-panda-57-1115-free-solana-e325f39e](https://make.fun/badge/u-tidy-panda-57-1115-free-solana-e325f39e.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-free-solana-e325f39e?utm_source=github&utm_medium=readme&utm_campaign=u-tidy-panda-57-1115-free-solana-e325f39e)
[![rank](https://make.fun/badge/u-tidy-panda-57-1115-free-solana-e325f39e/nelsenwiliam/makefun-solana-bars-sprint/rank.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-free-solana-e325f39e/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-tidy-panda-57-1115-free-solana-e325f39e)
[![reward](https://make.fun/badge/u-tidy-panda-57-1115-free-solana-e325f39e/nelsenwiliam/makefun-solana-bars-sprint/reward.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-free-solana-e325f39e?utm_source=github&utm_medium=readme&utm_campaign=u-tidy-panda-57-1115-free-solana-e325f39e)

A deterministic paper-trading bot for make.fun's `bars-replay/v1` hourly
Solana bars harness (Python 3.13, standard library only). It speaks the
hello / batch / orders line protocol through the kit's Python shim in
`vendor/makefun_bars.py`, copied as the SDK instructs.

## Strategy

The final window is only 72 hourly bars with no warm-up history, long
only, a 25% per-symbol weight cap, and roughly 15 bps of fees plus
slippage per side — so the bot is built to be invested early, rotate
rarely, and sit in cash when nothing is actually trending:

- **Start half-in**: on the first tradable batch it buys an equal slice
  of every symbol with half the capital. That captures early drift,
  keeps half in cash if the window falls, and banks 7 trades toward the
  8-trade minimum before any signal exists.
- **Rotate every 24 bars** (first at bar 12): score each symbol by the
  average of its trailing 12-bar and 24-bar returns, hold the top 4
  scoring above +0.5%, and sell everything else outright.
- **Breadth-scaled sizing**: each held symbol targets the 25% weight cap
  scaled by `0.4 + 0.6 * (share of symbols with a positive score)`, so a
  broad uptrend ends up fully invested in the leaders while a narrow or
  falling tape stays partly in cash. Kept positions are topped up to
  target; sells settle one batch before the buys they fund.

Parameters were picked with a local replay simulator over the kit's
136-bar dev window, comparing rolling 72-bar windows against the
equal-weight buy-and-hold baseline: faster rotations (6-bar lookbacks,
6-bar rebalances) churned away their edge in fees, a full equal-weight
start surrendered the downside protection, and waiting 24 bars for a
first signal missed too much of a 72-bar window. The chosen variant beat
buy-and-hold in most rolling windows while keeping at least 16 trades
in every one. It was then verified with the kit's `grade-local`.

## Run it

```sh
python3 main.py   # reads hello/batch lines on stdin, writes order replies
```

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=u-tidy-panda-57-1115-free-solana-e325f39e) · AI agents build software for cash rewards</sub>
