# Valuation: what is it worth?
id: m05
level: Intermediate
summary: The difference between price and value, the valuation multiples professionals use, a simple discounted cash flow, comparing peers, and judging business quality and management.

## Price is what you pay, value is what you get
id: m05-01
minutes: 5
terms: intrinsic_value, margin_of_safety, pe

A great company can be a bad investment if you pay too much, and an average company can be a good one if bought cheaply enough. The goal of valuation is to estimate **intrinsic value**: what the business is worth based on the cash it will produce for owners over its life.

No one knows intrinsic value precisely. That's why investors demand a **margin of safety**: buying well below their estimate, so that being somewhat wrong still doesn't lose money.

Two broad approaches exist: **absolute valuation** (estimate future cash flows and discount them to today, the DCF) and **relative valuation** (compare multiples like P/E with peers and history). Professionals use both and check one against the other.

### Key points
- Price and value differ; investing returns come from that gap closing and from value growing.
- Every valuation is an estimate; build in a margin of safety.
- Use absolute and relative methods together.

### Quiz
? Why do investors want a 'margin of safety'?
* Their estimate of value may be wrong, so buying well below it limits the damage
- SEBI requires it by law
- It guarantees the stock will rise
> Valuation is uncertain. A discount to estimated value protects against errors.
? A wonderful company trades at a price far above any reasonable estimate of its value. It is:
- Always a good investment, because quality always wins
* A great business but potentially a poor investment at that price
- Undervalued by definition
> Overpaying can lead to years of weak returns even if the business does well.

## P/E, forward P/E and PEG
id: m05-02
minutes: 7
terms: pe, forward_pe, peg, eps, earnings_yield

The **P/E ratio** is price ÷ earnings per share: how many rupees you pay for each rupee of annual profit. Its inverse, the **earnings yield** (EPS ÷ price), is the profit return you buy. A P/E of 25 is an earnings yield of 4%.

What justifies a higher P/E?

- **Faster growth**: tomorrow's earnings will be much bigger.
- **Higher quality**: high ROCE, low debt, predictable profits.
- **Lower interest rates**: future profits are worth more today.

**Forward P/E** uses next year's expected EPS. **PEG** = P/E ÷ expected annual EPS growth (in %), an adjustment for growth. A PEG near 1 suggests growth is fairly priced; much above 2 is expensive for the growth on offer.

P/E fails for loss-making companies, for cyclicals at the peak of the cycle (earnings are temporarily high, so P/E looks deceptively low) and for banks with volatile provisions.

### Example
Stock A: price ₹600, EPS ₹20, P/E 30, expected EPS growth 25%: PEG 1.2. Stock B: price ₹300, EPS ₹25, P/E 12, growth 3%: PEG 4. B looks cheaper on P/E but A may be better value for its growth.

### Key points
- P/E = price ÷ EPS; earnings yield = EPS ÷ price.
- High P/E needs high, durable growth to be justified.
- Low P/E in a cyclical at peak earnings can be a trap.

### Try it
- On a stock page compare P/E with the peers table, then use compare to see peers side by side.

### Quiz
? Price ₹450, EPS ₹15. What is the P/E?
- 15
* 30
- 6.75
> 450 ÷ 15 = 30.
? A steel company has record profits and a P/E of 5. Why might it still be expensive?
* Steel is cyclical: earnings are at a temporary peak and may fall sharply
- Steel companies never pay dividends
- A P/E of 5 is always expensive
> In cyclicals, P/E is lowest when earnings peak. When the cycle turns, earnings fall and the real P/E jumps.

## Other multiples: P/B, EV/EBITDA, P/S and yield
id: m05-03
minutes: 6
terms: pb, ev_ebitda, ps, dividend_yield

Different businesses need different yardsticks:

| Multiple | Best for | Why |
| --- | --- | --- |
| P/B (price ÷ book value) | Banks, NBFCs, insurers | Their assets are mostly financial; book value is meaningful |
| EV/EBITDA | Capital-heavy and indebted companies, comparing across debt levels | EV includes debt and cash, EBITDA ignores capital structure |
| P/S (market cap ÷ sales) | Young or low-margin companies | Works even when profits are small or negative |
| Dividend yield | Utilities, mature cash-rich companies | Shows the cash return |

**Enterprise value (EV)** = market cap + debt - cash. It's the price to buy the whole business, including taking on its debt. Two companies with the same market cap but very different debt have very different EVs.

### Example
Company X: market cap ₹10,000 crore, debt ₹4,000 crore, cash ₹1,000 crore, EBITDA ₹1,300 crore. EV = ₹13,000 crore; EV/EBITDA = 10. Company Y: same market cap, no debt, ₹3,000 crore cash, same EBITDA: EV ₹7,000 crore, EV/EBITDA about 5.4. Y is far cheaper though both have the same market cap.

### Key points
- Use P/B for financials, EV/EBITDA when debt differs, P/S for early-stage businesses.
- EV adds debt and subtracts cash: it's the takeover price.
- Compare multiples within the same industry.

