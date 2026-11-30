-- =====================================================================
-- CIS421 Assignment 3: Online Brokerage Database
-- File 06: least-privilege tests
--
-- Header format read by scripts/run_all.sh:
--     -- @@<ID> expect=<errno|OK> user=<demo|analyst|app|admin|root_tcp>
-- Each section logs in as that account (over TCP, as a client on the host
-- would) and runs inside START TRANSACTION ... ROLLBACK.
--
-- Error numbers used:
--   1044 access denied to database        1045 login refused
--   1142 command denied on a table        1143 command denied on a column
-- Results: results/security_tests.txt
-- =====================================================================
USE brokerage;

-- ---------------------------------------------------------------------
-- brk_demo: read-only, only what the live demo queries need
-- ---------------------------------------------------------------------

-- @@S01 expect=OK user=demo
-- Demo can read the portfolio value view (demo query Q3).
SELECT AcctNo, AcctType, PortfolioValue FROM v_portfolio_value ORDER BY AcctNo LIMIT 3;

-- @@S02 expect=OK user=demo
-- Demo can read exactly the objects the ETF look-through (Q7) and division
-- (Q8) queries use: account keys and types, holdings, sectors, ETF weights
-- and the two valuation views.
SELECT (SELECT COUNT(AcctNo) FROM account)        AS accounts,
       (SELECT COUNT(*) FROM position)            AS positions,
       (SELECT COUNT(*) FROM stock)               AS stocks,
       (SELECT COUNT(*) FROM etf_holding)         AS etf_holdings,
       (SELECT COUNT(*) FROM v_position_value)    AS position_values,
       (SELECT COUNT(*) FROM v_portfolio_value)   AS portfolio_values;

-- @@S03 expect=OK user=demo
-- Column-level privilege: demo may read customer names only.
SELECT CustID, FirstName, LastName FROM customer ORDER BY CustID LIMIT 3;

-- @@S04 expect=1143 user=demo
-- Personal data stays hidden: e-mail is not among demo's granted columns.
SELECT CustID, Email FROM customer;

-- @@S05 expect=1142 user=demo
-- SELECT * would include DOB and address, so it is refused as a whole.
-- MySQL reports this as a table-level denial (1142), because demo holds
-- column privileges on customer, not a table privilege.
SELECT * FROM customer;

-- @@S06 expect=1142 user=demo
-- Order history is not needed by the demo queries.
SELECT COUNT(*) FROM trade_order;

-- @@S07 expect=1142 user=demo
-- v_customer_age exposes date-of-birth information, so it is not granted.
SELECT * FROM v_customer_age;

-- @@S08 expect=1142 user=demo
-- Raw price history is not granted. The valuation views read it with the
-- definer's rights (SQL SECURITY DEFINER), so demo never needs it directly.
SELECT COUNT(*) FROM daily_price;

-- @@S09 expect=1143 user=demo
-- Account balances stay hidden: demo holds column privileges on account
-- (AcctNo, CustID, AcctType) only.
SELECT AcctNo, CashBalance FROM account;

-- @@S10 expect=1142 user=demo
-- Demo cannot change data.
UPDATE position SET Qty = Qty * 2 WHERE Ticker = 'MSFT';

-- @@S11 expect=1142 user=demo
-- Demo cannot delete data.
DELETE FROM position WHERE AcctNo = 1001;

-- @@S12 expect=1142 user=demo
-- Demo cannot insert data.
INSERT INTO watchlist (CustID, Ticker, AddedAt) VALUES (1, 'KO', '2026-11-20 12:00:00');

-- @@S13 expect=1142 user=demo
-- Demo cannot create objects.
CREATE VIEW v_demo_test AS SELECT AcctNo FROM account;

/* ===== brk_analyst: read-only on every table and view ===== */

-- @@S14 expect=OK user=analyst
-- Analyst can read the views, including the one with Age.
SELECT CustID, FirstName, Age FROM v_customer_age ORDER BY CustID LIMIT 3;

-- @@S15 expect=OK user=analyst
-- Analyst can read order and execution history.
SELECT OrderStatus, COUNT(*) AS orders FROM trade_order GROUP BY OrderStatus ORDER BY OrderStatus;

-- @@S16 expect=1142 user=analyst
-- Analyst cannot insert.
INSERT INTO watchlist (CustID, Ticker, AddedAt) VALUES (1, 'KO', '2026-11-20 12:00:00');

