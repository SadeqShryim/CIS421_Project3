-- =====================================================================
-- CIS421 Assignment 3: Online Brokerage Database
-- File 04: queries and updates
--
-- Fifteen statements, each preceded by the English question it answers
-- and the course concept it demonstrates. scripts/run_all.sh runs each
-- section (a line "-- @@QNN" starts one) in its own session, after this
-- preamble, and writes the output to results/QNN.txt.
--
-- All dates are relative to the fixed as-of date @as_of (2026-11-20);
-- no query uses NOW() or CURDATE(), so results do not change with the
-- calendar. Q14 and Q15 modify data and must run last, in that order.
-- Expected answers: tests/expected_outcomes.md.
-- =====================================================================
USE brokerage;
SET @as_of = '2026-11-20';

-- @@Q01
-- Q01. Which customers live in Michigan? List their name, city, e-mail and
--      join date, newest member first.
-- Concept: Selection and projection (relational algebra sigma and pi) with ORDER BY.
SELECT CustID, FirstName, LastName, City, Email, JoinDate
FROM customer
WHERE State = 'MI'
ORDER BY JoinDate DESC, CustID;

-- @@Q02
-- Q02. Show the order blotter for the as-of day: every order placed on
--      @as_of with the customer's name, the security name, the order
--      details and the name of the exchange the order was routed to.
-- Concept: Multi-table equijoin over five relations. The ternary relationship
--          TRADE_ORDER is joined to each of its three participants (ACCOUNT,
--          SECURITY, EXCHANGE), and ACCOUNT to CUSTOMER through OWNS.
SELECT o.OrderID,
       TIME(o.PlacedAt)                     AS PlacedAt,
       CONCAT(c.FirstName, ' ', c.LastName) AS Customer,
       s.SecName,
       o.Side,
       o.Qty,
       o.OrderStatus                        AS Status,
       x.ExchName                           AS RoutedTo
FROM trade_order o
JOIN account  a ON a.AcctNo   = o.AcctNo
JOIN customer c ON c.CustID   = a.CustID
JOIN security s ON s.Ticker   = o.Ticker
JOIN exchange x ON x.ExchCode = o.ExchCode
WHERE o.PlacedAt >= @as_of                    -- range predicate, so the
  AND o.PlacedAt <  @as_of + INTERVAL 1 DAY   -- index on PlacedAt is usable
ORDER BY o.PlacedAt, o.OrderID;

-- @@Q03
-- Q03. What is each account's total portfolio value (cash plus the market
--      value of every position at its latest close), largest first?
-- Concept: View definition (CREATE VIEW) for derived attributes. The view is
--          built on v_position_value (MarketValue = Qty x latest close) with a
--          LEFT OUTER JOIN so accounts without positions still appear, then
--          queried like a base relation. Definition identical to 01_schema.sql.
CREATE OR REPLACE VIEW v_portfolio_value AS
SELECT a.AcctNo,
       a.CustID,
       a.AcctType,
       a.CashBalance,
       COALESCE(SUM(pv.MarketValue), 0)                  AS HoldingsValue,
       a.CashBalance + COALESCE(SUM(pv.MarketValue), 0)  AS PortfolioValue
FROM account a
LEFT JOIN v_position_value pv ON pv.AcctNo = a.AcctNo
GROUP BY a.AcctNo, a.CustID, a.AcctType, a.CashBalance;

SELECT p.AcctNo,
       c.FirstName,
       c.LastName,
       p.AcctType,
       p.CashBalance,
       p.HoldingsValue,
       p.PortfolioValue
FROM v_portfolio_value p
JOIN customer c ON c.CustID = p.CustID
ORDER BY p.PortfolioValue DESC, p.AcctNo;

-- @@Q04
-- Q04. What is the unrealized profit or loss of every position at the
--      latest close, in dollars and as a percent of cost? Largest loss first.
-- Concept: Derived attributes computed at query time: a correlated nested
--          query finds each security's latest TradeDate, and arithmetic with a
--          CASE expression applies the 100-share contract multiplier to options.
SELECT x.AcctNo,
       x.Ticker,
       x.Qty,
       x.AvgCost,
       x.LastClose,
       ROUND(x.Qty * x.Mult * x.AvgCost, 2)                    AS CostBasis,
       ROUND(x.Qty * x.Mult * x.LastClose, 2)                  AS MktValue,
       ROUND(x.Qty * x.Mult * (x.LastClose - x.AvgCost), 2)    AS UnrealPL,
       ROUND(100 * (x.LastClose - x.AvgCost) / NULLIF(x.AvgCost, 0), 2) AS PctPL
