# Derivatives: futures and options
id: m09
level: Advanced
summary: How futures and options work, how options are priced, the Greeks, reading an option chain, core strategies, expiry and settlement in India, and why most F&O traders lose.

## Futures: leverage with an expiry date
id: m09-01
minutes: 8
terms: futures, lot_size, margin, basis, rollover

A **futures** contract is an agreement to buy or sell an asset (a stock or index) at a set price on a future date. In India, stock and index futures expire monthly. You don't pay the full value: you post a **margin** (often 12% to 25% of the contract value), so futures are leveraged.

Profits and losses are settled every day (**mark-to-market**): if the price moves against you, money is taken from your account that evening, and if margin falls short you must top up or the broker closes the position.

The futures price is usually a little above the spot price because of the cost of carry (interest minus expected dividends). That gap is the **basis**, and it shrinks to zero by expiry. Traders who want to keep a position past expiry **roll over**: close this month's contract and open next month's.

Contracts trade in **lots**. SEBI sets index contracts so that one lot is worth roughly ₹15 lakh to ₹20 lakh at the time of review, which means futures are large, high-risk positions.

### Example
Nifty futures at 25,000 and, say, a lot size of 65 (exchanges revise lot sizes periodically, so check the current one): contract value ₹16.25 lakh. With about 12% margin you post roughly ₹2 lakh. If the Nifty falls 2% (500 points), you lose ₹32,500, about 17% of your margin, in one day.

### Key points
- Futures are leveraged and marked to market daily.
- Basis = futures price - spot price; it converges at expiry.
- One index lot is a ₹15 to 20 lakh exposure: size accordingly.

### Quiz
? Why can a 2% move in the Nifty cause a much larger % loss on a futures position?
* You only posted margin, so the move is magnified relative to your money
- Futures move 10x the index
- Futures charge 2% interest daily
> Leverage: P&L is on the full contract value, but you only put up a fraction of it.
? What happens to the basis as a futures contract approaches expiry?
* It shrinks toward zero as futures and spot converge
- It doubles
- It stays fixed
> At expiry the futures settles at the spot price, so the basis disappears.

## Options: calls, puts and payoffs
id: m09-02
minutes: 9
terms: options, moneyness

An **option** gives the buyer a right, not an obligation:

- A **call** is the right to buy at the **strike** price.
- A **put** is the right to sell at the strike price.

The buyer pays a **premium** to the seller (writer). The buyer's maximum loss is the premium; the seller's maximum gain is the premium, and their potential loss can be large.

**Moneyness**: a call is **in the money (ITM)** when the spot is above the strike, **at the money (ATM)** when near it, and **out of the money (OTM)** when below it. For puts it's the reverse.

At expiry, a call is worth max(spot - strike, 0) and a put max(strike - spot, 0).

| At expiry, Nifty at | 25,200 call bought for ₹120 | 25,200 put bought for ₹100 |
| --- | --- | --- |
| 24,800 | Expires worthless: -₹120 | Worth ₹400: +₹300 |
| 25,200 | Worthless: -₹120 | Worthless: -₹100 |
| 25,500 | Worth ₹300: +₹180 | Worthless: -₹100 |

(per unit; multiply by the lot size for rupee amounts)

The call buyer breaks even at strike + premium (25,320); the put buyer at strike - premium (25,100).

### Key points
- Calls profit from rises, puts from falls; buyers risk only the premium.
- Option sellers collect premium but take on large risk.
- Breakeven for a bought call = strike + premium; for a bought put = strike - premium.

### Quiz
? You buy a 1,000 call for ₹30. At expiry the stock is at 1,050. Profit per share?
* ₹20
- ₹50
- ₹30
> Value at expiry 1,050 - 1,000 = ₹50; minus ₹30 premium = ₹20.
? Who has the larger potential loss on a single option?
- The buyer
* The seller (writer)
- Neither; losses are capped for both
> The buyer can lose only the premium; the seller's loss can be much larger.

## How options are priced: time value, IV and the Greeks
id: m09-03
minutes: 9
terms: iv, greeks, theta, delta, vega, intrinsic_time_value

An option's premium = **intrinsic value** (what it's worth if exercised now) + **time value** (the chance it becomes more valuable before expiry). OTM options are pure time value.

Time value depends on days to expiry, the distance from the strike, interest rates and, above all, **implied volatility (IV)**: how much movement the market expects. Higher IV means pricier options.

The **Greeks** measure sensitivity:

| Greek | Measures | Rule of thumb |
| --- | --- | --- |
| Delta | Change in option price per ₹1 move in the underlying | ATM about 0.5; deep ITM near 1; far OTM near 0 |
| Gamma | How fast delta changes | Highest for ATM options near expiry |
| Theta | Value lost per day from time decay | Negative for buyers, accelerates near expiry |
| Vega | Change for a 1-point change in IV | Highest for longer-dated ATM options |

Two consequences beginners miss: options buyers fight **theta** every day, so they need the move to come fast; and an option can fall even when you're right on direction if IV collapses (the "IV crush" after results or events).

### Example
A stock at ₹1,000; the 1,000 call costs ₹30 with 10 days left, delta 0.5, theta -₹2.5. If the stock is flat for 4 days, the call loses roughly ₹10 to time decay. If the stock jumps ₹20 tomorrow, the call gains roughly ₹10 (delta 0.5 × 20).

### Key points
- Premium = intrinsic value + time value.
- IV drives option prices; buying before events means paying for high IV.
- Theta works against buyers every day; it accelerates in the final week.

