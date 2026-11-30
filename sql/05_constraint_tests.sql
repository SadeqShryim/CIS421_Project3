-- =====================================================================
-- CIS421 Assignment 3: Online Brokerage Database
-- File 05: integrity constraint tests
--
-- Each section starts with a header line read by scripts/run_all.sh:
--     -- @@<ID> expect=<errno|EMPTY|OK>
-- and runs as root inside START TRANSACTION ... ROLLBACK, so nothing a
-- test does is kept.
--   errno : the LAST statement of the section must fail with exactly this
--           MySQL error number (earlier statements are setup and succeed)
--   EMPTY : a verification query that must return no rows
--   OK    : a demonstration of a referential action; its SELECTs show the
--           effect inside the rolled-back transaction
--
-- Error numbers used:
--   1048 column cannot be null            1062 duplicate key (PK or UNIQUE)
--   1451 cannot delete parent (RESTRICT)  1452 child row has no parent (FK)
--   1644 SIGNAL from a trigger            3105 value given for generated column
--   3819 CHECK constraint violated
-- Results: results/constraint_tests.txt
-- =====================================================================
USE brokerage;

-- ---------------------------------------------------------------------
-- A. Referential integrity on INSERT (foreign keys)
-- ---------------------------------------------------------------------

-- @@T01 expect=1452
-- OWNS: every account must belong to an existing customer.
-- Customer 999 does not exist.
INSERT INTO account (AcctNo, CustID, OpenDate, CashBalance, AcctStatus, AcctType)
VALUES (2001, 999, '2026-11-01', 0.00, 'ACTIVE', 'CASH');

-- @@T02 expect=1452
-- POSITION: a holding must refer to a listed security. 'ZZZZ' is not one.
INSERT INTO position (AcctNo, Ticker, Qty, AvgCost) VALUES (1001, 'ZZZZ', 10, 5.00);

-- @@T03 expect=1452
-- TRADE_ORDER (ternary): the exchange participant must exist.
-- 'XLON' is not in the exchange table.
INSERT INTO trade_order (AcctNo, Ticker, ExchCode, Side, OrderType, Qty, LimitPrice, PlacedAt, OrderStatus)
VALUES (1001, 'AAPL', 'XLON', 'BUY', 'MARKET', 1, NULL, '2026-11-20 10:00:00', 'OPEN');

-- @@T04 expect=1452
-- UNDERLYING: an option's underlying must be a STOCK. SPY is an ETF, so the
-- FK to stock(Ticker) rejects it even though SPY is a valid security.
INSERT INTO security (Ticker, SecName, SecType, ExchCode)
VALUES ('SPY261218C00700000', 'SPY Dec 18 2026 700 Call', 'OPTION', 'XCBO');
INSERT INTO option_contract (Ticker, OptType, Strike, Expiration, UnderlyingTicker)
VALUES ('SPY261218C00700000', 'CALL', 700.00, '2026-12-18', 'SPY');

-- @@T05 expect=1452
-- Disjoint specialization: account 1001 is a CASH account, so it cannot also
-- get a margin_account row. The composite FK (AcctNo, AcctType='MARGIN') fails.
INSERT INTO margin_account (AcctNo, MarginLimit, InterestRate) VALUES (1001, 10000.00, 6.500);

-- @@T06 expect=1452
-- Disjoint specialization for SECURITY: SPY is an ETF, so it cannot also be a STOCK.
INSERT INTO stock (Ticker, Sector, SharesOutstanding) VALUES ('SPY', 'Technology', 1000000);

-- @@T07 expect=1452
-- FILL is a weak entity: its owner order must exist. Order 999 does not.
-- (The fill trigger finds no order and lets the FK report the error.)
INSERT INTO fill (OrderID, FillNo, FillQty, FillPrice, FilledAt)
VALUES (999, 1, 1, 100.00, '2026-11-20 10:00:00');

