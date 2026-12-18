# Advanced: how professionals see the market
id: m11
level: Advanced
summary: Market microstructure, factor and quant investing, backtesting traps, event-driven situations, IPOs in depth, spotting manipulation and scams, and the other assets that complete a portfolio.

## Market microstructure: liquidity, impact and auctions
id: m11-01
minutes: 8
terms: liquidity, impact_cost, circuit, closing_auction, order_book

Microstructure is the plumbing of how trades actually happen, and it matters most when you trade size.

- **Liquidity** is the ability to trade quickly without moving the price. Measure it with average daily traded value, the bid-ask spread and order-book depth, not just volume.
- **Impact cost** is how much your own order moves the price. NSE publishes impact cost for index stocks; for a large order in a small-cap it can be several percent.
- **Price bands and circuit filters** cap daily moves for many stocks (2%, 5%, 10% or 20%). Stocks with derivatives have no fixed band but are protected by dynamic price bands. Market-wide circuit breakers halt all trading if the Nifty or Sensex falls 10%, 15% or 20%.
- **Call auctions**: the pre-open session sets the open; from 7 December 2026 a closing auction sets the official close for eligible stocks. Index and derivative settlement prices use averages, not the last trade.
- **Algorithmic and high-frequency trading** provide much of the liquidity in large stocks. Retail algo trading is permitted through brokers under SEBI's framework.

Practical rule: never let one position be larger than a small fraction (say 1% to 5%) of that stock's average daily traded value, or you won't be able to exit when you need to.

### Key points
- Liquidity is about traded value, spread and depth together.
- Your own order can move illiquid prices against you.
- Know the auction and circuit rules for what you trade.

### Quiz
? A small-cap trades ₹40 lakh a day on average. Why is a ₹20 lakh position risky?
* It's half a day's volume; exiting quickly would move the price sharply against you
- Small-caps can't be sold
- SEBI forbids it
> Position size relative to daily traded value determines how easily you can exit.
? What does a market-wide circuit breaker do?
* Halts trading across the market when the index falls by set thresholds
- Stops one stock from rising
- Cancels all orders at 3:30 pm
> Index-based circuit breakers pause all trading at 10%, 15% and 20% falls.

## Factor investing and quant strategies
id: m11-02
minutes: 8
terms: factor_investing, momentum, quant_model, smart_beta

Decades of research found that certain characteristics, called **factors**, have historically been associated with higher long-run returns:

- **Value**: cheap stocks relative to fundamentals.
- **Momentum**: stocks that rose most over the past 6 to 12 months (excluding the last month).
- **Quality**: profitable, low-debt companies with stable earnings.
- **Low volatility**: calmer stocks have often delivered similar returns with lower risk.
- **Size**: smaller companies, with much more volatility.

**Smart beta** index funds in India (momentum, quality, low-volatility and value indices on NSE) package these rules cheaply.

**Quant investing** builds systematic models: compute features for every stock, rank them, and rebalance mechanically. tiberius's own model is an example: it ranks stocks on momentum, trend, volatility and volume features and grades itself out-of-sample.

Factors go through long dry spells (momentum crashes at sharp market turns, value lagged for much of the 2010s), so diversifying across factors helps.

### Key points
- Factors are systematic, research-backed return drivers.
- Smart-beta funds give rule-based factor exposure cheaply.
- Every factor has painful periods; combine them.

### Try it
- The F2 advisor header shows the quant model's report card: rank IC, t-stat and hit rate per horizon.

### Quiz
? Momentum investing buys:
* Stocks that have risen most over roughly the past 6 to 12 months
- The cheapest stocks by P/B
- Stocks that fell most last week
> Momentum is the tendency of recent winners to keep outperforming for a while.
? Why combine several factors instead of one?
* Each factor has long periods of underperformance; they don't all lag at the same time
- SEBI requires at least three
- Factors always move together
> Diversifying across factors smooths the dry spells.

## Backtesting without fooling yourself
id: m11-03
minutes: 8
terms: backtest, lookahead_bias, survivorship_bias, overfitting, edge

A **backtest** runs a strategy on historical data to see how it would have done. It's essential, and it's the easiest place to fool yourself.