FROM (SELECT p.AcctNo, p.Ticker, s.SecType, p.Qty, p.AvgCost,
             dp.ClosePrice                                     AS LastClose,
             CASE WHEN s.SecType = 'OPTION' THEN 100 ELSE 1 END AS Mult
      FROM position p
      JOIN security s     ON s.Ticker  = p.Ticker
      JOIN daily_price dp ON dp.Ticker = p.Ticker
      WHERE dp.TradeDate = (SELECT MAX(d2.TradeDate)
                            FROM daily_price d2
                            WHERE d2.Ticker = p.Ticker
                              AND d2.TradeDate <= @as_of)) x
ORDER BY UnrealPL, x.AcctNo, x.Ticker;

-- @@Q05
-- Q05. Which securities are traded most often? For every ticker with at
--      least three orders, show the number of orders, the quantity actually
--      filled and the executed dollar value.
-- Concept: Grouping with aggregate functions, GROUP BY ... HAVING, and a LEFT
--          OUTER JOIN to FILL so that unfilled orders are still counted.
--          COUNT(DISTINCT) is needed because an order with several fills
--          appears once per fill after the join.
SELECT o.Ticker,
       COUNT(DISTINCT o.OrderID)                                  AS Orders,
       COALESCE(SUM(f.FillQty), 0)                                AS QtyFilled,
       ROUND(COALESCE(SUM(f.FillQty * f.FillPrice
                          * CASE WHEN s.SecType = 'OPTION' THEN 100 ELSE 1 END), 0), 2)
                                                                  AS ExecutedValue
FROM trade_order o
JOIN security s   ON s.Ticker  = o.Ticker
LEFT JOIN fill f  ON f.OrderID = o.OrderID
GROUP BY o.Ticker
HAVING COUNT(DISTINCT o.OrderID) >= 3
ORDER BY Orders DESC, ExecutedValue DESC, o.Ticker;

-- @@Q06
-- Q06. How is each account's holdings value allocated across sectors?
--      Stocks are grouped by their Sector; all ETFs form one bucket 'ETF'
--      and option contracts form one bucket 'Option'.
-- Concept: Aggregation over a CASE-derived grouping attribute, LEFT OUTER JOIN
--          to the STOCK subclass (only stocks have a Sector), and a join with
--          a derived table (nested query in FROM) holding each account's total.
SELECT b.AcctNo,
       b.Bucket,
       b.BucketValue,
       ROUND(100 * b.BucketValue / t.TotalValue, 2) AS PctOfHoldings
FROM (SELECT pv.AcctNo,
             CASE pv.SecType
               WHEN 'STOCK'  THEN st.Sector
               WHEN 'ETF'    THEN 'ETF'
               ELSE 'Option'
             END                  AS Bucket,
             SUM(pv.MarketValue)  AS BucketValue
      FROM v_position_value pv
      LEFT JOIN stock st ON st.Ticker = pv.Ticker
      GROUP BY pv.AcctNo, Bucket) b
JOIN (SELECT AcctNo, SUM(MarketValue) AS TotalValue
      FROM v_position_value
      GROUP BY AcctNo) t ON t.AcctNo = b.AcctNo
ORDER BY b.AcctNo, b.BucketValue DESC, b.Bucket;

-- @@Q07
-- Q07. How much is each account really exposed to one stock (NVDA) once
--      ETF holdings are looked through? Direct exposure is the market value
--      of NVDA shares held; indirect exposure is the market value of each ETF
--      held multiplied by NVDA's weight in that ETF.
-- Concept: UNION ALL of two union-compatible subqueries (direct and via the
--          M:N relationship ETF HOLDS STOCK), then aggregation of the combined
--          derived table; joined to the PortfolioValue view for a percentage.
SET @target = 'NVDA';

SELECT e.AcctNo,
       CONCAT(c.FirstName, ' ', c.LastName)                AS Owner,
       ROUND(SUM(e.Direct), 2)                             AS DirectExp,
       ROUND(SUM(e.ViaEtf), 2)                             AS ViaEtfExp,
       ROUND(SUM(e.Direct + e.ViaEtf), 2)                  AS TotalExp,
       ROUND(100 * SUM(e.Direct + e.ViaEtf) / p.HoldingsValue, 2) AS PctOfHoldings
