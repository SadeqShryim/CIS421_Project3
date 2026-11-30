-- Live demo 2 of 3 (Q07). Run as brk_demo (SELECT-only account).
-- Real exposure to NVDA once ETF holdings are looked through (UNION ALL + aggregation)
-- Expected output: identical to results/Q07.txt in the repository.
USE brokerage;
SET @as_of = '2026-11-20';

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