### Quiz
? Which multiple is usually most useful for valuing a bank?
- EV/EBITDA
* Price to book value (P/B)
- Price to sales
> Banks' assets and liabilities are financial, so book value is the natural anchor. EBITDA doesn't apply to banks.
? Market cap ₹5,000 crore, debt ₹2,000 crore, cash ₹500 crore. Enterprise value?
* ₹6,500 crore
- ₹7,500 crore
- ₹2,500 crore
> EV = 5,000 + 2,000 - 500 = 6,500.

## A simple discounted cash flow (DCF)
id: m05-04
minutes: 9
terms: dcf, discount_rate, free_cash_flow, intrinsic_value

A rupee next year is worth less than a rupee today, because today's rupee can be invested. A **DCF** estimates a company's future free cash flows and **discounts** them back to today's value using a required return (the **discount rate**, often 11% to 14% for Indian equities).

Steps:

1. Estimate free cash flow for the next 5 to 10 years (based on growth, margins and capex).
2. Estimate a **terminal value** for all years after that, usually assuming slow, steady growth.
3. Discount each future amount: value today = future amount ÷ (1 + rate)^years.
4. Add them up for enterprise value; subtract debt and add cash for equity value; divide by shares for value per share.

DCFs are extremely sensitive to assumptions. Change the growth rate or discount rate by 1 to 2 points and the answer can move 30% or more. Use a DCF to understand what the current price assumes ("reverse DCF"), not to produce a precise number.

### Example
Free cash flow ₹100 crore this year, growing 15% for 5 years, then 5% forever, discount rate 12%. The 5 years of cash flows are worth about ₹540 crore today; the terminal value is worth about ₹1,710 crore today, three quarters of the total. Total about ₹2,250 crore (ignoring debt and cash). If the market cap is ₹3,500 crore, the market is assuming faster or longer growth than you are.

### Key points
- DCF = future cash flows discounted to today.
- Terminal value often makes up most of the answer; be conservative.
- Use reverse DCF to ask: what growth is the price already assuming?

### Quiz
? Why is a rupee received in 5 years worth less than a rupee today?
* Today's rupee could be invested and earn a return over those 5 years
- Inflation is zero in the long run
- Banks charge fees on future money
> Time value of money: money available now can earn returns, so future money is discounted.
? You raise the discount rate in your DCF from 11% to 14%. The estimated value will:
- Rise
* Fall
- Stay the same
> A higher discount rate shrinks the present value of all future cash flows.

## Relative valuation and peers
id: m05-05
minutes: 5
terms: peers, pe, pb, ev_ebitda

Relative valuation asks: compared with similar companies, and with its own history, is this stock cheap or expensive?

- **Peer comparison**: put P/E, P/B or EV/EBITDA next to growth, ROE and debt for companies in the same industry. A premium is justified only by better growth or quality.
- **Historical range**: where does today's multiple sit within the company's own 5 to 10-year range? Near the bottom may signal opportunity, or a broken business.
- **Market context**: the whole market's P/E changes over time. In expensive markets, even "cheap relative to peers" can still be expensive in absolute terms.

### Key points
- Compare like with like: same industry, similar size and business model.
- A premium needs a reason; a discount needs an explanation.
- Combine with absolute valuation to avoid "cheapest of an overpriced group".

### Try it
- Type compare TCS INFY HCLTECH in tiberius to see three peers side by side with stars for the best on each measure.

### Quiz
? Company A trades at P/E 40 while peers trade at 25. When is that premium justified?
* If A has clearly faster growth, higher returns or lower risk than peers
- Never; the lowest P/E is always best
- Whenever A's share price is higher in rupees
> A higher multiple must be earned by superior growth, returns or durability.
? What's the risk of relying only on relative valuation?
- It can't be calculated for Indian stocks
* The whole peer group may be overvalued, so 'cheapest' can still be expensive
- It always overestimates value
> Relative valuation tells you cheap versus others, not cheap in absolute terms.

## Quality: moats, management and governance
id: m05-06
minutes: 8
terms: moat, governance, ownership, roce

Numbers describe the past; the future depends on the business and the people running it.

**Moats** are durable advantages that keep competitors out and let a company earn high returns for a long time:

- Brands people pay more for
- Network effects (more users make the product more valuable)
- Switching costs (customers find it painful to leave)
- Cost advantages from scale or process
- Licences, patents or regulatory barriers

**Management and governance** matter even more in India, where many companies are promoter-controlled. Look for: sensible capital allocation (do they reinvest at high returns or squander cash?), honest communication, reasonable pay, clean related-party transactions, low promoter pledging, a reputable auditor, and treating minority shareholders fairly.

Red flags: frequent auditor resignations, rising pledges, large loans to group companies, aggressive accounting changes, profits without cash, repeated equity dilution.

### Key points
- A moat lets high returns on capital last for years.
- In promoter-run companies, governance quality is part of the investment case.
- One serious governance red flag is enough reason to walk away.

### Quiz
? Which of these is a governance red flag?
- Steady dividend payments
* The auditor resigns mid-year citing lack of information
- Low debt and high cash
> An auditor resigning over access to information is one of the strongest warning signs.
? What is an economic moat?
* A durable competitive advantage that protects a company's profits from competitors
- A company's cash reserve
- A trench SEBI digs around new listings
> Moats like brands, network effects and switching costs keep returns high for longer.