FROM (SELECT pv.AcctNo, pv.MarketValue AS Direct, 0 AS ViaEtf
      FROM v_position_value pv
      WHERE pv.Ticker = @target
        AND pv.SecType = 'STOCK'
      UNION ALL
      SELECT pv.AcctNo, 0 AS Direct, pv.MarketValue * h.Weight / 100 AS ViaEtf
      FROM v_position_value pv
      JOIN etf_holding h ON h.EtfTicker = pv.Ticker
      WHERE h.StockTicker = @target) e
JOIN v_portfolio_value p ON p.AcctNo = e.AcctNo
JOIN account a           ON a.AcctNo = e.AcctNo
JOIN customer c          ON c.CustID = a.CustID
GROUP BY e.AcctNo, c.FirstName, c.LastName, p.HoldingsValue
ORDER BY TotalExp DESC, e.AcctNo;

-- @@Q08
-- Q08. Which accounts hold every stock in the Technology sector?
-- Concept: Relational division (relational algebra DIVISION) expressed with a
--          double NOT EXISTS: select an account when there is no Technology
--          stock that the account does not hold.
SELECT a.AcctNo,
       c.FirstName,
       c.LastName,
       a.AcctType
FROM account a
JOIN customer c ON c.CustID = a.CustID
WHERE NOT EXISTS (
        SELECT *
        FROM stock s
        WHERE s.Sector = 'Technology'
          AND NOT EXISTS (
                SELECT *
                FROM position p
                WHERE p.AcctNo = a.AcctNo
                  AND p.Ticker = s.Ticker))
ORDER BY a.AcctNo;

-- @@Q09
-- Q09. Which customers have never placed an order? Show how many accounts
--      each of them owns.
-- Concept: LEFT OUTER JOIN chain (CUSTOMER -> ACCOUNT -> TRADE_ORDER) keeps
--          customers with no matching tuples; GROUP BY customer with
--          HAVING COUNT(OrderID) = 0 is needed because a customer can own one
--          account with orders and another without (a plain IS NULL test on
--          the joined rows would wrongly return customer 8).
SELECT c.CustID,
       c.FirstName,
       c.LastName,
       c.JoinDate,
       COUNT(DISTINCT a.AcctNo) AS Accounts
FROM customer c
LEFT JOIN account a     ON a.CustID = c.CustID
LEFT JOIN trade_order o ON o.AcctNo = a.AcctNo
GROUP BY c.CustID, c.FirstName, c.LastName, c.JoinDate
HAVING COUNT(o.OrderID) = 0
ORDER BY c.CustID;

-- @@Q10
-- Q10. Which orders were only partially filled? Compare each order's
--      quantity with the total of its fills and show the remaining quantity
--      and the volume-weighted average fill price.
-- Concept: Join of the weak entity FILL with its owner TRADE_ORDER, grouping by
--          the owner key, and a HAVING condition that compares an aggregate
--          (SUM of FillQty) with an attribute of the group.
SELECT o.OrderID,
       o.AcctNo,
       o.Ticker,
       o.Side,
       o.OrderType                                          AS Type,
       o.Qty,
       SUM(f.FillQty)                                       AS Filled,
       o.Qty - SUM(f.FillQty)                               AS Remain,
       ROUND(100 * SUM(f.FillQty) / o.Qty, 2)               AS PctFill,
       COUNT(*)                                             AS Fills,
       ROUND(SUM(f.FillQty * f.FillPrice) / SUM(f.FillQty), 2) AS AvgPx,
       o.OrderStatus                                        AS Status
FROM trade_order o
JOIN fill f ON f.OrderID = o.OrderID
GROUP BY o.OrderID, o.AcctNo, o.Ticker, o.Side, o.OrderType, o.Qty, o.OrderStatus
HAVING SUM(f.FillQty) < o.Qty
ORDER BY o.OrderID;

-- @@Q11
-- Q11. Which customers have referred the most new customers, and whom did
--      they refer?
-- Concept: Recursive relationship REFERS queried with a self-join of CUSTOMER
--          under two aliases (role names referrer and referred), with GROUP BY.
SELECT r.CustID,
       r.FirstName,
       r.LastName,
       COUNT(*)                                                    AS Referrals,
       GROUP_CONCAT(n.FirstName ORDER BY n.CustID SEPARATOR ', ')  AS Referred
FROM customer r
JOIN customer n ON n.ReferredBy = r.CustID
GROUP BY r.CustID, r.FirstName, r.LastName
ORDER BY Referrals DESC, r.CustID;