The classic traps:

- **Look-ahead bias**: using information that wasn't available at the time, like a quarter's results before they were announced, or today's index members for past dates.
- **Survivorship bias**: testing only on stocks that exist today, ignoring the ones that went bust or were delisted. Results look far better than reality.
- **Overfitting**: tuning many parameters until the backtest looks perfect. It fits the past's noise and fails live.
- **Ignoring costs and slippage**: especially deadly for frequent trading and small-caps.
- **Too few trades or one market regime**: a strategy tested only in a bull market tells you little.

Good practice: decide the rules first, test on one period and confirm on another (**out-of-sample**), use walk-forward testing, include realistic costs, prefer simple rules with few parameters, and check that the edge is statistically meaningful.

### Key points
- If a backtest looks too good, it probably contains a bias.
- Out-of-sample and walk-forward tests are the honest checks.
- Fewer parameters, realistic costs, many trades across regimes.

### Quiz
? You test a strategy only on today's Nifty 50 members over the past 15 years. Which bias does this create?
* Survivorship bias: companies that fell out of the index are missing
- Look-ahead bias only in prices
- No bias
> Today's members are the survivors. Past losers are excluded, inflating results.
? A strategy with 14 tuned parameters has a fantastic backtest but fails live. The most likely reason:
* Overfitting to historical noise
- Live markets are closed on weekends
- The backtest included costs
> Many parameters fitted to past data capture noise, not a real edge.

## Event-driven situations
id: m11-04
minutes: 7
terms: results, index_rebalance, block_deals, buyback

Prices react to events, and some events are predictable:

- **Quarterly results**: big moves on surprises versus expectations; options often price in the expected move.
- **Index changes**: stocks added to the Nifty or Sensex attract buying from index funds around the effective date; deletions see selling. Much of the move often happens between the announcement and the effective date.
- **Bulk and block deals**: large trades by institutions or promoters disclosed by exchanges, which show who's buying or exiting.
- **Promoter actions**: buying from the open market is a confidence signal; heavy selling or rising pledges is a warning.
- **Corporate actions**: buybacks, demergers, mergers and open offers can create pricing gaps.
- **Policy and macro events**: RBI policy, the Union Budget, election results, global central-bank decisions.

Event trading requires knowing the calendar, the expectations already priced in and the risk of the event going the other way.

### Key points
- Prices react to surprise, not to the event itself.
- Index inclusions and exclusions create forced buying and selling.
- Bulk and block deal data shows the big players' moves.

### Quiz
? A stock is announced as joining the Nifty 50 in four weeks. When does much of the price effect often occur?
* Between the announcement and the effective date, as investors front-run index fund buying
- Only years later
- Never; index changes don't affect prices
> Index funds must buy on the effective date, so traders often buy earlier.
? A promoter buys shares from the open market. This is usually read as:
* A sign of insider confidence
- Proof the stock will double
- A rights issue
> Insiders buying with their own money is a positive signal, though not a guarantee.

## IPOs in depth
id: m11-05
minutes: 7
terms: ipo, anchor_investors, gmp, lock_in, sme_ipo

How an Indian IPO works:

1. The company files a draft prospectus (DRHP) with SEBI; read it for the business, risks, use of money and who is selling.
2. A **price band** is announced; **anchor investors** (large institutions) are allotted shares a day before the issue opens and are locked in for 30 to 90 days.
3. The issue is open for about three working days for QIBs (institutions), NIIs (high-net-worth) and retail investors, each with a reserved portion.
4. If oversubscribed, retail allotment is by lottery: each successful applicant usually gets one minimum lot.
5. Listing happens a few days after closing (T+3 from the issue close).

The **grey market premium (GMP)** is an unofficial, unregulated price people quote before listing. It's sentiment, not information, and it swings wildly.

**SME IPOs** list on separate SME platforms, have far less liquidity and have seen extreme speculation; SEBI has tightened rules for them.

Things to check: how much is fresh issue versus offer for sale, valuation versus listed peers, promoter quality, use of proceeds and the lock-in expiry dates (when locked shares become sellable, supply rises).

