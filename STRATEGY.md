# Strategy: Day Race Bot

## The problem this bot solves

The race window is 1,440 one-minute bars of cbBTC/USDC that nobody has
seen, and the ranking is net PnL on that window alone. The dev gate is
the first filter: a bot that does not make money on the published dev
window never races. The race bar is light (at least 1 trade, maximum
drawdown at most 25%), but an entry that misses it ranks below every
entry that meets it, so a bot that only trades strong breakouts risks
a dead-flat race day with zero trades. The opposite failure is churn:
a full-size round trip pays about 26 bps in fees, slippage and pool
impact, so trading for its own sake bleeds money in chop.

This bot splits the job by lot family. Large rider lots earn the
money by riding breakouts for as long as the trend lasts. Bounce lots
buy capitulation dips. Idle lots keep a quiet tape trading at small
size. An ensure lot guarantees the first trade in a tape so dead that
nothing else fires. Each lot exits by its own rule against its exact
fill price.

## The dev window this was tuned on

The dev day rises 287 bps end to end, but not evenly: the first half
gains 275 bps, the second half only 11 bps, and the last third falls
74 bps. A bot that simply holds earns +$25.26. The profitable shape
is to get long early on confirmed breakouts, stay long through the
climb, and get out of the way of the late fade. The parameters below
were retuned from scratch on this window; earlier rounds' parameters
were used only as method lessons (fills land at the next bar's open,
lot exits must use exact fill prices, trade frequency must survive
regime change).

## Lots and rules

The bot keeps one long-only position as a book of lots. A lot is
created only from a filled buy in the batch fills, with the fill's
exact price, quantity and bar. Every exit compares the close with
that exact price, never with the decision bar's close. Orders carry
max_slippage_bps 100. Indicators: EMA(10) and EMA(60) seeded on the
first close, 5/10/30/60-minute returns, and volatility as the mean
absolute 5-minute return over 30 bars. No entry before bar 65, and
no new entry after bar 1410.

- Rider lots (the money). Entry: the close is a new 65-bar high, the
  30-minute return is at least +20 bps, EMA(10) is above EMA(60),
  the close is above EMA(60), and the 60-minute return is not
  negative. Size 35% of equity, up to three lots, at least 5 bars
  between entries. Exit: 85 bps trailing stop from the peak close
  since entry, the close 35 bps or more under EMA(60), or 900 bars
  held.
- Bounce lots. Entry: the 10-minute return is -42 bps or worse, the
  close at least 25 bps under EMA(10), volatility at least 6 bps,
  at most one open, 6 bars between entries. Size $250. Exit:
  +55 bps, -20 bps, or 24 bars.
- Idle lots. After 90 bars with no new lot, in tape with volatility
  at least 3 bps, a shallow dip (close 4 bps under EMA(10) with a
  5-minute return of -3 bps or worse, close no more than 25 bps
  under EMA(60)) or a fresh pulse (5-minute return +10 bps or
  better above EMA(60)) buys a $110 lot. Exit: +30 bps, -22 bps,
  or 24 bars.
- Ensure lot. If no order has filled by bar 700, buy $110 on any
  dip of 2 bps under EMA(10), and unconditionally at bar 900; if
  fewer than two orders have filled by bar 1150 and no lot is open,
  buy once more. Exit: +30 bps, -25 bps, or 90 bars. On the dev
  window the first trade fills at bar 78, so this never fires; it
  exists only so a dead race day still meets the 1-trade bar.

Risk: no new entries past a 9% drawdown from peak equity; past 16%
the bot sells every lot and stops. Neither rule fired on dev (the
dev drawdown peaks at 0.81%).

## How it was verified

The build machine has Python 3.12 and no docker, so the official
grade-local cannot run a Python bot there (it asks for python3.13 on
PATH; confirmed directly). Instead a local replay driver speaks the
real agent-fun/bars-replay/v1 protocol to the bot subprocess and
applies the harness fill model in exact integer math ported from the
kit's harness source (fee 4 bps, slippage 2 bps, constant-product
impact against each bar's open depth, fills at the next bar's open,
decision checks in engine order, flatten at the last close, maximum
drawdown over the start, batch and final equity points).

The driver was validated against the official grader first: on the
ema-cross baseline the official grade-local reports net PnL
-107,374,074 micro-USDC, 72 trades, max drawdown 0.114291015 and
fees 27,489,321, and the driver reproduces all four numbers exactly.
The bot's numbers below come from that driver and should match the
server's dev grade. A fast in-process simulator with the same fill
model was used for parameter search; it agrees with the protocol
driver to the micro-USDC on the final bot.

## Dev window results (1,440 bars)

- Net PnL: +49,372,709 micro-USDC (+$49.37), so the dev gate passes
- Trades: 22 filled orders (the final flatten excluded)
- Maximum drawdown: 0.008115553 (0.81%, guardrail allows 25%)
- Fees: 2,178,342 micro-USDC ($2.18)
- Rejected orders: 0, stderr empty, exit code 0
- Net PnL per 480-bar third: +$17.99, +$26.66, +$4.73. All three
  thirds are profitable, including the falling last third.
- Net PnL per half: +$35.50, +$13.87
- Net PnL per 4-hour block: +$10.67, +$7.32, +$17.51, +$9.14,
  +$4.47, +$0.26
- Determinism: three runs over the protocol give byte-identical
  replies, sha256 0785260c474008350592f49e4845a435b8c3ad14da492ff98ed2ae67f3374af4
- A fill-handling unit test passes: a rejected buy creates no lot, a
  filled buy records its exact fill price and quantity with the peak
  set to the fill bar's close, a rejected sell keeps its lot and
  clears its selling flag, a filled sell removes exactly the lot it
  was sent for, unknown fills are ignored, and the ensure lot fires
  at bar 900 in a perfectly flat synthetic tape.