-- @@Q12
-- Q12. Which five stocks or ETFs fell the most on the as-of day, compared
--      with the previous trading day's close?
-- Concept: Self-join of the weak entity DAILY_PRICE (today t, previous day y),
--          where the previous trading day is found by a correlated nested
--          query rather than a hard-coded date (weekends are skipped
--          automatically). Options are excluded because their premiums are
--          leveraged and would crowd out the underlying securities.
SELECT t.Ticker,
       s.SecType,
       y.TradeDate                                              AS PrevDate,
       y.ClosePrice                                             AS PrevClose,
       t.ClosePrice                                             AS Close,
       t.ClosePrice - y.ClosePrice                              AS Chg,
       ROUND(100 * (t.ClosePrice - y.ClosePrice) / y.ClosePrice, 2) AS PctChange
FROM daily_price t
JOIN daily_price y ON y.Ticker = t.Ticker
JOIN security s    ON s.Ticker = t.Ticker
WHERE t.TradeDate = @as_of
  AND y.TradeDate = (SELECT MAX(d.TradeDate)
                     FROM daily_price d
                     WHERE d.Ticker = t.Ticker
                       AND d.TradeDate < t.TradeDate)
  AND s.SecType IN ('STOCK', 'ETF')
  AND t.ClosePrice < y.ClosePrice
ORDER BY PctChange, t.Ticker
LIMIT 5;

-- @@Q13
-- Q13. Which option contracts expire within 30 days of the as-of date? Show
--      days to expiration, the underlying stock's latest close, whether the
--      contract is in or out of the money, its own latest premium and how
--      many contracts customers hold.
-- Concept: Join of the OPTION_CONTRACT subclass with its UNDERLYING stock's
--          prices, date arithmetic (DATEDIFF, INTERVAL), a CASE expression, and
--          a scalar subquery in the SELECT list.
SELECT oc.Ticker,
       oc.OptType                                      AS Type,
       oc.Strike,
       oc.Expiration                                   AS Expires,
       DATEDIFF(oc.Expiration, @as_of)                 AS Days,
       oc.UnderlyingTicker                             AS Stock,
       u.ClosePrice                                    AS StockPx,
       CASE
         WHEN oc.OptType = 'CALL' AND u.ClosePrice > oc.Strike THEN 'ITM'
         WHEN oc.OptType = 'PUT'  AND u.ClosePrice < oc.Strike THEN 'ITM'
         WHEN u.ClosePrice = oc.Strike                        THEN 'ATM'
         ELSE 'OTM'
       END                                             AS Moneyness,
       op.ClosePrice                                   AS Premium,
       (SELECT COALESCE(SUM(p.Qty), 0)
        FROM position p
        WHERE p.Ticker = oc.Ticker)                    AS Held
FROM option_contract oc
JOIN daily_price u  ON u.Ticker  = oc.UnderlyingTicker AND u.TradeDate  = @as_of
JOIN daily_price op ON op.Ticker = oc.Ticker           AND op.TradeDate = @as_of
WHERE oc.Expiration BETWEEN @as_of AND @as_of + INTERVAL 30 DAY
ORDER BY oc.Expiration, oc.Ticker;

-- @@Q14
-- Q14. Apply a 2-for-1 stock split of MSFT. Every per-share quantity must
--      change together: holdings double and their average cost halves, open
--      (unfilled) MSFT orders double in quantity and halve in price, and the
--      price history is split-adjusted. Show the affected rows before and after.
--      A partially filled order would need its unfilled remainder re-entered,
--      because its fills are recorded in pre-split shares; the data has none.
-- Concept: Multi-statement UPDATE inside one transaction (START TRANSACTION ...
--          COMMIT) so the three related updates are atomic. Market value and
--          cost basis are invariant under the split; the only difference is
--          half-cent rounding of the adjusted price (prices keep 2 decimals).

START TRANSACTION;

-- Before: MSFT positions, open MSFT orders, latest MSFT price, account values.
SELECT 'before' AS Snapshot, p.AcctNo, p.Ticker, p.Qty, p.AvgCost,
       ROUND(p.Qty * p.AvgCost, 2) AS CostBasis
FROM position p
WHERE p.Ticker = 'MSFT'
ORDER BY p.AcctNo;

SELECT 'before' AS Snapshot, OrderID, AcctNo, Side, OrderType, Qty, LimitPrice, OrderStatus
FROM trade_order
WHERE Ticker = 'MSFT' AND OrderStatus = 'OPEN'
ORDER BY OrderID;

