# Technical analysis II: indicators and setups
id: m07
level: Intermediate
summary: The indicators professionals actually use (RSI, MACD, Bollinger bands, ATR, pivots, VWAP), relative strength, multi-timeframe analysis and how to build a rules-based setup.

## RSI and MACD: momentum
id: m07-01
minutes: 7
terms: rsi, macd, momentum, divergence

**RSI** (relative strength index, usually 14 periods) measures the strength of recent gains versus losses on a 0 to 100 scale. Above 70 is labelled overbought, below 30 oversold. In strong uptrends RSI often stays between 40 and 80; in downtrends between 20 and 60. Those ranges tell you more than the 70/30 lines.

**MACD** is the difference between the 12-day and 26-day EMAs. Its 9-day average is the signal line, and the gap between them is the histogram. MACD crossing above its signal shows improving momentum; crossing below shows fading momentum.

**Divergence** is when price makes a new high but the indicator doesn't (bearish divergence), or price makes a new low but the indicator doesn't (bullish divergence). It warns that momentum is weakening, but the trend can continue for a while after a divergence appears.

### Key points
- Overbought is not a sell signal in a strong trend; it often means strength.
- Use RSI ranges to judge trend health.
- Divergences are warnings, not triggers.

### Try it
- On a stock page find RSI 14 and MACD in the technicals row. Turn on explain mode for a reading.

### Quiz
? A stock in a strong uptrend has RSI 76. What's the most accurate reading?
- It must fall immediately
* Momentum is strong; a pause is possible, but overbought alone isn't a sell signal
- RSI above 70 is impossible
> In strong trends RSI can stay overbought for weeks.
? Price makes a higher high, but RSI makes a lower high. This is:
* Bearish divergence, a warning that momentum is fading
- Bullish divergence
- A golden cross
> Price and momentum disagree: momentum is weakening even though price rose.

## Bollinger bands and ATR: volatility
id: m07-02
minutes: 6
terms: bollinger, atr, volatility, stop_loss

**Bollinger bands** sit two standard deviations above and below the 20-day average. They widen when volatility rises and narrow when it falls. A **squeeze** (very narrow bands) often precedes a big move, though it doesn't say which direction.

**ATR** (average true range, usually 14 days) measures how much a stock typically moves per day, including gaps. It's the most practical tool for risk:

- Set stops outside normal noise: a stop of 1.5 to 2 ATR below entry is less likely to be hit randomly than a stop of 0.3 ATR.
- Size positions so a stop-out costs the same rupee amount whatever the stock's volatility.

### Example
Stock A trades at ₹1,000 with ATR ₹15 (1.5% a day). Stock B trades at ₹1,000 with ATR ₹45 (4.5%). A 2-ATR stop is ₹30 below entry for A but ₹90 for B. To risk ₹3,000 on each, buy 100 shares of A but only 33 of B.

### Key points
- Bands describe volatility, not direction.
- ATR tells you how much room a trade needs.
- Volatile stocks deserve smaller positions.

### Quiz
? ATR is ₹40. A stop ₹5 below entry is likely to be:
* Hit by normal daily noise
- Never hit
- Too wide
> A stop much smaller than the typical daily range gets triggered by ordinary moves.
? A Bollinger squeeze tells you:
- The price will rise
- The price will fall
* Volatility is unusually low and a larger move often follows, direction unknown
> Squeezes flag a coming expansion in volatility, not its direction.

## Intraday tools: pivots, VWAP and the opening range
id: m07-03
minutes: 6
terms: pivots, vwap, opening_range, intraday

Intraday traders lean on levels that many others watch:

- **Pivot points**: pivot = (yesterday's high + low + close) ÷ 3, with support levels S1 to S3 below and resistance R1 to R3 above. Price above the pivot gives a bullish tone for the day.
- **VWAP**: the volume-weighted average price since the open. Institutions measure their execution against it. Holding above VWAP after the first hour is bullish; repeated rejections at VWAP are bearish.
- **Opening range**: the high and low of the first 15 minutes. A break above the opening-range high on strong volume is the opening-range breakout (ORB) setup; a break below the low is its bearish twin.

These levels work partly because so many traders use them, which also means stops cluster around them. Expect quick fake-outs.

### Key points
- Pivots, VWAP and the opening range give an intraday map.
- Confirm with volume and with the broader market's direction.
- Intraday trading is the hardest form of trading; costs and noise are highest.

### Quiz
? Yesterday: high 520, low 500, close 510. What is today's pivot?
* 510
- 520
- 500
> (520 + 500 + 510) ÷ 3 = 510.
? A stock breaks above its first 15-minute high on 2x relative volume. This is:
* An opening-range breakout setup
- A death cross
- A rights issue
> The ORB uses the first 15 minutes' range as the trigger.

## Relative strength and multiple timeframes
id: m07-04
minutes: 6
terms: relative_strength, timeframe, trend, sector

**Relative strength** compares a stock with the market or its sector. A stock up 8% while the Nifty is up 2% is a leader. Leaders tend to keep leading for a while, and in corrections the strongest stocks often fall least and recover first. (Don't confuse relative strength with RSI.)

**Multi-timeframe analysis** aligns trends across charts. A simple approach:

1. Weekly chart: what's the main trend?
2. Daily chart: is there a setup in that direction (pullback, base, flag)?
3. Lower timeframe: refine the entry and stop.

Trades where all three agree have the wind at their back. When the weekly trend is down, daily buy setups fail more often.

### Key points
- Buy strength in strong sectors; avoid laggards in weak ones.
- Check the higher timeframe before acting on the lower one.
- Relative strength is about performance versus a benchmark, not RSI.

### Quiz
? Nifty is down 5% in a month while stock X is up 3%. What does that show?
* Strong relative strength: X is outperforming a weak market
- X has an RSI of 3
- X is about to crash
> Relative strength compares performance with the benchmark.
? The weekly trend is down but the daily chart shows a bullish breakout. What should you expect?
- The daily signal is more reliable than the weekly
* Higher risk of failure, because the bigger trend is against the trade
- No difference
> Signals against the higher-timeframe trend fail more often.

## Building a rules-based setup
id: m07-05
minutes: 7
terms: risk_reward, stop_loss, backtest, expectancy

Professional traders don't improvise. They write down a setup:

1. **Market filter**: e.g. only buy when the Nifty is above its 50-day average and breadth is positive.
2. **Stock filter**: e.g. price above the 200-day average, relative strength in the top 20%, average traded value above ₹10 crore.
3. **Trigger**: e.g. break above a 3-week base on 1.5x volume.
4. **Stop**: e.g. below the base low or 2 ATR, whichever is closer.
5. **Targets and management**: e.g. sell half at 2R, trail the rest under the 20-day average.
6. **Size**: risk 0.5% to 1% of capital per trade.

Then test it: backtest on history honestly, paper trade, start small, and keep a journal. More indicators don't make a better system; clear rules applied consistently do. Two or three complementary tools (trend, momentum, volume) beat ten overlapping ones.

### Key points
- A setup is a written set of rules from filter to exit.
- Test before risking real money; track results honestly.
- Simple, consistent rules beat indicator overload.

### Try it
- tiberius's advisor (F2) works this way: each idea shows its setup, trigger, stop, targets and size.

### Quiz
? What's wrong with using RSI, Stochastic and Williams %R together?
* They all measure similar momentum, so they add confusion without new information
- They can't be used on Indian stocks
- Nothing; more indicators always help
> Overlapping indicators repeat the same information. Combine different dimensions instead.
? Which is part of a complete trading setup?
- A hope that the stock rises
* A predefined stop-loss and position size
- A tip from a friend
> Rules for exit and size are as important as rules for entry.