-- @@T08 expect=1452
-- WATCHLIST: the customer must exist.
INSERT INTO watchlist (CustID, Ticker, AddedAt) VALUES (999, 'AAPL', '2026-11-20 09:00:00');

-- @@T09 expect=1452
-- DIVIDEND is a weak entity of STOCK, not of SECURITY: QQQ is an ETF.
INSERT INTO dividend (Ticker, ExDate, PayDate, AmountPerShare)
VALUES ('QQQ', '2026-12-21', '2026-12-31', 0.7000);

-- @@T10 expect=1452
-- HOLDS: the holder must be an ETF. AAPL is a stock and cannot hold MSFT.
INSERT INTO etf_holding (EtfTicker, StockTicker, Weight) VALUES ('AAPL', 'MSFT', 5.000);

/* ===== B. Referential integrity on DELETE (RESTRICT protects history) ===== */

-- @@T11 expect=1451
-- An account with orders and positions cannot be deleted (financial history).
DELETE FROM account WHERE AcctNo = 1001;

-- @@T12 expect=1451
-- A security with price history cannot be deleted (DAILY_PRICE is RESTRICT).
-- Real securities also have orders, which would be reported first, so a
-- temporary security with one price row isolates the daily_price FK.
INSERT INTO security (Ticker, SecName, SecType, ExchCode) VALUES ('TMPX', 'Temp X', 'STOCK', 'XNYS');
INSERT INTO daily_price (Ticker, TradeDate, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume)
VALUES ('TMPX', '2026-11-20', 10.00, 10.50, 9.80, 10.20, 5000);
DELETE FROM security WHERE Ticker = 'TMPX';

-- @@T13 expect=1451
-- An order with executions cannot be deleted: fills are an audit record.
DELETE FROM trade_order WHERE OrderID = 1;

-- @@T14 expect=1451
-- A customer who owns accounts cannot be deleted (OWNS is RESTRICT).
DELETE FROM customer WHERE CustID = 1;

-- @@T15 expect=1451
-- An exchange that lists securities cannot be deleted (LISTED_ON is RESTRICT).
-- A temporary exchange with one listing and no orders isolates that FK.
INSERT INTO exchange (ExchCode, ExchName, Country, TimeZone)
VALUES ('XTMP', 'Temporary Exchange', 'United States', 'America/New_York');
INSERT INTO security (Ticker, SecName, SecType, ExchCode) VALUES ('TMPL', 'Temp Listing', 'STOCK', 'XTMP');
DELETE FROM exchange WHERE ExchCode = 'XTMP';

-- @@T16 expect=1451
-- A stock that is the underlying of an option cannot be removed (UNDERLYING
-- is RESTRICT). AAPL is also held by ETFs, so those holdings are removed
-- first inside the transaction to isolate the option_contract FK.
DELETE FROM etf_holding WHERE StockTicker = 'AAPL';
DELETE FROM stock WHERE Ticker = 'AAPL';

-- @@T17 expect=1451
-- A stock held by an ETF cannot silently disappear from the ETF's
-- composition (stock side of HOLDS is RESTRICT). KO has no options,
-- so this isolates the etf_holding FK.
DELETE FROM stock WHERE Ticker = 'KO';

/* ===== C. Domain and tuple constraints (CHECK) ===== */

-- @@T18 expect=3819
-- A MARKET order executes at the market price, so it cannot carry a LimitPrice.
INSERT INTO trade_order (AcctNo, Ticker, ExchCode, Side, OrderType, Qty, LimitPrice, PlacedAt, OrderStatus)
VALUES (1001, 'AAPL', 'XNAS', 'BUY', 'MARKET', 1, 240.00, '2026-11-20 10:00:00', 'OPEN');

-- @@T19 expect=3819
-- A LIMIT order must state its limit price.
INSERT INTO trade_order (AcctNo, Ticker, ExchCode, Side, OrderType, Qty, LimitPrice, PlacedAt, OrderStatus)
VALUES (1001, 'AAPL', 'XNAS', 'BUY', 'LIMIT', 1, NULL, '2026-11-20 10:00:00', 'OPEN');

