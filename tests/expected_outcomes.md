# Expected Query Outcomes (written before the queries)

These are the answers each query in `sql/04_queries.sql` must produce. They were
written before any query existed, from two independent sources:

1. the designed scenarios in the docstring of `scripts/gen_data.py`, and
2. a separate Python check that parses the INSERT statements in `sql/03_data.sql`
   directly (no MySQL involved) and recomputes market values, P/L, allocation,
   exposure and price changes with the same rounding rule MySQL applies to
   DECIMAL values (round half away from zero).

A golden file in `tests/golden/` is accepted only when the query output agrees
with this file. As-of date: 2026-11-20 (last close in the data).

Notation: MV = market value = Qty x multiplier x latest close (multiplier 100
for options, 1 otherwise). All money in USD, rounded to cents.

---

## Q01. Michigan customers, newest member first
Selection `State = 'MI'`, projection of identifying and contact columns.
- **6 rows**, in this order of JoinDate (descending): 10 Omar Haddad (2026-10-30),
  5 Aisha Rahman (2021-08-25), 4 Marcus Bennett (2021-03-08), 3 Elena Kowalski
  (2020-05-19), 2 Jordan Reyes (2020-02-11), 1 Maya Patel (2019-06-02).
- Customers 6 (IL), 7 (OH), 8 (TX), 9 (WA) must not appear.

## Q02. Order blotter for the as-of day (multi-table join)
Every order placed on 2026-11-20 with customer, security name, order details and
the routing exchange.
(Revised after the first run, for layout only: the first draft also showed the
account type, order type and listing exchange, which made the table 168
characters wide. Those columns were dropped; the six rows and their order did
not change. Account numbers below are for checking only and are no longer printed.)
- **6 rows**, by PlacedAt: 28 (09:33, 1006, Elena Kowalski, TSLA SELL),
  30 (10:05, 1012, Sofia Marino, MSFT BUY, routed to the New York Stock Exchange
  although MSFT is listed on XNAS),
  31 (11:15, 1005, Jordan Reyes, JPM BUY), 22 (13:45, 1006, NVDA BUY, PARTIAL),
  29 (14:50, 1007, Marcus Bennett, NVDA BUY), 32 (15:30, 1002, Maya Patel, AAPL SELL, OPEN).

## Q03. Portfolio value per account (view)
`v_portfolio_value` = CashBalance + sum of position MV.
- **15 rows** (every account, including closed 1013 with 0.00).
- Top three: 1006 = 115,756.05 (cash 15,230.10 + holdings 100,525.95);
  1002 = 52,362.18; 1010 = 41,330.95.
- Bottom: 1012 = 5,100.92, then 1013 = 0.00.
- Customer 1 (Maya Patel) owns three accounts: 1002 (52,362.18), 1003 (24,154.30), 1001 (14,925.54).

## Q04. Unrealized profit or loss per position
- **42 rows** (one per position).
- Exactly **5 losing positions**, largest loss first:
  1010 NVDA Jan-27 200 call -1,285.00 (-17.57%); 1006 TSLA Nov-27 380 put -783.00 (-20.00%);
  1006 TSLA -711.40 (-8.47%); 1012 GOOGL -139.37 (-4.38%); 1012 MSFT -81.16 (-4.03%).
- Largest gain (last row): 1006 NVDA +7,101.45 (+20.79%).
- Option rows use the 100-share multiplier (1010 call: cost 5 x 100 x 14.63 = 7,315.00).

## Q05. Most traded tickers (GROUP BY ... HAVING COUNT(DISTINCT OrderID) >= 3)
Order counts include unfilled orders; filled quantity and executed value come from FILL.
- **6 rows**: AAPL 5 orders (30.5 shares filled, 7,210.33 executed);
  MSFT 4 (3, 1,440.37); then the four tickers with 3 orders ordered by executed value:
  NVDA (87.5, 16,768.88), AMZN (47, 11,257.55), TSLA (9, 3,555.01), SPY (5, 3,431.02).
- GOOGL, JPM and KO (2 orders each) are excluded by HAVING.
- Trap avoided: joining FILL multiplies order rows (order 15 has 3 fills), so orders
  must be counted with COUNT(DISTINCT OrderID).

## Q06. Allocation of each account's holdings by sector
Stocks grouped by Sector; ETFs in one bucket 'ETF'; option contracts in 'Option'.
- **35 rows** (account, bucket). Percentages of each account sum to 100 (within rounding).
- 1002: Technology 92.64%, Consumer Discretionary 5.21%, Option 2.14%.
- 1006: Technology 89.24%, Consumer Discretionary 7.65%, Option 3.12%.
- 1009 and 1015 each have a single bucket at 100.00% (Consumer Discretionary, ETF).
- 1013 (no positions) does not appear.

