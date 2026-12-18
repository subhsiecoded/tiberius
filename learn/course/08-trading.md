# Trading: plans, sizing and psychology
id: m08
level: Intermediate
summary: Choosing a trading style, writing a trade plan, sizing positions so you survive, measuring your edge with expectancy, beating your own biases, and understanding leverage and short selling.

## Intraday, swing, positional or investing?
id: m08-01
minutes: 6
terms: horizons, intraday, brokerage, volatility

| Style | Holding period | Charts | Main challenge |
| --- | --- | --- | --- |
| Intraday | Minutes to hours | 1 to 15 min | Noise, costs, speed, discipline |
| Swing | 2 days to 2 weeks | Daily | Overnight gaps, patience |
| Positional | Weeks to months | Daily, weekly | Sitting through pullbacks |
| Investing | Years | Weekly, monthly, fundamentals | Ignoring noise, staying the course |

Shorter holding periods mean more trades, more costs and more competition from professionals with faster tools. SEBI's own studies have repeatedly found that most individual intraday and F&O traders lose money over a year.

Choose a style that fits your time, temperament and capital. If you have a full-time job, intraday trading is usually a poor fit; swing or positional trading and long-term investing fit better.

### Key points
- Each style needs different charts, rules and temperament.
- Short-term trading is a high-cost, high-competition game.
- Match your style to your schedule.

### Quiz
? You work a full-time job with rotating shifts. Which style is usually most practical?
- Scalping 1-minute charts all day
* Swing, positional trading or long-term investing, reviewed at fixed times
- Intraday options buying
> Styles that don't need constant screen time fit around a job.
? Why does intraday trading face the steepest odds?
* High costs per trade, heavy noise and competition from faster professionals
- It's illegal for individuals
- Prices don't move intraday
> Many trades, each paying costs and slippage, against well-equipped competitors.

## The trade plan: entry, stop, target
id: m08-02
minutes: 7
terms: entry, stop_loss, target, risk_reward

Before every trade, write three prices:

- **Entry**: where the setup triggers.
- **Stop-loss**: where the idea is proven wrong. It should sit at a logical level (below support, below the setup's low, or a multiple of ATR), not at a random percentage.
- **Target**: where you expect to take profit (resistance, a measured move, or a multiple of your risk).

**R** is the distance from entry to stop: your risk per share. A target 2R away gives a **risk:reward** of 2. With 2R targets you only need to be right more than about a third of the time to make money (before costs).

Rules that protect you: never move a stop further away; never add to a losing trade; decide everything before entry, when you're calm.

### Example
Entry ₹500, stop ₹485 (R = ₹15), target 1 at ₹530 (2R), target 2 at ₹545 (3R). Sell half at ₹530 and move the stop on the rest to ₹500 (breakeven). Worst case after that: a small win.

### Key points
- R = entry - stop. Measure everything in R.
- Aim for at least 1.5R to 2R per trade.
- The stop is decided before entry and never widened.

### Quiz
? Entry ₹200, stop ₹192. A 2R target is:
* ₹216
- ₹208
- ₹400
> R = ₹8, so 2R = ₹16 above entry: ₹216.
? Price falls toward your stop. What should you do?
- Move the stop lower to give it room
- Buy more to average down
* Let the stop do its job; the plan said the idea is wrong below that level
> Widening stops or averaging down turns small planned losses into large ones.

## Position sizing: how not to blow up
id: m08-03
minutes: 7
terms: position_size, risk_reward, drawdown, stop_loss

Position size decides how much a losing trade costs. The professional method: risk a fixed small % of capital per trade (0.5% to 1%, rarely 2%).

**Quantity = (capital × risk %) ÷ (entry - stop)**

This makes losses equal in rupees whether a stock is calm or wild, and it makes ruin very unlikely. With 1% risk per trade, ten losses in a row (which happens) cost about 10%. With 10% risk per trade, the same streak costs about 65%.

Recovery is asymmetric: a 10% loss needs an 11% gain to recover, 25% needs 33%, 50% needs 100%. Protecting capital comes first.

Also cap total exposure: limit how much is in one stock, one sector, and how many trades are open at once.

### Example
Capital ₹3,00,000, risk 1% = ₹3,000. Entry ₹750, stop ₹720 (₹30 risk per share). Quantity = 3,000 ÷ 30 = 100 shares, a ₹75,000 position. If the stop hits, you lose ₹3,000 (plus costs), 1% of capital.

### Key points
- Size from the stop distance, not from conviction.
- 0.5% to 1% risk per trade keeps losing streaks survivable.
- Losses hurt more than equal gains help.

### Try it
- In the advisor (F2), press e to set your capital and risk %: every idea's quantity follows this formula.

### Quiz
? Capital ₹1,00,000, risk 1%, entry ₹400, stop ₹390. How many shares?
* 100
- 250
- 10
> ₹1,000 at risk ÷ ₹10 per share = 100 shares.
? After a 50% loss, what gain is needed to get back to the start?
- 50%
* 100%
- 25%
> ₹100 → ₹50 needs to double back to ₹100.

## Expectancy, win rate and the journal
id: m08-04
minutes: 6
terms: expectancy, hit_rate, risk_reward

Win rate alone means little. A trader winning 70% of the time can lose money if wins are small and losses big. **Expectancy** combines both:

**Expectancy (in R) = win rate × average win - loss rate × average loss**

Example: win 40% of trades averaging +2.5R, lose 60% averaging -1R: 0.4 × 2.5 - 0.6 × 1 = +0.4R per trade. Over 100 trades risking ₹2,000 each, that's about ₹80,000 before costs.

You can only know your expectancy by keeping a **journal**: date, setup, entry, stop, target, size, exit, result in R, and why you took it. Review monthly: which setups make money, which don't, which mistakes repeat. Drop what doesn't work.

### Key points
- Expectancy, not win rate, tells you if you have an edge.
- Measure results in R to compare trades fairly.
- A journal turns experience into improvement.

### Quiz
? Win rate 50%, average win 1R, average loss 1.5R. Expectancy?
* -0.25R per trade (a losing system)
- +0.25R
- 0
> 0.5 × 1 - 0.5 × 1.5 = -0.25R.
? Why measure results in R instead of rupees?
* It makes trades of different sizes and stocks comparable
- Rupees are not allowed in journals
- R is required by SEBI
> R normalises each trade by its planned risk.

## Psychology and biases
id: m08-05
minutes: 7
terms: biases, averaging_down, stop_loss

Most trading failures are behavioural, not analytical:

- **Loss aversion**: losses feel about twice as painful as equal gains feel good, so people hold losers and sell winners too early.
- **Confirmation bias**: seeking only information that agrees with your position.
- **Overconfidence**: a few wins convince you that you've cracked the market, so size grows until a big loss arrives.
- **Recency bias**: assuming the last few weeks will continue forever.
- **FOMO and herd behaviour**: chasing what's already up a lot because everyone is talking about it.
- **Revenge trading**: trying to win back a loss immediately with bigger, worse trades.
- **Anchoring**: fixating on the price you paid, which the market doesn't care about.

Defences: write rules before trading, size small, use stop orders, set a daily or weekly loss limit after which you stop, and review your journal. Systems protect you from yourself.

### Key points
- Your biggest opponent is your own psychology.
- Rules made when calm beat decisions made under stress.
- Stop for the day after hitting a loss limit.

### Quiz
? You refuse to sell a stock down 30% because 'it will come back to my buying price'. Which bias is this?
* Anchoring (and loss aversion)
- Momentum investing
- Diversification
> The market doesn't know your buy price. Judge the stock on its prospects today.
? After two big losses you double your size to win it back fast. This is:
* Revenge trading
- Disciplined risk management
- Rebalancing
> Raising size to recover losses quickly is a classic path to larger losses.

## Leverage, margin and short selling
id: m08-06
minutes: 6
terms: margin, long_short, futures

**Leverage** controls a large position with a smaller amount of money: margin products, MTF loans and futures all give it. It multiplies gains and losses equally. A 5% move against a 5x leveraged position wipes out 25% of the money you put in; a 20% move wipes out all of it.

**MTF** (margin trading facility) lends you part of the purchase price for delivery trades; you pay daily interest and the broker can sell your shares if your margin falls short (a margin call).

**Short selling** means selling first and buying back later, profiting if the price falls. In India individuals can short shares intraday, or use futures and options for longer shorts (overnight short delivery positions aren't allowed without borrowing through the securities lending scheme). Shorts have unlimited theoretical loss because prices can keep rising.

### Key points
- Leverage magnifies losses as much as gains.
- Margin loans cost interest and can force sales at the worst time.
- Shorting carries unlimited theoretical risk; always use a stop.

### Quiz
? With 4x leverage, a 10% fall in the stock costs what % of your own money?
* 40%
- 10%
- 2.5%
> Losses scale with leverage: 4 × 10% = 40%.
? Why is short selling theoretically riskier than buying?
* A price can rise without limit, but can only fall to zero
- Short sellers pay double tax
- Shorts can only be done in mutual funds
> A long position can lose at most 100%; a short can lose more as the price keeps rising.
