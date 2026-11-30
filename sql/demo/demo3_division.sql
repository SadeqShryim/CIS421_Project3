-- Live demo 3 of 3 (Q08). Run as brk_demo (SELECT-only account).
-- Accounts holding every Technology stock (DIVISION with double NOT EXISTS)
-- Expected output: identical to results/Q08.txt in the repository.
USE brokerage;
SET @as_of = '2026-11-20';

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