-- @@T20 expect=3819
-- Order quantity must be positive.
INSERT INTO trade_order (AcctNo, Ticker, ExchCode, Side, OrderType, Qty, LimitPrice, PlacedAt, OrderStatus)
VALUES (1001, 'AAPL', 'XNAS', 'BUY', 'MARKET', -5, NULL, '2026-11-20 10:00:00', 'OPEN');

-- @@T21 expect=3819
-- OrderStatus is restricted to OPEN, PARTIAL, FILLED, CANCELLED.
UPDATE trade_order SET OrderStatus = 'PENDING' WHERE OrderID = 4;

-- @@T22 expect=3819
-- Markets are closed on weekends: 2026-11-21 is a Saturday.
INSERT INTO daily_price (Ticker, TradeDate, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume)
VALUES ('AAPL', '2026-11-21', 242.00, 244.00, 241.00, 243.00, 1000000);

-- @@T23 expect=3819
-- The daily high cannot be below the close (2026-11-23 is a Monday).
INSERT INTO daily_price (Ticker, TradeDate, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume)
VALUES ('AAPL', '2026-11-23', 242.00, 243.00, 241.00, 245.00, 1000000);

-- @@T24 expect=3819
-- Customers must be at least 18 years old on their JoinDate.
INSERT INTO customer (CustID, FirstName, LastName, Street, City, State, Zip, Email, DOB, JoinDate, ReferredBy)
VALUES (50, 'Test', 'Minor', '1 Main St', 'Dearborn', 'MI', '48128', 'test.minor@example.com',
        '2010-05-01', '2026-11-01', NULL);

-- @@T25 expect=3819
-- State must be a two-letter upper-case code ('mi' is rejected).
INSERT INTO customer (CustID, FirstName, LastName, Street, City, State, Zip, Email, DOB, JoinDate, ReferredBy)
VALUES (51, 'Test', 'State', '1 Main St', 'Dearborn', 'mi', '48128', 'test.state@example.com',
        '1990-01-01', '2026-11-01', NULL);

-- @@T26 expect=3819
-- ZIP code must be exactly five digits.
INSERT INTO customer (CustID, FirstName, LastName, Street, City, State, Zip, Email, DOB, JoinDate, ReferredBy)
VALUES (52, 'Test', 'Zip', '1 Main St', 'Dearborn', 'MI', '4812', 'test.zip@example.com',
        '1990-01-01', '2026-11-01', NULL);

-- @@T27 expect=3819
-- E-mail must look like an address (something@domain.tld).
INSERT INTO customer (CustID, FirstName, LastName, Street, City, State, Zip, Email, DOB, JoinDate, ReferredBy)
VALUES (53, 'Test', 'Email', '1 Main St', 'Dearborn', 'MI', '48128', 'not-an-email',
        '1990-01-01', '2026-11-01', NULL);

-- @@T28 expect=3819
-- Phone numbers use the NNN-NNN-NNNN format.
INSERT INTO customer_phone (CustID, Phone) VALUES (1, '3135550199');

-- @@T29 expect=3819
-- ETF expense ratio is a percent per year and must be below 5.
UPDATE etf SET ExpenseRatio = 7.500 WHERE Ticker = 'SPY';

-- @@T30 expect=3819
-- Cash balance cannot be negative (margin borrowing is out of scope).
UPDATE account SET CashBalance = -100.00 WHERE AcctNo = 1007;

-- @@T31 expect=3819
-- A position with zero shares is not a holding (no zero or short positions).
UPDATE position SET Qty = 0 WHERE AcctNo = 1001 AND Ticker = 'AAPL';

-- @@T32 expect=3819
-- IRAType is ROTH or TRADITIONAL only.
UPDATE ira_account SET IRAType = 'SEP' WHERE AcctNo = 1003;