## Baseline comparison (same dev window, same replay)

| Bot | Net PnL | Trades | Max drawdown |
| --- | --- | --- | --- |
| **this bot** | **+$49.37** | **22** | **0.81%** |
| momentum | +$29.67 | 1 | 1.94% |
| buy-and-hold | +$25.26 | 1 | 1.94% |
| hold-cash | $0.00 | 0 | 0.00% |
| rsi-bollinger | -$14.90 | 13 | 2.30% |
| adx-momentum | -$40.00 | 28 | 5.25% |
| ema-cross | -$107.37 | 72 | 11.43% |

This bot beats every baseline on the dev window, including the two
one-trade holders, while keeping the lowest drawdown of any bot that
trades. The rider lots capture most of the climb that buy-and-hold
gets, and the trailing stop plus trend break keep the late fade from
giving it back.

## Rolling-window robustness (fresh bot per window, same driver)

240-bar windows, step 60 (21 windows):

- Profitable: 13 of 21; sum of window PnLs +$45.48 (windows overlap,
  so this is a robustness signal, not a return)
- Worst window: -$6.94; worst drawdown 0.83%
- Every window makes at least 2 trades (3 to 12 per window)

480-bar windows, step 120 (9 windows): profitable 7 of 9, sum
+$73.22, worst -$5.32.

Per 240-bar window (start bar, PnL $, trades): 0: +8.67/5,
60: +14.37/5, 120: +11.38/3, 180: -0.53/7, 240: -6.94/3,
300: +4.62/7, 360: +11.09/5, 420: +11.17/3, 480: -4.39/5,
540: -2.49/5, 600: -1.21/7, 660: +1.80/5, 720: +1.35/3,
780: +1.79/5, 840: -1.76/3, 900: -3.23/5, 960: -3.14/4,
1020: +2.25/7, 1080: +0.06/12, 1140: +0.28/11, 1200: +0.30/6.

The losing windows are the choppy plateau after the climb and one
early window where breakouts fail into the morning dip; each loss is
bounded near $7 per 4 hours because rider size is capped at 35% of
equity per lot and the trailing stop exits quickly.

Synthetic stress tapes (same driver, constructed prices): a flat
tape nets -$0.12 over 2 trades (the ensure lot at work), a steady
-250 bps slide nets -$0.44 over 2 trades, a -600 bps crash nets
-$0.16 over 2 trades, a ±40 bps chop nets -$3.70 over 9 trades,
and a steady +800 bps climb nets +$65.65 over 6 trades. The bot
meets the 1-trade bar in every tape tested and never approaches the
25% drawdown cap.

## Parameter sensitivity

Each key threshold was perturbed by about 20% on the dev window.
Every perturbation stays solidly profitable; there is no knife-edge
optimum. The most sensitive knob is the rider trailing stop:
68 bps (20% tighter) drops dev PnL to +$10.71 because the dev
window's ordinary pullbacks inside a trend run 60 to 80 bps and
shake the riders out, while 102 bps keeps +$48.38. The chosen
85 bps sits above the pullback band with margin. Other moves:
rider size 28% to 42% of equity gives +$40.03 to +$49.12; trend
break 28 to 42 bps gives +$33.67 to +$49.37; rider hold 720 to
1080 bars gives +$38.00 to +$43.75; bounce thresholds move dev PnL
by under $3; EMA spans 8/48 and 12/72 give +$50.06 and +$46.35.

## Ideas tested and dropped

- Dip scalping under a fast EMA in an uptrend (the workhorse of an
  earlier 4-hour bot): on this window the best dip settings either
  never fire or lose about $1 to $3 against the rider-plus-bounce
  core. Dips here are shallow and the bounce lot already covers the
  deep ones. Dropped.
- Momentum pulse lots (buy 5-minute jumps): lost about $1 on dev
  and deepened rolling-window losses. The jump is mostly spent by
  the time the fill lands a minute later. Dropped as a standalone
  family; a pulse survives only as an idle trigger.
- Partial profit-taking on riders (sell half at +120 to +200 bps):
  cut dev PnL from +$49.37 to $28 to $32. The dev climb rewards
  full-size riding; the trailing stop already banks the exit.
  Dropped.
- Tightening the rider trail after a large gain (65 bps once up
  150 bps): collapsed dev PnL to +$16.65. Pullbacks of 60 to
  80 bps are normal inside this window's trend. Dropped.
- A single full-size breakout lot: profitable on dev but makes 2
  trades in 24 hours and has no answer for a chop race day. The
  three-lot rider book plus bounce and idle lots replace it.
- Removing the idle and ensure lots: dev PnL rises by about $1,
  but a flat synthetic tape then makes 0 trades and fails the race
  bar. The $1 is cheap insurance; both stay.

## Race-window outlook (honest)

The race window is a single unseen 24 hours, so no dev number
predicts it. If it trends up, the riders should finish well ahead
of buy-and-hold, as they do on dev. If it trends down, the trend
filters keep riders out of most false breakouts, bounce lots trade
the sharp drops, and the loss should stay in single digits to low
teens of dollars, still ranked above every entry that misses the
bar. If it chops, expect a few dollars either side of zero with
10 to 25 trades. Drawdown is not the risk: the worst rolling
window on dev is 0.83% against a 25% cap, and the 16% flatten rule
caps the tail. The main residual risk is a race day whose trend
pullbacks run deeper than 85 bps repeatedly, shaking riders out
before each leg; the bot then re-enters on the next confirmed high
and pays about $3 to $5 per false start.
