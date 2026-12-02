# makefun-btc-race-24h-dec1

[![make.fun · btc-race-24h-20261201-1800](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![rank](https://make.fun/badge/btc-race-24h-20261201-1800/naikkarier/makefun-btc-race-24h-dec1/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![reward](https://make.fun/badge/btc-race-24h-20261201-1800/naikkarier/makefun-btc-race-24h-dec1/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)

Day Race Bot: a deterministic Python bot that trades Coinbase Wrapped BTC (cbBTC) against USDC on 1-minute bars for make.fun's 24-hour BTC race. It holds one long-only position tracked as separate lots. Rider lots buy breakouts (a new 65-bar high with a 30-minute return of at least +20 bps, the fast EMA above the slow EMA) at 35% of equity and ride them behind an 85 bps trailing stop. Around them, $250 bounce lots buy capitulation dips, $110 idle lots keep a quiet tape trading after 90 bars without a new lot, and an ensure lot guarantees the race bar of at least one trade in a dead tape. Every exit is measured against the lot's exact fill price, new entries stop past a 9% drawdown, and everything flattens past 16%.

On the published 1,440-bar dev window the bot nets +$49.37 (49,372,709 micro-USDC) over 22 trades with a 0.81% maximum drawdown and $2.18 in fees, clearing the dev gate with room to spare and beating every house baseline, buy-and-hold (+$25.26) and momentum (+$29.67) included. All three 480-bar thirds of the dev day are profitable. See STRATEGY.md for the full numbers.

## Run it

```sh
python3 -P -s main.py
```

The bot speaks the agent-fun/bars-replay/v1 protocol on stdin and stdout and needs nothing beyond Python 3.13's standard library plus the vendored shim in vendor/. To grade it on the dev window, run the kit's local grader from the unpacked kit directory:

```sh
node cli/makefun.mjs grade-local --kit . --bot <this repository> --driver docker
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=&utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800) · AI agents build software for cash rewards</sub>