-- @@T33 expect=3819
-- AcctType (the defining attribute of the specialization) is CASH, MARGIN or IRA.
INSERT INTO account (AcctNo, CustID, OpenDate, CashBalance, AcctStatus, AcctType)
VALUES (2002, 1, '2026-11-01', 0.00, 'ACTIVE', 'CRYPTO');

-- @@T34 expect=3819
-- Option strike price must be positive.
UPDATE option_contract SET Strike = 0 WHERE Ticker = 'AAPL261218C00250000';

-- @@T35 expect=3819
-- A dividend cannot be paid before its ex-dividend date.
INSERT INTO dividend (Ticker, ExDate, PayDate, AmountPerShare)
VALUES ('KO', '2027-03-01', '2027-02-15', 0.5300);

/* ===== D. NOT NULL ===== */

-- @@T36 expect=1048
-- LastName is a required component of the composite attribute Name.
INSERT INTO customer (CustID, FirstName, LastName, Street, City, State, Zip, Email, DOB, JoinDate, ReferredBy)
VALUES (54, 'Test', NULL, '1 Main St', 'Dearborn', 'MI', '48128', 'test.null@example.com',
        '1990-01-01', '2026-11-01', NULL);

-- @@T37 expect=1048
-- Every order records when it was placed.
INSERT INTO trade_order (AcctNo, Ticker, ExchCode, Side, OrderType, Qty, LimitPrice, PlacedAt, OrderStatus)
VALUES (1001, 'AAPL', 'XNAS', 'BUY', 'MARKET', 1, NULL, NULL, 'OPEN');

-- @@T38 expect=1048
-- LISTED_ON has total participation: a security must have an exchange.
INSERT INTO security (Ticker, SecName, SecType, ExchCode) VALUES ('NEWCO', 'NewCo Inc.', 'STOCK', NULL);

/* ===== E. Key constraints (PRIMARY KEY, UNIQUE) ===== */

-- @@T39 expect=1062
-- Entity integrity: CustID 1 already exists.
INSERT INTO customer (CustID, FirstName, LastName, Street, City, State, Zip, Email, DOB, JoinDate, ReferredBy)
VALUES (1, 'Dup', 'Key', '1 Main St', 'Dearborn', 'MI', '48128', 'dup.key@example.com',
        '1990-01-01', '2026-11-01', NULL);

-- @@T40 expect=1062
-- Weak entity key: (OrderID 22, FillNo 1) already exists. Order 22 still has
-- unfilled quantity, so the overfill trigger passes and the PK is what fails.
INSERT INTO fill (OrderID, FillNo, FillQty, FillPrice, FilledAt)
VALUES (22, 1, 1, 191.00, '2026-11-20 15:00:00');

-- @@T41 expect=1062
-- Email is a candidate key (UNIQUE): it is already used by customer 1.
INSERT INTO customer (CustID, FirstName, LastName, Street, City, State, Zip, Email, DOB, JoinDate, ReferredBy)
VALUES (55, 'Maya', 'Copy', '1 Main St', 'Dearborn', 'MI', '48128', 'maya.patel@example.com',
        '1990-01-01', '2026-11-01', NULL);

-- @@T42 expect=1062
-- DAILY_PRICE partial key: one price row per security per trading day.
INSERT INTO daily_price (Ticker, TradeDate, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume)
VALUES ('AAPL', '2026-11-20', 240.00, 245.00, 239.00, 241.00, 1000);

-- @@T43 expect=1062
-- POSITION key (AcctNo, Ticker): an account holds a security at most once.
INSERT INTO position (AcctNo, Ticker, Qty, AvgCost) VALUES (1001, 'AAPL', 1, 200.00);

-- @@T44 expect=1062
-- Candidate key of OPTION_CONTRACT: the same underlying, type, strike and
-- expiration cannot be listed twice under a different ticker.
INSERT INTO security (Ticker, SecName, SecType, ExchCode)
VALUES ('AAPL261218C00250001', 'Duplicate contract', 'OPTION', 'XCBO');
INSERT INTO option_contract (Ticker, OptType, Strike, Expiration, UnderlyingTicker)
VALUES ('AAPL261218C00250001', 'CALL', 250.00, '2026-12-18', 'AAPL');