SELECT 'before' AS Snapshot, Ticker, TradeDate, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume
FROM daily_price
WHERE Ticker = 'MSFT' AND TradeDate = @as_of;

SELECT 'before' AS Snapshot, AcctNo, HoldingsValue, PortfolioValue
FROM v_portfolio_value
WHERE AcctNo IN (SELECT AcctNo FROM position WHERE Ticker = 'MSFT')
ORDER BY AcctNo;

-- The split.
UPDATE position
SET Qty = Qty * 2,
    AvgCost = AvgCost / 2
WHERE Ticker = 'MSFT';
SELECT 'position' AS TableUpdated, ROW_COUNT() AS rows_updated;

-- Every unfilled MSFT order of any type (a MARKET order's NULL price stays NULL).
UPDATE trade_order
SET Qty = Qty * 2,
    LimitPrice = ROUND(LimitPrice / 2, 2)
WHERE Ticker = 'MSFT'
  AND OrderStatus = 'OPEN';
SELECT 'trade_order' AS TableUpdated, ROW_COUNT() AS rows_updated;

UPDATE daily_price
SET OpenPrice  = ROUND(OpenPrice / 2, 2),
    HighPrice  = ROUND(HighPrice / 2, 2),
    LowPrice   = ROUND(LowPrice / 2, 2),
    ClosePrice = ROUND(ClosePrice / 2, 2),
    Volume     = Volume * 2
WHERE Ticker = 'MSFT';
SELECT 'daily_price' AS TableUpdated, ROW_COUNT() AS rows_updated;

-- After: the same rows.
SELECT 'after' AS Snapshot, p.AcctNo, p.Ticker, p.Qty, p.AvgCost,
       ROUND(p.Qty * p.AvgCost, 2) AS CostBasis
FROM position p
WHERE p.Ticker = 'MSFT'
ORDER BY p.AcctNo;

SELECT 'after' AS Snapshot, OrderID, AcctNo, Side, OrderType, Qty, LimitPrice, OrderStatus
FROM trade_order
WHERE Ticker = 'MSFT' AND OrderStatus = 'OPEN'
ORDER BY OrderID;

SELECT 'after' AS Snapshot, Ticker, TradeDate, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume
FROM daily_price
WHERE Ticker = 'MSFT' AND TradeDate = @as_of;

SELECT 'after' AS Snapshot, AcctNo, HoldingsValue, PortfolioValue
FROM v_portfolio_value
WHERE AcctNo IN (SELECT AcctNo FROM position WHERE Ticker = 'MSFT')
ORDER BY AcctNo;

COMMIT;

-- @@Q15
-- Q15. Cancel every stale limit order: a LIMIT order still OPEN or PARTIAL
--      that was placed more than 7 days before the as-of date. Show the
--      candidate orders before and after. (Runs after Q14, so MSFT order 9
--      already carries its split-adjusted quantity and price.)
-- Concept: UPDATE with a compound WHERE condition (type, status set
--          membership, date arithmetic). STOP orders, already cancelled
--          orders and recent orders must be left unchanged; fills already
--          executed on a partial order are kept.
SELECT 'before' AS Snapshot, o.OrderID, o.AcctNo, o.Ticker, o.OrderType AS Type, o.Qty,
       o.LimitPrice, DATE(o.PlacedAt) AS Placed, o.OrderStatus AS Status,
       (SELECT COALESCE(SUM(f.FillQty), 0) FROM fill f WHERE f.OrderID = o.OrderID) AS Filled
FROM trade_order o
WHERE o.PlacedAt < @as_of - INTERVAL 7 DAY
  AND o.OrderStatus <> 'FILLED'
ORDER BY o.OrderID;

UPDATE trade_order
SET OrderStatus = 'CANCELLED'
WHERE OrderType = 'LIMIT'
  AND OrderStatus IN ('OPEN', 'PARTIAL')
  AND PlacedAt < @as_of - INTERVAL 7 DAY;
SELECT ROW_COUNT() AS rows_updated;

SELECT 'after' AS Snapshot, o.OrderID, o.AcctNo, o.Ticker, o.OrderType AS Type, o.Qty,
       o.LimitPrice, DATE(o.PlacedAt) AS Placed, o.OrderStatus AS Status,
       (SELECT COALESCE(SUM(f.FillQty), 0) FROM fill f WHERE f.OrderID = o.OrderID) AS Filled
FROM trade_order o
WHERE o.PlacedAt < @as_of - INTERVAL 7 DAY
  AND o.OrderStatus <> 'FILLED'
ORDER BY o.OrderID;