-- @@S17 expect=1142 user=analyst
-- Analyst cannot update.
UPDATE account SET CashBalance = 0 WHERE AcctNo = 1001;

/* ===== brk_app: the application; DML only where the business needs it ===== */

-- @@S18 expect=OK user=app
-- App can enter a new order (rolled back).
INSERT INTO trade_order (AcctNo, Ticker, ExchCode, Side, OrderType, Qty, LimitPrice, PlacedAt, OrderStatus)
VALUES (1001, 'KO', 'XNYS', 'BUY', 'LIMIT', 5, 69.00, '2026-11-20 15:59:00', 'OPEN');
SELECT ROW_COUNT() AS rows_inserted;

-- @@S19 expect=OK user=app
-- App can add to a watchlist and remove from it.
INSERT INTO watchlist (CustID, Ticker, AddedAt) VALUES (1, 'KO', '2026-11-20 12:00:00');
DELETE FROM watchlist WHERE CustID = 1 AND Ticker = 'KO';
SELECT ROW_COUNT() AS rows_deleted;

-- @@S20 expect=OK user=app
-- App can change an order's status (cancel order 4) and record a fill.
UPDATE trade_order SET OrderStatus = 'CANCELLED' WHERE OrderID = 4;
INSERT INTO fill (OrderID, FillNo, FillQty, FillPrice, FilledAt)
VALUES (22, 3, 5, 191.20, '2026-11-20 15:00:00');
SELECT OrderID, OrderStatus FROM trade_order WHERE OrderID = 4;

-- @@S21 expect=OK user=app
-- App can remove a position that was sold down to zero (Qty must stay > 0).
DELETE FROM position WHERE AcctNo = 1009 AND Ticker = 'TSLA';
SELECT ROW_COUNT() AS rows_deleted;

-- @@S22 expect=1142 user=app
-- Order history cannot be deleted by the application.
DELETE FROM trade_order WHERE OrderID = 11;

-- @@S23 expect=1142 user=app
-- Executions cannot be deleted by the application.
DELETE FROM fill WHERE OrderID = 1;

-- @@S24 expect=1142 user=app
-- Executions cannot be altered by the application (immutable audit trail).
UPDATE fill SET FillPrice = 1.00 WHERE OrderID = 1 AND FillNo = 1;

-- @@S25 expect=1142 user=app
-- Market data comes from the price feed, not from the application.
UPDATE daily_price SET ClosePrice = 999.99 WHERE Ticker = 'AAPL' AND TradeDate = '2026-11-20';

-- @@S26 expect=1142 user=app
-- Customers cannot be deleted by the application.
DELETE FROM customer WHERE CustID = 10;

-- @@S27 expect=1142 user=app
-- No DDL: the application cannot drop tables.
DROP TABLE watchlist;

-- @@S28 expect=1142 user=app
-- No DDL: the application cannot create tables.
CREATE TABLE app_scratch (id INT PRIMARY KEY);

-- @@S29 expect=1142 user=app
-- The application cannot pass its privileges on.
GRANT SELECT ON brokerage.trade_order TO 'brk_demo'@'%';

/* ===== brk_admin: schema owner, limited to the brokerage database ===== */

-- @@S30 expect=OK user=admin
-- Admin can run DDL in brokerage. DDL commits implicitly, so the scratch
-- table is dropped in the same section.
CREATE TABLE admin_scratch (id INT PRIMARY KEY);
DROP TABLE admin_scratch;
SELECT COUNT(*) AS scratch_tables_left
FROM information_schema.TABLES
WHERE TABLE_SCHEMA = 'brokerage' AND TABLE_NAME = 'admin_scratch';

-- @@S31 expect=1142 user=admin
-- Admin has no GRANT OPTION, so cannot hand out privileges.
GRANT SELECT ON brokerage.customer TO 'brk_demo'@'%';

-- @@S32 expect=1142 user=admin
-- Admin has no rights outside brokerage, e.g. on the account table mysql.user.
SELECT user, host FROM mysql.user;

-- @@S33 expect=1044 user=admin
-- Admin cannot create other databases.
CREATE DATABASE admin_side_db;

/* ===== root: no network login ===== */

-- @@S34 expect=1045 user=root_tcp
-- root with the correct password over TCP is refused: the only root account
-- is 'root'@'localhost' (socket inside the container).
SELECT CURRENT_USER();
