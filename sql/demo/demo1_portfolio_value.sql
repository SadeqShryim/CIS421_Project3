-- Live demo 1 of 3 (Q03). Run as brk_demo (SELECT-only account).
-- What is each account worth today? (VIEW for the derived attribute PortfolioValue)
-- Expected output: identical to results/Q03.txt in the repository.
USE brokerage;
SET @as_of = '2026-11-20';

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