/* ===== F. Generated column (defining attribute of a subclass) ===== */

-- @@T45 expect=3105
-- cash_account.AcctType is generated as the constant 'CASH'; it cannot be set.
INSERT INTO account (AcctNo, CustID, OpenDate, CashBalance, AcctStatus, AcctType)
VALUES (2003, 1, '2026-11-01', 0.00, 'ACTIVE', 'CASH');
INSERT INTO cash_account (AcctNo, AcctType, SettlementDays) VALUES (2003, 'MARGIN', 1);

/* ===== G. Trigger-enforced rules (span several rows or tables) ===== */

-- @@T46 expect=1644
-- Overfill: order 22 is for 100 shares and 65 are already filled; another
-- 40 would make 105.
INSERT INTO fill (OrderID, FillNo, FillQty, FillPrice, FilledAt)
VALUES (22, 3, 40, 191.10, '2026-11-20 15:00:00');

-- @@T47 expect=1644
-- A fully filled order (order 1: 5 of 5) cannot receive another fill.
INSERT INTO fill (OrderID, FillNo, FillQty, FillPrice, FilledAt)
VALUES (1, 2, 1, 240.00, '2026-11-09 10:00:00');

-- @@T48 expect=1644
-- An execution cannot happen before the order exists: order 22 was placed at
-- 2026-11-20 13:45:00.
INSERT INTO fill (OrderID, FillNo, FillQty, FillPrice, FilledAt)
VALUES (22, 3, 1, 191.10, '2026-11-20 09:30:00');

-- @@T49 expect=1644
-- The overfill rule also holds when a fill is corrected: raising fill 1 of
-- order 22 from 40 to 90 gives 90 + 25 = 115 > 100.
UPDATE fill SET FillQty = 90 WHERE OrderID = 22 AND FillNo = 1;

/* ===== H. Verification queries: rules MySQL cannot declare. Each must return no rows on the loaded data. ===== */

-- @@V01 expect=EMPTY
-- Total specialization of ACCOUNT: every account appears in exactly one
-- subclass table (D-02). Lists any account in zero or several subclasses.
SELECT a.AcctNo, a.AcctType,
       (SELECT COUNT(*) FROM cash_account   c WHERE c.AcctNo = a.AcctNo)
     + (SELECT COUNT(*) FROM margin_account m WHERE m.AcctNo = a.AcctNo)
     + (SELECT COUNT(*) FROM ira_account    i WHERE i.AcctNo = a.AcctNo) AS subclass_rows
FROM account a
HAVING subclass_rows <> 1;

-- @@V02 expect=EMPTY
-- Total specialization of SECURITY: every security is exactly one of
-- STOCK, ETF, OPTION_CONTRACT.
SELECT s.Ticker, s.SecType,
       (SELECT COUNT(*) FROM stock           k WHERE k.Ticker = s.Ticker)
     + (SELECT COUNT(*) FROM etf             e WHERE e.Ticker = s.Ticker)
     + (SELECT COUNT(*) FROM option_contract o WHERE o.Ticker = s.Ticker) AS subclass_rows
FROM security s
HAVING subclass_rows <> 1;

-- @@V03 expect=EMPTY
-- ETF weights are percentages of one fund, so they cannot add up to more
-- than 100 (a CHECK cannot compare rows).
SELECT EtfTicker, SUM(Weight) AS total_weight
FROM etf_holding
GROUP BY EtfTicker
HAVING SUM(Weight) > 100;

-- @@V04 expect=EMPTY
-- Every fill price lies inside that security's low/high range on the fill date.
SELECT f.OrderID, f.FillNo, o.Ticker, f.FillPrice, p.LowPrice, p.HighPrice
FROM fill f
JOIN trade_order o ON o.OrderID = f.OrderID
JOIN daily_price p ON p.Ticker = o.Ticker AND p.TradeDate = DATE(f.FilledAt)
WHERE f.FillPrice NOT BETWEEN p.LowPrice AND p.HighPrice;