### Quiz
? An option's delta is 0.3. The underlying rises ₹10. The option rises about:
* ₹3
- ₹10
- ₹0.30
> Price change ≈ delta × move = 0.3 × 10 = ₹3.
? You bought calls before results. The stock rose slightly but your calls fell. The most likely cause:
* Implied volatility collapsed after the event (IV crush), outweighing the small move
- The exchange cancelled your trade
- Delta is always negative for calls
> Pre-event IV is high; once the news is out IV drops, cutting option prices.

## Reading the option chain
id: m09-04
minutes: 7
terms: option_chain, open_interest, pcr, max_pain, iv, expected_range

The **option chain** lists every strike for an expiry with calls on one side and puts on the other: premium, change, volume, IV and **open interest (OI)**.

What traders read from it:

- **OI concentrations**: the strike with the largest call OI often acts as resistance (call writers defend it); the largest put OI often acts as support. These are the "walls".
- **Change in OI**: rising call OI with falling price suggests fresh call writing (bearish positioning); rising put OI with rising price suggests put writing (bullish positioning).
- **PCR** (put-call ratio of OI): above about 1.3 is put-heavy, below about 0.7 call-heavy.
- **Max pain**: the expiry level where option buyers lose most; a weak magnet near expiry.
- **IV across strikes (skew)**: Indian index options usually have higher IV on lower-strike puts, because people pay for crash protection.
- **Expected move**: ATM IV converted into a likely range until expiry.

Option chain readings are about positioning, which can change in hours. Use them as context for the day or week, not as certainty.

### Try it
- On the market board, the Market pulse panel shows Nifty PCR, max pain, ATM IV, the 1σ range and the biggest walls.

### Quiz
? The largest call OI is at 25,500 and the largest put OI at 24,800. Option writers are positioned for:
* Nifty staying roughly between 24,800 and 25,500 until expiry
- Nifty crashing below 24,000
- Nifty above 26,000
> Writers collect premium if the index stays between their walls.
? Price is falling and call open interest is rising sharply. This suggests:
* Fresh call writing: traders are betting the price stays down
- Short covering
- Nothing at all
> Rising OI with falling price on calls usually means new short calls.

## Core option strategies
id: m09-05
minutes: 9
terms: options, hedging, spread_strategies

Options let you shape risk precisely:

| Strategy | Built from | View | Risk |
| --- | --- | --- | --- |
| Protective put | Own shares + buy put | Bullish, want insurance | Limited to premium plus distance to strike |
| Covered call | Own shares + sell OTM call | Neutral to mildly bullish | Upside capped; downside of owning shares |
| Bull call spread | Buy lower call, sell higher call | Moderately bullish | Limited to net premium paid |
| Bear put spread | Buy higher put, sell lower put | Moderately bearish | Limited to net premium paid |
| Long straddle / strangle | Buy call and put | Big move, direction unknown | Limited to premiums; theta hurts |
| Short straddle / strangle | Sell call and put | Range-bound | Potentially very large; needs big margin |
| Iron condor | Sell OTM call spread + OTM put spread | Range-bound | Limited, defined both sides |

Spreads are the beginner-friendly way to trade views: selling one option against the one you buy reduces cost, theta and the effect of IV, at the price of capping profit. Naked option selling earns small, frequent profits and occasional huge losses; it requires deep understanding and strict risk control.

### Example
Nifty at 25,000. Buy the 25,000 call at ₹180, sell the 25,300 call at ₹70. Net cost ₹110. Max profit ₹190 (300 - 110) if Nifty finishes above 25,300; max loss ₹110 below 25,000; breakeven 25,110.

### Key points
- Spreads define risk and reduce the cost of a view.
- Protective puts are insurance for a portfolio.
- Naked selling hides tail risk behind steady small profits.

### Quiz
? A bull call spread costs a net ₹110 and its strikes are 300 points apart. What is the maximum profit per unit?
* ₹190
- ₹300
- ₹110
> Max profit = strike gap - net premium = 300 - 110 = ₹190.
? Which strategy works like insurance on shares you own?
* Protective put
- Short straddle
- Naked call selling
> A bought put rises in value as the shares fall, limiting the loss.

## Expiry, settlement and why most F&O traders lose
id: m09-06
minutes: 7
terms: options, fno, settlement, brokerage

How expiry works in India now:

- **Weekly index options**: one per exchange: Nifty on NSE (Tuesday) and Sensex on BSE. Monthly contracts on the other indices.
- **Stock F&O**: monthly expiry; ITM stock options and stock futures held to expiry are **physically settled**: you must take or give delivery of the shares, which needs full money or shares in your account.
- **Index F&O** is cash settled.
- **Settlement price**: from 7 December 2026, expiry settlement uses the volume-weighted average price of the underlying between 3:00 and 3:30 pm. Index contracts expiring that day stop trading at 3:30 pm; other F&O trades to 3:45 pm.
- **Costs**: Budget 2026 raised STT to 0.05% on futures and 0.15% of premium on options sold, from April 2026.

SEBI's studies found that roughly nine in ten individual F&O traders lost money in recent years, with losses running into tens of thousands of crores a year. The reasons are consistent: leverage, buying cheap OTM options that usually expire worthless, theta, costs, and no risk plan. SEBI tightened rules (bigger lots, fewer weekly expiries, upfront premium collection, intraday position monitoring) largely because of this.

### Key points
- Know the exact expiry day and whether your contract is cash or physically settled.
- The official settlement price is an average, not the last trade.
- Treat F&O as an advanced tool, not a shortcut to quick money.

### Quiz
? You hold an in-the-money stock call option on expiry day and don't close it. What happens?
* It is physically settled: you must pay for and take delivery of the shares
- It expires worthless
- It automatically rolls to next month
> Stock F&O in India is physically settled at expiry.
? Roughly what share of individual F&O traders lost money according to SEBI studies?
- About 1 in 10
- About half
* About 9 in 10
> SEBI's studies found around 90% of individual F&O traders made net losses.
