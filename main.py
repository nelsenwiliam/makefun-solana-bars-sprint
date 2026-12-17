"""Hourly Solana bars bot for make.fun's bars-replay/v1 harness.

Strategy (chosen by backtesting variants on the kit's 136-bar dev window,
scored on rolling 72-bar windows against the equal-weight buy-and-hold
baseline; pure momentum rotations churned away their edge in fees, and a
full equal-weight start gave back the downside protection):

- Start: on the first tradable batch, buy an equal slice of every symbol
  with half the capital. This captures early drift in a rising window,
  keeps half in cash in a falling one, and already banks 7 trades toward
  the 8-trade guardrail.
- Rotate: first at tradable bar 12, then every 24 bars. Score each symbol
  by the average of its trailing 12-bar and 24-bar returns (whichever
  history exists). Hold the top 4 symbols scoring above +0.5%; sell
  everything else outright.
- Size: each held symbol targets 25% of equity (the weight cap) scaled by
  market breadth, 0.4 + 0.6 * (share of symbols with a positive score),
  so a broad uptrend is fully invested and a narrow one stays partly in
  cash. Kept positions are topped up to target; new ones are bought to
  target. Sells go first and the buys follow on the next batch, once the
  proceeds are actually in cash.
- No shorts, no leverage, deterministic: ties break by symbol name, and
  nothing reads the clock, the environment, or a random source.

Orders fill at the next bar's open; max_slippage_bps is left wide open
(10000) like the house baselines, since pool depth makes modelled impact
a few bps at these sizes and a rejected rotation costs far more.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

TOP_N = 4
LOOKBACKS = (12, 24)
FIRST_ROTATE = 12
ROTATE_EVERY = 24
MIN_SCORE = 0.005
START_FRACTION = 0.5
MAX_SLIPPAGE_BPS = 10000

history = {}          # symbol -> [latest close per batch, as float ratios base]
started = False
next_rotate = FIRST_ROTATE
pending_buys = None   # (want list, breadth fraction) chosen on the sell batch


def score(symbol):
    closes = history.get(symbol, [])
    vals = []
    for look in LOOKBACKS:
        if len(closes) > look and closes[-1 - look] > 0:
            vals.append(closes[-1] / closes[-1 - look] - 1.0)
    if not vals:
        return None
    return sum(vals) / len(vals)


def buy_orders(state, want, breadth_frac):
    """Buy/top-up each wanted symbol toward its breadth-scaled 25% target."""
    caps = state.hello["caps"]
    min_notional = int(state.hello["fees"]["min_notional_quote_units"])
    target = int(caps["max_weight_bps"] * state.equity // 10000 * breadth_frac)
    orders = []
    cash = state.cash
    for symbol in want:
        if len(orders) >= caps["max_orders_per_bar"]:
            break
        held = state.positions.get(symbol)
        current = state.value(symbol, held.qty) if held else 0
        amount = target - current
        amount = min(amount, cash, state.weight_room(symbol))
        # Skip dust top-ups of a kept position: a top-up under 0.2% of
        # equity pays the full per-side fee and slippage to move the
        # weight by a rounding error. A fresh position is always bought.
        if held and amount < state.equity // 500:
            continue
        if amount < min_notional or amount <= 0:
            continue
        orders.append({
            "side": "buy",
            "symbol": symbol,
            "notional_quote_units": amount,
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        })
        cash -= amount
    return orders


def on_batch(state, batch):
    global started, next_rotate, pending_buys

    symbols = [s["symbol"] for s in state.hello["symbols"]]
    for symbol in symbols:
        close = state.close(symbol)
        series = history.setdefault(symbol, [])
        if close is not None:
            series.append(float(close))
        elif series:
            series.append(series[-1])

    if state.warming_up:
        return []

    tradable_seq = batch["seq"] - state.warmup_bars

    if not started:
        started = True
        priced = [s for s in symbols if state.close(s) is not None]
        if not priced:
            started = False
            return []
        caps = state.hello["caps"]
        min_notional = int(state.hello["fees"]["min_notional_quote_units"])
        slice_units = int(state.cash * START_FRACTION) // len(priced)
        slice_units = min(slice_units, caps["max_weight_bps"] * state.equity // 10000)
        if slice_units < min_notional:
            return []
        return [{
            "side": "buy",
            "symbol": symbol,
            "notional_quote_units": slice_units,
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        } for symbol in priced[:caps["max_orders_per_bar"]]]

    if pending_buys is not None:
        want, breadth_frac = pending_buys
        pending_buys = None
        return buy_orders(state, want, breadth_frac)

    if tradable_seq < next_rotate:
        return []
    next_rotate = tradable_seq + ROTATE_EVERY

    scored = []
    for symbol in symbols:
        value = score(symbol)
        if value is not None:
            scored.append((value, symbol))
    scored.sort(key=lambda item: (-item[0], item[1]))
    want = [symbol for value, symbol in scored[:TOP_N] if value > MIN_SCORE]
    positive = sum(1 for value, _ in scored if value > 0)
    breadth_frac = 0.4 + 0.6 * (positive / len(scored)) if scored else 0.4

    sells = [{
        "side": "sell",
        "symbol": symbol,
        "qty": state.positions[symbol].qty,
        "max_slippage_bps": MAX_SLIPPAGE_BPS,
    } for symbol in symbols
        if symbol in state.positions and symbol not in want]
    if sells:
        pending_buys = (want, breadth_frac)
        return sells[:state.hello["caps"]["max_orders_per_bar"]]
    return buy_orders(state, want, breadth_frac)


makefun_bars.run(on_batch)