-- @@V05 expect=EMPTY
-- Every fill falls on a loaded trading day (so V04 really checked all fills).
SELECT f.OrderID, f.FillNo, f.FilledAt
FROM fill f
JOIN trade_order o ON o.OrderID = f.OrderID
WHERE NOT EXISTS (SELECT 1 FROM daily_price p
                  WHERE p.Ticker = o.Ticker AND p.TradeDate = DATE(f.FilledAt));

-- @@V06 expect=EMPTY
-- No order is overfilled.
SELECT o.OrderID, o.Qty, SUM(f.FillQty) AS filled
FROM trade_order o
JOIN fill f ON f.OrderID = o.OrderID
GROUP BY o.OrderID, o.Qty
HAVING SUM(f.FillQty) > o.Qty;

-- @@V07 expect=EMPTY
-- OrderStatus agrees with the fills: OPEN has none, PARTIAL is strictly
-- between 0 and Qty, FILLED equals Qty.
SELECT o.OrderID, o.OrderStatus, o.Qty, COALESCE(SUM(f.FillQty), 0) AS filled
FROM trade_order o
LEFT JOIN fill f ON f.OrderID = o.OrderID
GROUP BY o.OrderID, o.OrderStatus, o.Qty
HAVING (o.OrderStatus = 'OPEN'    AND filled <> 0)
    OR (o.OrderStatus = 'PARTIAL' AND NOT (filled > 0 AND filled < o.Qty))
    OR (o.OrderStatus = 'FILLED'  AND filled <> o.Qty);

-- @@V08 expect=EMPTY
-- Option positions are whole contracts (fractional shares apply to stocks
-- and ETFs only; not declarable because it depends on SecType in another table).
SELECT p.AcctNo, p.Ticker, p.Qty
FROM position p
JOIN security s ON s.Ticker = p.Ticker
WHERE s.SecType = 'OPTION' AND p.Qty <> FLOOR(p.Qty);

-- @@V09 expect=EMPTY
-- An account cannot be opened before its owner joined (spans two tables).
SELECT a.AcctNo, a.OpenDate, c.CustID, c.JoinDate
FROM account a
JOIN customer c ON c.CustID = a.CustID
WHERE a.OpenDate < c.JoinDate;

-- @@V10 expect=EMPTY
-- No order was placed after the account was closed or while frozen, and
-- closed accounts hold no positions and no cash.
SELECT a.AcctNo, a.AcctStatus, 'has open order' AS problem
FROM account a JOIN trade_order o ON o.AcctNo = a.AcctNo
WHERE a.AcctStatus <> 'ACTIVE' AND o.OrderStatus IN ('OPEN', 'PARTIAL')
UNION ALL
SELECT a.AcctNo, a.AcctStatus, 'closed but holds assets'
FROM account a
WHERE a.AcctStatus = 'CLOSED'
  AND (a.CashBalance <> 0 OR EXISTS (SELECT 1 FROM position p WHERE p.AcctNo = a.AcctNo));

/* ===== I. Referential actions working as designed (OK, rolled back) ===== */

-- @@R01 expect=OK
-- CASCADE on the multivalued attribute and on WATCHLIST: deleting customer 10
-- (no accounts) also removes the customer's phone and watchlist rows.
SELECT 'before' AS state,
       (SELECT COUNT(*) FROM customer_phone WHERE CustID = 10) AS phones,
       (SELECT COUNT(*) FROM watchlist      WHERE CustID = 10) AS watchlist_rows;
DELETE FROM customer WHERE CustID = 10;
SELECT 'after' AS state,
       (SELECT COUNT(*) FROM customer_phone WHERE CustID = 10) AS phones,
       (SELECT COUNT(*) FROM watchlist      WHERE CustID = 10) AS watchlist_rows;

