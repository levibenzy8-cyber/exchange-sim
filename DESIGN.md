# exchange-sim: Design Doc

## 1. Question (write this in your own words)
How much does inventory-aware quoting improve a market maker's risk-adjusted returns as the share of informed traders in the market rises?

> Practice: rewrite this in one sentence of your own words. You'll be asked it in interviews.

## 2. Background (2–3 sentences each, in your own words, after we cover them)
- **Glosten & Milgrom (1985):** A market maker can't tell informed from uninformed traders. It loses to the informed ones, so it widens its spread and makes the money back from the uninformed. That's why spreads exist even with zero costs.
- **Kyle (1985):** An informed trader spreads trades out and hides inside random noise-trader flow, so prices absorb the information gradually.
- **Avellaneda & Stoikov (2008):** A market maker that dislikes holding inventory should quote around a *reservation price* that moves away from its position (long → quote lower) and set its spread from risk aversion, volatility and how fast fills drop off with distance.

## 3. Hypothesis
1. Inventory-aware quoting beats fixed-spread quoting on Sharpe and max drawdown, and the gap widens as informed share rises. **Why:** informed trades push the bot's inventory the wrong way right before the price moves against it. Skewing quotes sheds that inventory faster.
2. Above some informed share, every strategy loses money. **Why:** losses to informed traders grow linearly with their share, while spread income from noise traders shrinks.

Result: (1) supported, (2) not reached up to 50% with these parameters. See README.

## 4. System design
```
Traders (noise, informed)          ── orders ──►  Matching engine (Level 1)
Market-making bots (Level 3)       ◄── fills ───  order book + trade log
Metrics: P&L, Sharpe, drawdown, inventory, fill rate
```

### Level 1: matching engine (this week)
**Goal:** a correct limit order book with price-time priority, add / cancel / match, and a full pytest suite.

**Rules**
- Best price trades first. At the same price, the earliest order trades first (price-time priority).
- A trade happens at the **resting** order's price (the one already in the book).
- A limit order trades as much as it can at its price or better; the rest waits in the book.
- A market order trades at any price; whatever can't fill is dropped, never rested.
- Prices are integers in cents. Floats can't represent 0.1 exactly, and an exchange can't have "almost equal" prices.

**Data structures**
| Piece | Structure | Why |
|---|---|---|
| Orders at one price | `deque` (queue) | Oldest at the front: `popleft()` is O(1), new orders `append()` to the back in O(1) |
| Price levels per side | `dict[price -> deque]` | O(1) to find the queue for a price |
| Best bid / ask | `max(bids)` / `min(asks)` | Simple; O(L) where L = number of price levels (small in our sim) |
| Order lookup for cancel | `dict[order_id -> Order]` | O(1) to find any resting order |

**Known tradeoffs (good interview material)**
- `max()`/`min()` over price levels is O(L). A heap or a sorted container gives O(log L) or O(1) best price. Upgrade if profiling says so (Level 4).
- Cancel uses `deque.remove()`, which is O(k) in the size of that one price level. Real exchanges use a doubly linked list so cancel is O(1).

**Out of scope for Level 1:** modify (can be done as cancel + new order, which loses time priority, and that's how real exchanges treat a size increase), stop orders, multiple symbols, networking.

## 5. Experiments
Informed share ∈ {0, 5, 10, 20, 30, 50}% × 3 strategies × 100 seeds, 1,000 ticks each → Sharpe, P&L, drawdown, inventory with 95% CIs. Same seeds for every strategy (common random numbers). Strategies are tuned to the same 4¢ average spread so only the *shape* of quoting differs.

## 6. Results and 7. Limitations
See README.md.
