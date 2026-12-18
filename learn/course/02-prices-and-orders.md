# Prices, orders and costs
id: m02
level: Beginner
summary: How prices are formed, which order to use, what every number on a quote means, what trading really costs, and how corporate actions change your holding.

## How a price is born: the order book
id: m02-01
minutes: 7
terms: order_book, ltp, liquidity, slippage

A share price isn't set by anyone. It's the result of buyers and sellers meeting in the exchange's **order book**. Buyers post **bids** (the most they'll pay); sellers post **asks** or offers (the least they'll accept). A trade happens when a bid meets an ask. The price of the latest trade is the **last traded price (LTP)**.

The gap between the best bid and the best ask is the **spread**. In a busy stock like Reliance the spread may be a few paise; in a thinly traded small company it can be 1% or more. **Depth** shows how many shares wait at each price level. A deep book means you can buy or sell a lot without moving the price; a shallow one means your own order can push the price against you.

Prices move because of imbalance. If buyers are more eager (they lift the asks) the price climbs; if sellers are more eager (they hit the bids) it falls.

### Example
| Bid qty | Bid | Ask | Ask qty |
| --- | --- | --- | --- |
| 500 | 1,250.00 | 1,250.40 | 300 |
| 1,200 | 1,249.80 | 1,250.60 | 900 |
| 2,000 | 1,249.50 | 1,251.00 | 1,500 |

A market order to buy 1,000 shares takes 300 at ₹1,250.40, 700 at ₹1,250.60. Your average is about ₹1,250.54, slightly worse than the ₹1,250.40 you saw on screen. That difference is **slippage**.

### Key points
- Bid = best price buyers offer; ask = best price sellers want; spread = the gap.
- Depth tells you how much you can trade before moving the price.
- Liquid stocks have tight spreads and deep books; illiquid ones punish big orders.

### Try it
- Open a stock page and find the order book (terminal F5 › Quote, website › Quote tab).

### Quiz
? The best bid is ₹500.00 and the best ask is ₹500.50. What is the spread?
- ₹500.25
* ₹0.50
- ₹1,000.50
> Spread = best ask minus best bid = ₹0.50.
? Why can a large market order fill at a worse average price than the LTP?
* It eats through several price levels in the order book
- Exchanges charge a penalty on large orders
- The LTP is always delayed by a minute
> A big market order consumes the best level and then the next ones, so the average price drifts. That's slippage.

## Order types and product types
id: m02-02
minutes: 8
terms: order_types, product_types, stop_loss, intraday, margin

The order type decides how your order meets the book:

| Order | What it does | Use it when |
| --- | --- | --- |
| Market | Buys or sells immediately at the best available prices | Liquid stocks, when getting filled matters more than the exact price |
| Limit | Fills only at your price or better | Most of the time; you control the price |
| Stop-loss (SL) | Becomes a limit order once a trigger price is hit | To exit automatically if the price falls to your stop |
| Stop-loss market (SL-M) | Becomes a market order at the trigger | When an exit must happen, accepting some slippage |
| GTT (good till triggered) | Broker holds the order for up to a year and sends it when the trigger hits | Long-term buy or sell levels you don't want to watch daily |
| AMO (after-market order) | Placed after hours, sent at the next open | You decide in the evening |

Product types tell the broker what kind of position it is: **CNC** (cash and carry, delivery: you pay in full and hold the shares), **MIS** (intraday: uses margin, must be closed the same day or the broker squares it off) and **MTF** (margin trading facility: the broker lends part of the money for delivery and charges interest daily).

### Example
INFY trades at ₹1,600. You want it only if it dips to ₹1,560: place a limit buy at ₹1,560. Already holding at ₹1,600 and want out below ₹1,520? Place a SL sell with trigger ₹1,520 and limit ₹1,515 so it still fills in a fast fall.

### Key points
- Limit orders protect price; market orders guarantee speed, not price.
- Stop-loss orders automate the exit you decided in advance.
- CNC holds shares; MIS must close today; MTF borrows money and costs interest.

### Quiz
? You want to buy a stock only at ₹800 or lower. Which order?
- Market order
* Limit order at ₹800
- Stop-loss market order at ₹800
> A limit buy fills only at your limit or better.
? What happens to an MIS position you forget to close?
- It turns into a delivery holding for free
* The broker squares it off near the close
- It stays open forever
> MIS is intraday margin product. The broker automatically closes open MIS positions before the market shuts.

## Reading a quote line by line
id: m02-03
minutes: 6
terms: ltp, change, prev_close, ohlc, volume, vwap, range_52w, circuit, rel_volume

Every quote screen shows the same core numbers:

| Field | Meaning |
| --- | --- |
| LTP | Last traded price |
| Change / % change | Move since yesterday's official close |
| Open, high, low | First trade of the day and the day's extremes |
| Prev close | Yesterday's official closing price |
| Volume | Shares traded today |
| VWAP / average price | Volume-weighted average price paid today |
| 52-week high / low | The extremes of the past year |
| Upper / lower circuit | Today's allowed price band |
| Relative volume | Today's volume versus normal for this time of day |

Read them together. A stock up 3% near its day's high, above VWAP, on twice its normal volume is being bought with conviction. A stock up 3% that has slipped back from a 6% high, now below VWAP on thin volume, tells a weaker story even though the % change looks similar.

### Key points
- Always compare % changes, not rupee changes.
- VWAP is today's fair price: above it is a bullish tone, below it bearish.
- Volume confirms price: moves on heavy volume matter more.

### Try it
- In tiberius, turn on explain mode (x in the terminal) and open any stock: the "In plain English" block reads these numbers for you.

### Quiz
? A ₹100 stock rises ₹5 and a ₹2,000 stock rises ₹20. Which rose more in percentage terms?
* The ₹100 stock (5% vs 1%)
- The ₹2,000 stock, because ₹20 is more than ₹5
- They rose equally
> Percentages make moves comparable: 5/100 = 5%, 20/2,000 = 1%.
? A stock trades below its VWAP all day. What does that suggest?
- Most of today's buyers are in profit
* Most of today's buyers are sitting on a loss; the tone is weak
- Nothing; VWAP only matters for indices
> VWAP is the average price paid today. Trading below it means the average buyer is underwater.

## What trading really costs
id: m02-04
minutes: 7
terms: brokerage, slippage, intraday, capital_gains_tax

Every trade carries costs beyond the share price:

| Cost | Who charges it | Notes |
| --- | --- | --- |
| Brokerage | Broker | Many charge zero for delivery and a flat fee per intraday or F&O order |
| STT (securities transaction tax) | Government | On delivery buys and sells, intraday sells and F&O; Budget 2026 raised STT on futures to 0.05% and on options sold to 0.15% of premium from April 2026 |
| Exchange transaction charges | Exchange | A tiny % of turnover |
| SEBI fees | SEBI | Even tinier |
| GST | Government | 18% on brokerage and exchange charges |
| Stamp duty | State, collected centrally | On buys only |
| DP charges | Depository and broker | A flat fee each time you sell from your demat |
| Slippage and spread | The market | Invisible but real |

For a long-term investor buying once and holding for years, costs are small. For someone trading many times a day, they compound brutally: paying even 0.1% per round trip, 300 times a year, is 30% of capital gone before any profit.

Taxes come on top: profits are taxed as capital gains (covered in module 10), and intraday or F&O income is treated as business income.

### Example
Buying ₹50,000 of shares for delivery and selling a month later at ₹51,000 might cost roughly ₹130 to ₹200 in total charges at a discount broker, most of it STT (0.1% on each side for delivery). The ₹1,000 gross profit becomes about ₹830 before tax. The same trade done intraday ten times a month would pay those charges ten times.

### Key points
- Know your broker's charges and use its cost calculator.
- High-frequency trading is mostly a contest against costs.
- STT on F&O went up in 2026; derivative trading is now costlier.

### Quiz
? Why do costs matter more to frequent traders than to long-term investors?
- Long-term investors pay no taxes
* Costs are paid on every trade, so they multiply with trading frequency
- Brokers charge long-term investors less per rupee by law
> Each round trip pays charges and slippage. Trade 300 times a year and small costs add up to a huge drag.
? GST in Indian trading costs is charged on:
* Brokerage and exchange charges
- The full value of the shares you buy
- Only on dividends
> GST (18%) applies to the service charges, not the value of shares traded.

## Corporate actions: dividends, splits, bonuses, rights and buybacks
id: m02-05
minutes: 7
terms: dividend, ex_dividend, split_bonus, rights_issue, buyback

Companies regularly do things that change your holding:

- **Dividend**: cash per share. On the ex-date the price usually drops by about the dividend amount. Dividends are taxed at your income-tax slab rate.
- **Stock split**: one share becomes several at a lower price (1:5 split turns 1 share of ₹5,000 into 5 shares of ₹1,000). Nothing changes in value.
- **Bonus issue**: free extra shares from reserves (1:1 bonus doubles your shares; the price roughly halves). Again, value is unchanged.
- **Rights issue**: the right to buy new shares, usually at a discount. If you don't take up or sell your rights, your stake gets diluted.
- **Buyback**: the company buys its own shares, often at a premium, reducing the share count. From Budget 2026, shareholders are taxed on buyback proceeds as capital gains.
- **Mergers and demergers**: you may receive shares of another company in a fixed ratio.

The key idea: splits and bonuses change the number of slices, not the size of the pizza. Rights, buybacks and dividends actually move money between you and the company.

### Example
You own 100 shares at ₹2,000 (₹2,00,000). After a 1:1 bonus you own 200 shares at about ₹1,000. Still ₹2,00,000. A chart that is not adjusted would show a fake 50% crash on that day, which is why good charts adjust history for splits and bonuses.

### Key points
- Splits and bonuses don't create value; they make shares cheaper per unit.
- Rights issues need action from you, or your stake is diluted.
- Check the record date and ex-date to know who gets a benefit.

### Try it
- On a stock page, open Company › Events to see dividends, splits and bonuses.

### Quiz
? You hold 50 shares at ₹1,000. After a 1:5 split, what do you hold?
* 250 shares at about ₹200
- 50 shares at about ₹200
- 10 shares at about ₹5,000
> Each share becomes five at one fifth the price. 50 × 5 = 250 shares, value unchanged.
? Which corporate action reduces your ownership percentage if you do nothing?
- Bonus issue
- Stock split
* Rights issue
> In a rights issue new shares are created. If you neither subscribe nor sell your rights, others' stakes grow relative to yours.