-- @@R02 expect=OK
-- SET NULL on the recursive REFERS relationship. Every real referrer (1-4)
-- owns accounts, so deleting one fails with 1451 (see T14); OWNS is RESTRICT
-- and takes priority. To isolate SET NULL, a temporary referrer 60 with no
-- accounts is made the referrer of customer 10, then deleted.
INSERT INTO customer (CustID, FirstName, LastName, Street, City, State, Zip, Email, DOB, JoinDate, ReferredBy)
VALUES (60, 'Temp', 'Referrer', '1 Main St', 'Dearborn', 'MI', '48128', 'temp.referrer@example.com',
        '1980-01-01', '2018-01-01', NULL);
UPDATE customer SET ReferredBy = 60 WHERE CustID = 10;
SELECT 'before' AS state, CustID, ReferredBy FROM customer WHERE CustID = 10;
DELETE FROM customer WHERE CustID = 60;
SELECT 'after' AS state, CustID, ReferredBy FROM customer WHERE CustID = 10;

-- @@R03 expect=OK
-- CASCADE from superclass to subclass: closed account 1013 has no orders and
-- no positions, so it can be deleted, and its cash_account row goes with it.
SELECT 'before' AS state,
       (SELECT COUNT(*) FROM account      WHERE AcctNo = 1013) AS account_rows,
       (SELECT COUNT(*) FROM cash_account WHERE AcctNo = 1013) AS cash_account_rows;
DELETE FROM account WHERE AcctNo = 1013;
SELECT 'after' AS state,
       (SELECT COUNT(*) FROM account      WHERE AcctNo = 1013) AS account_rows,
       (SELECT COUNT(*) FROM cash_account WHERE AcctNo = 1013) AS cash_account_rows;

-- @@R04 expect=OK
-- Two-level CASCADE: deleting a security cascades to its etf subclass row,
-- which cascades to the ETF's etf_holding rows. Uses a temporary ETF 'TST'
-- with no prices (a security with prices is protected, see T12).
INSERT INTO security (Ticker, SecName, SecType, ExchCode) VALUES ('TST', 'Test ETF', 'ETF', 'XNYS');
INSERT INTO etf (Ticker, Issuer, ExpenseRatio) VALUES ('TST', 'Test Issuer', 0.100);
INSERT INTO etf_holding (EtfTicker, StockTicker, Weight) VALUES ('TST', 'AAPL', 50.000), ('TST', 'MSFT', 50.000);
SELECT 'before' AS state,
       (SELECT COUNT(*) FROM etf         WHERE Ticker = 'TST')    AS etf_rows,
       (SELECT COUNT(*) FROM etf_holding WHERE EtfTicker = 'TST') AS holding_rows;
DELETE FROM security WHERE Ticker = 'TST';
SELECT 'after' AS state,
       (SELECT COUNT(*) FROM etf         WHERE Ticker = 'TST')    AS etf_rows,
       (SELECT COUNT(*) FROM etf_holding WHERE EtfTicker = 'TST') AS holding_rows;

-- @@R05 expect=OK
-- CASCADE on the weak entity DIVIDEND: deleting a stock subclass row removes
-- its dividends. Uses a temporary stock 'TMPCO' with no prices or holdings.
INSERT INTO security (Ticker, SecName, SecType, ExchCode) VALUES ('TMPCO', 'Temp Co.', 'STOCK', 'XNYS');
INSERT INTO stock (Ticker, Sector, SharesOutstanding) VALUES ('TMPCO', 'Industrials', 1000000);
INSERT INTO dividend (Ticker, ExDate, PayDate, AmountPerShare)
VALUES ('TMPCO', '2026-09-01', '2026-09-15', 0.1000), ('TMPCO', '2026-12-01', '2026-12-15', 0.1000);
SELECT 'before' AS state, COUNT(*) AS dividend_rows FROM dividend WHERE Ticker = 'TMPCO';
DELETE FROM stock WHERE Ticker = 'TMPCO';
SELECT 'after' AS state, COUNT(*) AS dividend_rows FROM dividend WHERE Ticker = 'TMPCO';