### Key points
- Read the prospectus: business, risks, valuation and who is selling.
- GMP is unregulated gossip, not a forecast.
- Lock-in expiries can bring heavy selling.

### Quiz
? An IPO is mostly an offer for sale by private equity funds at a P/E well above listed peers. What should you ask?
* Why sellers are exiting at this price, and whether the valuation leaves upside for new buyers
- Nothing; all IPOs list higher
- Only the GMP matters
> A high-priced exit by existing investors deserves scrutiny.
? What is the grey market premium?
* An unofficial, unregulated pre-listing price that reflects sentiment
- The price SEBI guarantees at listing
- The anchor investors' allotment price
> GMP is informal and unreliable.

## Spotting manipulation, tips and scams
id: m11-06
minutes: 7
terms: pump_and_dump, sebi, liquidity, circuit

Every bull market attracts schemes targeting new investors:

- **Pump and dump**: a group buys a tiny, illiquid stock, spreads tips on Telegram, WhatsApp or social media, and sells to the buyers it attracts. The price collapses afterwards, often in lower circuits you can't sell into.
- **Fake advisers and "guaranteed returns"**: only SEBI-registered investment advisers and research analysts may give paid advice. Guaranteed returns in equities are always a red flag.
- **Fake trading apps and IPO allotment scams**: fraudsters impersonate brokers or institutions and ask you to deposit money to an app or account. Use only registered brokers; check SEBI's registered intermediaries list.
- **Operator stocks**: unexplained huge volume, consecutive upper circuits without news, low free float and heavy promotion.
- **Finfluencers**: SEBI restricts registered entities from associating with unregistered people giving advice; treat paid "calls" with suspicion.

Protect yourself: verify registration, never share OTPs or trading passwords, keep money only with your broker, and report fraud to SEBI (SCORES), the exchange or the cybercrime helpline.

### Key points
- Unsolicited tips in tiny stocks are usually the exit for someone else.
- Guaranteed equity returns don't exist.
- Verify SEBI registration before paying anyone for advice.

### Quiz
? A Telegram group says a ₹12 stock will hit ₹50 'guaranteed' and the stock is in its fifth upper circuit with no news. The most likely situation?
* A pump and dump: promoters of the tip are selling into buyers they attract
- A safe long-term investment
- A SEBI-approved recommendation
> Tiny, illiquid stocks rising on tips without news are classic pump-and-dump patterns.
? Who may legally charge you for personalised investment advice in India?
* A SEBI-registered investment adviser
- Anyone with a large social-media following
- Any bank employee
> Paid personal advice requires SEBI registration.

## Beyond shares: bonds, gold, REITs and global investing
id: m11-07
minutes: 7
terms: bond_yield, reit_invit, gold_sgb, asset_allocation

A complete investor understands the other building blocks:

- **Bonds and debt funds**: you lend money for interest. Government securities are the safest; corporate bonds pay more for credit risk. Bond prices fall when interest rates rise. Retail investors can buy government securities directly through RBI Retail Direct.
- **Gold**: a crisis and inflation hedge with no cash flow. Available as gold ETFs and gold mutual funds; sovereign gold bonds (SGBs) have stopped fresh issuance, but existing ones trade on exchanges.
- **REITs and InvITs**: listed trusts owning rent-earning offices or infrastructure (roads, power lines) that must distribute most of their cash; a way to own real assets through the stock exchange.
- **International stocks**: through international mutual funds, ETFs or the RBI's Liberalised Remittance Scheme; add currency diversification but have tax and limit rules.
- **Fixed deposits and small savings**: safety and certainty, lower long-term returns.

Each asset reacts differently to growth, inflation and rates, which is why a mix is steadier than any single one.

### Key points
- Bond prices move opposite to interest rates.
- Gold diversifies but produces no income.
- REITs and InvITs give listed access to rent and infrastructure cash flows.

### Quiz
? Interest rates rise sharply. What happens to the price of existing bonds?
* They fall, because new bonds pay more
- They rise
- They don't change
> Existing bonds with lower coupons become less attractive, so their prices drop.
? What do REITs mainly own?
* Rent-generating real estate such as office parks
- Government bonds
- Gold
> REITs hold income-producing property and distribute most of their cash.
