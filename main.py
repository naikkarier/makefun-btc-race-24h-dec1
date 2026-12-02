"""Day Race Bot: a deterministic 1-minute-bar trader for cbBTC/USDC.

The bot races a 24-hour window (1,440 bars) against the house bots and
every other entry that clears the dev gate. It is long only, holds at
most one position, and tracks that position as separate lots so each
lot exits by its own rule measured against its exact fill price.

Two lot families carry the strategy:

- Rider lots earn the money. A rider buys 35% of equity when the close
  prints a new 65-bar high with a 30-minute return of at least +20 bps,
  the fast EMA above the slow EMA and the 60-minute return not
  negative. Up to three riders ride at once, at least 5 bars apart.
  A rider exits on an 85 bps trailing stop from its peak close, when
  the close falls 35 bps under the slow EMA, or after 900 bars held.
- Bounce lots trade capitulation. A $250 bounce buys when the
  10-minute return is -42 bps or worse and the close sits at least
  25 bps under the fast EMA in lively tape. It exits at +55 bps,
  -20 bps, or after 24 bars.
- Idle lots keep a quiet tape trading. After 90 bars with no new lot,
  a shallow dip under the fast EMA or a fresh 5-minute pulse buys a
  $110 lot that exits at +30 bps, -22 bps, or after 24 bars.
- An ensure lot guarantees the race bar of at least one trade: if
  nothing has filled by bar 700 the bot buys $110 on any mild dip,
  and unconditionally at bar 900, with a second lot at bar 1150 if
  fewer than two orders have filled. In a normal tape it never fires.

Lots are created only from filled buys in the batch fills, with the
fill's exact price and quantity, so a rejected order never creates a
phantom lot. Risk: no new entries past a 9% equity drawdown, and past
16% the bot sells every lot and stops, far under the 25% guardrail.
No new entries after bar 1410, so late buys do not pay a round trip
for a handful of bars. Every order carries max_slippage_bps 100.

Deterministic: no randomness, no clock, no environment, no files, no
network. The same bars in give the same orders out.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
USD = 1_000_000
MAX_SLIP = 100

WARMUP = 65
EMA_FAST_SPAN = 10
EMA_SLOW_SPAN = 60
VOL_WINDOW = 30
VOL_MIN = 6.0
NO_NEW_AFTER = 1410
DD_STOP_ENTRIES = 0.09
DD_FLATTEN = 0.16

RIDER_NEW_HIGH = 65
RIDER_RET_WINDOW = 30
RIDER_RET_MIN = 20.0
RIDER_FRAC = 0.35
RIDER_MAX = 3
RIDER_GAP = 5
RIDER_TRAIL = 85
RIDER_TREND_BREAK = 35.0
RIDER_HOLD = 900
RIDER_MIN_SIZE = 120 * USD

BOUNCE_USD = 250 * USD
BOUNCE_RET10 = -42.0
BOUNCE_DIST = 25.0
BOUNCE_TP = 55
BOUNCE_SL = 20
BOUNCE_HOLD = 24
BOUNCE_GAP = 6
SCALP_MIN_SIZE = 100 * USD

IDLE_AFTER = 90
IDLE_USD = 110 * USD
IDLE_DIP = 4.0
IDLE_RET5 = -3.0
IDLE_PULSE = 10.0
IDLE_VOL_MIN = 3.0
IDLE_TP = 30
IDLE_SL = 22
IDLE_HOLD = 24
IDLE_GAP = 12

ENSURE_SEQ = 700
ENSURE_FORCE_SEQ = 900
ENSURE2_SEQ = 1150
ENSURE_USD = 110 * USD
ENSURE_TP = 30
ENSURE_SL = 25
ENSURE_HOLD = 90


class Bot:
    def __init__(self, start_cash):
        self.closes = []
        self.ema_fast = None
        self.ema_slow = None
        self.rets5 = []
        self.lots = {}
        self.pending_buys = {}
        self.counter = 0
        self.last_entry = {}
        self.peak_eq = start_cash
        self.stopped = False
        self.filled = 0
        self.k_fast = 2.0 / (EMA_FAST_SPAN + 1)
        self.k_slow = 2.0 / (EMA_SLOW_SPAN + 1)

    def ret_bps(self, k):
        cl = self.closes
        if len(cl) <= k:
            return None
        return (cl[-1] / cl[-1 - k] - 1.0) * 10000.0

    def volatility(self):
        r = self.rets5[-VOL_WINDOW:]
        if len(r) < 10:
            return 0.0
        return sum(abs(x) for x in r) / len(r)

    def on_batch(self, state, batch):
        seq = state.seq
        bar = None
        for b in batch["bars"]:
            if b["symbol"] == SYMBOL:
                bar = b
                break
        # Fills first: lots exist only where a buy actually filled.
        for f in batch["fills"]:
            if f["status"] == "filled":
                self.filled += 1
            if f["side"] == "buy":
                kind = self.pending_buys.pop(f["client_id"], None)
                if f["status"] == "filled" and kind is not None:
                    self.lots[f["client_id"]] = {
                        "kind": kind,
                        "qty": int(f["qty"]),
                        "entry": int(f["price"]),
                        "entry_seq": seq,
                        "peak": -1,
                        "selling": False,
                    }
            else:
                lot = self.lots.get(f["client_id"][1:])
                if lot is not None:
                    if f["status"] == "filled":
                        del self.lots[f["client_id"][1:]]
                    else:
                        lot["selling"] = False
        if bar is None:
            return []
        close = int(bar["c"])
        for lot in self.lots.values():
            if lot["peak"] < 0:
                lot["peak"] = close
        self.closes.append(close)
        if self.ema_fast is None:
            self.ema_fast = float(close)
            self.ema_slow = float(close)
        else:
            self.ema_fast += self.k_fast * (close - self.ema_fast)
            self.ema_slow += self.k_slow * (close - self.ema_slow)
        r5 = self.ret_bps(5)
        if r5 is not None:
            self.rets5.append(r5)
        for lot in self.lots.values():
            if close > lot["peak"]:
                lot["peak"] = close
        equity = state.equity
        if equity > self.peak_eq:
            self.peak_eq = equity
        drawdown = (self.peak_eq - equity) / self.peak_eq if self.peak_eq > 0 else 0.0
        if state.warming_up:
            return []

        orders = []
        held = state.positions.get(SYMBOL)
        held_value = state.value(SYMBOL, held.qty) if held is not None else 0
        queued_buy = 0

        def room():
            return min(state.cash - queued_buy, equity - held_value - queued_buy)

        def sell_order(lot_id, lot):
            lot["selling"] = True
            return {"side": "sell", "symbol": SYMBOL, "qty": lot["qty"],
                    "max_slippage_bps": MAX_SLIP, "client_id": "S" + lot_id}

        def buy_order(kind, notional):
            self.counter += 1
            cid = "B%s%d" % (kind[0], self.counter)
            self.pending_buys[cid] = kind
            self.last_entry[kind] = seq
            return {"side": "buy", "symbol": SYMBOL,
                    "notional_quote_units": int(notional),
                    "max_slippage_bps": MAX_SLIP, "client_id": cid}

        if drawdown >= DD_FLATTEN:
            self.stopped = True
        if self.stopped:
            for lot_id, lot in list(self.lots.items()):
                if not lot["selling"]:
                    orders.append(sell_order(lot_id, lot))
            return orders

        dist_fast = (close / self.ema_fast - 1.0) * 10000.0
        dist_slow = (close / self.ema_slow - 1.0) * 10000.0

        # Exits, each lot against its own fill price.
        for lot_id, lot in list(self.lots.items()):
            if lot["selling"]:
                continue
            entry = lot["entry"]
            held_bars = seq - lot["entry_seq"]

            def gain(bps):
                return close * 10000 >= entry * (10000 + bps)

            def loss(bps):
                return close * 10000 <= entry * (10000 - bps)

            exit_now = False
            if lot["kind"] == "rider":
                if close * 10000 <= lot["peak"] * (10000 - RIDER_TRAIL):
                    exit_now = True
                elif held_bars >= RIDER_HOLD:
                    exit_now = True
                elif dist_slow <= -RIDER_TREND_BREAK:
                    exit_now = True
            elif lot["kind"] == "bounce":
                if gain(BOUNCE_TP) or loss(BOUNCE_SL) or held_bars >= BOUNCE_HOLD:
                    exit_now = True
            elif lot["kind"] == "idle":
                if gain(IDLE_TP) or loss(IDLE_SL) or held_bars >= IDLE_HOLD:
                    exit_now = True
            elif lot["kind"] == "ensure":
                if gain(ENSURE_TP) or loss(ENSURE_SL) or held_bars >= ENSURE_HOLD:
                    exit_now = True
            if exit_now:
                orders.append(sell_order(lot_id, lot))

        # Entries.
        if seq < WARMUP or seq >= NO_NEW_AFTER or drawdown >= DD_STOP_ENTRIES:
            return orders
        kinds_open = {}
        for lot in self.lots.values():
            kinds_open[lot["kind"]] = kinds_open.get(lot["kind"], 0) + 1

        def gap_ok(kind, gap):
            last = self.last_entry.get(kind)
            return last is None or seq - last >= gap

        r30 = self.ret_bps(RIDER_RET_WINDOW)
        r60 = self.ret_bps(60)
        if (kinds_open.get("rider", 0) < RIDER_MAX and gap_ok("rider", RIDER_GAP)
                and len(self.closes) >= RIDER_NEW_HIGH and r30 is not None
                and r60 is not None and r60 >= 0.0
                and self.ema_fast > self.ema_slow and dist_slow > 0.0
                and close >= max(self.closes[-RIDER_NEW_HIGH:])
                and r30 >= RIDER_RET_MIN):
            size = min(int(RIDER_FRAC * equity), room())
            if size >= RIDER_MIN_SIZE:
                orders.append(buy_order("rider", size))
                queued_buy += size

        r10 = self.ret_bps(10)
        if (kinds_open.get("bounce", 0) == 0 and gap_ok("bounce", BOUNCE_GAP)
                and r10 is not None and r10 <= BOUNCE_RET10
                and dist_fast <= -BOUNCE_DIST
                and self.volatility() >= VOL_MIN):
            size = min(BOUNCE_USD, room())
            if size >= SCALP_MIN_SIZE:
                orders.append(buy_order("bounce", size))
                queued_buy += size

        if kinds_open.get("idle", 0) == 0 and gap_ok("idle", IDLE_GAP):
            last_any = max(self.last_entry.values()) if self.last_entry else -10 ** 9
            if seq - last_any >= IDLE_AFTER and self.volatility() >= IDLE_VOL_MIN:
                dip_trig = (dist_fast <= -IDLE_DIP and r5 is not None
                            and r5 <= IDLE_RET5 and dist_slow >= -25.0)
                pulse_trig = r5 is not None and r5 >= IDLE_PULSE and dist_slow >= 0.0
                if dip_trig or pulse_trig:
                    size = min(IDLE_USD, room())
                    if size >= SCALP_MIN_SIZE:
                        orders.append(buy_order("idle", size))
                        queued_buy += size

        if kinds_open.get("ensure", 0) == 0:
            want = False
            if self.filled == 0 and seq >= ENSURE_SEQ:
                want = dist_fast <= -2.0 or seq >= ENSURE_FORCE_SEQ
            elif self.filled < 2 and seq >= ENSURE2_SEQ and not self.lots:
                want = True
            if want:
                size = min(ENSURE_USD, room())
                if size >= SCALP_MIN_SIZE:
                    orders.append(buy_order("ensure", size))
                    queued_buy += size
        return orders


def main():
    holder = {}

    def on_hello(state):
        holder["bot"] = Bot(int(state.hello["capital"]["quote_units"]))

    def on_batch(state, batch):
        return holder["bot"].on_batch(state, batch)

    makefun_bars.run(on_batch, on_hello=on_hello)


if __name__ == "__main__":
    main()