## Q07. Look-through exposure to NVDA (direct + via ETFs)
Direct = MV of NVDA stock positions. Via ETF = MV of each ETF position x NVDA weight / 100
(SPY 7.5%, QQQ 9.0%, XLK 14.0%).
- **11 rows**. Accounts 1009, 1011, 1012, 1013 have no exposure and do not appear.
- Order by total exposure: 1006 41,264.95 (direct only); 1002 19,193.00 (direct only);
  1010 12,129.23 (11,515.80 direct + 613.43 via XLK); 1007 3,060.35 (2,878.95 + 181.40 via QQQ);
  then ETF-only holders 1005 1,022.81, 1015 837.23, 1014 664.82, 1003 641.88,
  1004 490.74, 1008 409.12, 1001 357.98.
- Exposure as % of the account's holdings value: 1007 is the most concentrated (55.63%).

## Q08. Accounts that hold every Technology stock (division)
Technology stocks: AAPL, MSFT, NVDA.
- **2 rows**: 1002 (Maya Patel) and 1006 (Elena Kowalski).
- Near misses that must not appear: 1003 (no NVDA), 1007 (no MSFT), 1012 (MSFT only), 1010 (NVDA only).

## Q09. Customers who never placed an order (left outer join)
- **2 rows**: 9 Grace Thompson (1 account, the frozen IRA 1015) and 10 Omar Haddad (0 accounts).
- Trap avoided: customer 8 owns a closed account (1013) with no orders but also 1014 with
  orders, so a plain `WHERE OrderID IS NULL` would wrongly list customer 8. Grouping by
  customer and testing `COUNT(OrderID) = 0` is required.

## Q10. Partially filled orders (order Qty vs SUM of fills)
- **3 rows**:
  order 6 (1010 JPM BUY LIMIT 50): filled 20, remaining 30, 40.00%, 1 fill, avg price 299.81, PARTIAL;
  order 17 (1002 TSLA SELL LIMIT 10): filled 4, remaining 6, 40.00%, 1 fill, 389.09, CANCELLED;
  order 22 (1006 NVDA BUY LIMIT 100): filled 65, remaining 35, 65.00%, 2 fills, 191.13, PARTIAL.
- Order 15 (three fills totalling 40 of 40) is fully filled and must not appear.

## Q11. Top referrers (self-join on REFERS)
- **4 rows**: 1 Maya Patel 3 (Jordan, Elena, Marcus); 2 Jordan Reyes 2 (Aisha, Daniel);
  3 Elena Kowalski 1 (Sofia); 4 Marcus Bennett 1 (Omar).

## Q12. Biggest daily losers on the as-of day (self-join on DAILY_PRICE)
Previous trading day found by subquery (2026-11-19). Stocks and ETFs only.
- **5 rows**: TSLA -5.80% (408.10 to 384.43); NVDA -3.40% (198.69 to 191.93);
  AMZN -2.20% (236.20 to 231.00); GOOGL -1.10% (279.40 to 276.33); AAPL -0.90% (244.80 to 242.60).
- SPY (-0.87%) is sixth and excluded by the limit. Without the STOCK/ETF filter the two
  call options (-22.74%, -17.85%) would top the list.

## Q13. Options expiring within 30 days of the as-of date
Window 2026-11-20 to 2026-12-20.
- **2 rows**: TSLA261127P00380000 (PUT 380, expires 2026-11-27, 7 days, TSLA 384.43, OTM,
  premium 10.44, 3 contracts held) and AAPL261218C00250000 (CALL 250, 2026-12-18, 28 days,
  AAPL 242.60, OTM, premium 4.74, 2 contracts held).
- NVDA270115C00200000 (2027-01-15, 56 days) must not appear.

## Q14. 2:1 split of MSFT in one transaction
Before -> after:
- Positions (4 rows): 1002 20 @ 410.00 -> 40 @ 205.00; 1003 14 @ 409.10 -> 28 @ 204.55;
  1006 40 @ 450.25 -> 80 @ 225.125; 1012 4 @ 503.50 -> 8 @ 251.75. Cost basis unchanged.
- Open MSFT orders (2 rows): 9 (1006, 10 @ 447.90) -> 20 @ 223.95;
  25 (1002, 5 @ 471.15) -> 10 @ 235.58 (235.575 rounded half away from zero).
- Latest MSFT close 483.21 -> 241.61; 10 price rows updated.
- Rows updated: position 4, trade_order 2, daily_price 10.
- Portfolio value of 1002, 1003, 1006, 1012 unchanged except half-cent rounding of the
  adjusted price: each rises by 0.01 per pre-split share
  (1002 +0.20, 1003 +0.14, 1006 +0.40, 1012 +0.04).

## Q15. Cancel stale open limit orders (placed before 2026-11-13)
Runs after Q14, so order 9 already shows the split-adjusted 20 @ 223.95.
- Before (orders placed before the cutoff that are not FILLED): 4 OPEN, 6 PARTIAL,
  7 OPEN (STOP), 9 OPEN, 11 CANCELLED.
- **3 rows updated**: orders 4, 6, 9 become CANCELLED.
- Order 7 stays OPEN (STOP, not LIMIT); order 11 was already CANCELLED and is not counted;
  recent open orders 19, 22, 25, 32 are untouched. Order 6 keeps its 20 filled shares.
