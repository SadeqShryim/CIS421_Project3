-- =====================================================================
-- CIS421 Assignment 3: Online Brokerage Database
-- File 01: schema (DDL)
--
-- Target: MySQL 8.4 LTS, InnoDB, utf8mb4.
-- Re-runnable: drops and recreates the database.
--
-- Naming: tables are lower_snake_case; columns use the attribute names
-- from the ER diagram (CamelCase). No MySQL reserved words are used.
--
-- Referential actions (ON DELETE):
--   RESTRICT : financial history (orders, fills, prices, positions) and
--              every owner -> owned link between strong entities.
--   CASCADE  : multivalued attribute (customer_phone), subclass rows of a
--              specialization, the weak entity DIVIDEND, and the
--              non-financial M:N relationships WATCHLIST and ETF HOLDS
--              (ETF side only).
--   SET NULL : the optional recursive REFERS relationship.
-- See docs/mapping.md and docs/DECISIONS.md for the reasoning.
-- =====================================================================

DROP DATABASE IF EXISTS brokerage;
CREATE DATABASE brokerage
  DEFAULT CHARACTER SET utf8mb4
  DEFAULT COLLATE utf8mb4_0900_ai_ci;
USE brokerage;

-- ---------------------------------------------------------------------
-- CUSTOMER  (strong entity)
--   Composite Name -> FirstName, LastName
--   Composite Address -> Street, City, State, Zip
--   Recursive 1:M REFERS -> ReferredBy (FK to the referrer)
-- ---------------------------------------------------------------------
CREATE TABLE customer (
  CustID      INT          NOT NULL,
  FirstName   VARCHAR(50)  NOT NULL,
  LastName    VARCHAR(50)  NOT NULL,
  Street      VARCHAR(100) NOT NULL,
  City        VARCHAR(50)  NOT NULL,
  State       CHAR(2)      NOT NULL,
  Zip         CHAR(5)      NOT NULL,
  Email       VARCHAR(100) NOT NULL,
  DOB         DATE         NOT NULL,
  JoinDate    DATE         NOT NULL,
  ReferredBy  INT          NULL,
  CONSTRAINT pk_customer PRIMARY KEY (CustID),
  CONSTRAINT uq_customer_email UNIQUE (Email),
  CONSTRAINT fk_customer_referrer FOREIGN KEY (ReferredBy)
    REFERENCES customer (CustID)
    ON DELETE SET NULL ON UPDATE CASCADE,
  CONSTRAINT ck_customer_id      CHECK (CustID > 0),
  CONSTRAINT ck_customer_state   CHECK (REGEXP_LIKE(State, '^[A-Z]{2}$', 'c')),
  CONSTRAINT ck_customer_zip     CHECK (REGEXP_LIKE(Zip, '^[0-9]{5}$')),
  CONSTRAINT ck_customer_email   CHECK (Email LIKE '_%@_%._%'),
  -- Brokerage accounts require the customer to be an adult when joining.
  CONSTRAINT ck_customer_adult   CHECK (JoinDate >= DOB + INTERVAL 18 YEAR)
) ENGINE = InnoDB;

-- Multivalued attribute Phone -> its own relation (key = owner key + value).
CREATE TABLE customer_phone (
  CustID  INT         NOT NULL,
  Phone   VARCHAR(12) NOT NULL,
  CONSTRAINT pk_customer_phone PRIMARY KEY (CustID, Phone),
  CONSTRAINT fk_phone_customer FOREIGN KEY (CustID)
    REFERENCES customer (CustID)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT ck_phone_format CHECK (REGEXP_LIKE(Phone, '^[0-9]{3}-[0-9]{3}-[0-9]{4}$'))
) ENGINE = InnoDB;

-- ---------------------------------------------------------------------
-- ACCOUNT  (strong entity, superclass)
--   CUSTOMER OWNS ACCOUNT 1:M, total participation of ACCOUNT -> CustID NOT NULL
--   Disjoint, total specialization on defining attribute AcctType.
--   UNIQUE (AcctNo, AcctType) lets each subclass reference the pair, so a
--   subclass row can only attach to an account of the matching type.
-- ---------------------------------------------------------------------
CREATE TABLE account (
  AcctNo       INT            NOT NULL,
  CustID       INT            NOT NULL,
  OpenDate     DATE           NOT NULL,
  CashBalance  DECIMAL(14,2)  NOT NULL DEFAULT 0.00,
  AcctStatus   VARCHAR(10)    NOT NULL DEFAULT 'ACTIVE',
  AcctType     VARCHAR(6)     NOT NULL,
  CONSTRAINT pk_account PRIMARY KEY (AcctNo),
  CONSTRAINT uq_account_type UNIQUE (AcctNo, AcctType),
  CONSTRAINT fk_account_owner FOREIGN KEY (CustID)
    REFERENCES customer (CustID)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT ck_account_no      CHECK (AcctNo > 0),
  CONSTRAINT ck_account_cash    CHECK (CashBalance >= 0),
  CONSTRAINT ck_account_status  CHECK (AcctStatus IN ('ACTIVE', 'FROZEN', 'CLOSED')),
  CONSTRAINT ck_account_type    CHECK (AcctType IN ('CASH', 'MARGIN', 'IRA'))
) ENGINE = InnoDB;

-- Subclass relations (Elmasri option 8A: one relation per subclass, PK = FK).
-- AcctType is a stored generated constant, so the composite FK enforces the
-- disjointness constraint declaratively.
CREATE TABLE cash_account (
  AcctNo          INT        NOT NULL,
  AcctType        VARCHAR(6) GENERATED ALWAYS AS ('CASH') STORED,
  SettlementDays  TINYINT    NOT NULL DEFAULT 1,
  CONSTRAINT pk_cash_account PRIMARY KEY (AcctNo),
  CONSTRAINT fk_cash_isa_account FOREIGN KEY (AcctNo, AcctType)
    REFERENCES account (AcctNo, AcctType)
    ON DELETE CASCADE ON UPDATE RESTRICT,
  CONSTRAINT ck_cash_settlement CHECK (SettlementDays BETWEEN 0 AND 3)
) ENGINE = InnoDB;

CREATE TABLE margin_account (
  AcctNo        INT            NOT NULL,
  AcctType      VARCHAR(6)     GENERATED ALWAYS AS ('MARGIN') STORED,
  MarginLimit   DECIMAL(14,2)  NOT NULL,
  InterestRate  DECIMAL(5,3)   NOT NULL,   -- annual rate, percent
  CONSTRAINT pk_margin_account PRIMARY KEY (AcctNo),
  CONSTRAINT fk_margin_isa_account FOREIGN KEY (AcctNo, AcctType)
    REFERENCES account (AcctNo, AcctType)
    ON DELETE CASCADE ON UPDATE RESTRICT,
  CONSTRAINT ck_margin_limit CHECK (MarginLimit >= 0),
  CONSTRAINT ck_margin_rate  CHECK (InterestRate >= 0 AND InterestRate <= 25)
) ENGINE = InnoDB;

CREATE TABLE ira_account (
  AcctNo             INT            NOT NULL,
  AcctType           VARCHAR(6)     GENERATED ALWAYS AS ('IRA') STORED,
  IRAType            VARCHAR(11)    NOT NULL,
  ContributionLimit  DECIMAL(10,2)  NOT NULL,  -- annual, USD
  CONSTRAINT pk_ira_account PRIMARY KEY (AcctNo),
  CONSTRAINT fk_ira_isa_account FOREIGN KEY (AcctNo, AcctType)
    REFERENCES account (AcctNo, AcctType)
    ON DELETE CASCADE ON UPDATE RESTRICT,
  CONSTRAINT ck_ira_type  CHECK (IRAType IN ('ROTH', 'TRADITIONAL')),
  CONSTRAINT ck_ira_limit CHECK (ContributionLimit > 0)
) ENGINE = InnoDB;

-- ---------------------------------------------------------------------
-- EXCHANGE  (strong entity). ExchCode is the ISO 10383 MIC.
-- ---------------------------------------------------------------------
CREATE TABLE exchange (
  ExchCode  CHAR(4)      NOT NULL,
  ExchName  VARCHAR(60)  NOT NULL,
  Country   VARCHAR(40)  NOT NULL,
  TimeZone  VARCHAR(40)  NOT NULL,   -- IANA zone name
  CONSTRAINT pk_exchange PRIMARY KEY (ExchCode),
  CONSTRAINT uq_exchange_name UNIQUE (ExchName),
  CONSTRAINT ck_exchange_code CHECK (REGEXP_LIKE(ExchCode, '^[A-Z]{4}$', 'c'))
) ENGINE = InnoDB;

-- ---------------------------------------------------------------------
-- SECURITY  (strong entity, superclass)
--   LISTED_ON EXCHANGE M:1, total participation of SECURITY -> NOT NULL FK
--   Disjoint, total specialization on SecType: STOCK, ETF, OPTION.
-- ---------------------------------------------------------------------
CREATE TABLE security (
  Ticker    VARCHAR(21)  NOT NULL,
  SecName   VARCHAR(100) NOT NULL,
  SecType   VARCHAR(6)   NOT NULL,
  ExchCode  CHAR(4)      NOT NULL,
  CONSTRAINT pk_security PRIMARY KEY (Ticker),
  CONSTRAINT uq_security_type UNIQUE (Ticker, SecType),
  CONSTRAINT fk_security_listed_on FOREIGN KEY (ExchCode)
    REFERENCES exchange (ExchCode)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT ck_security_ticker CHECK (REGEXP_LIKE(Ticker, '^[A-Z0-9.]+$', 'c')),
  CONSTRAINT ck_security_type   CHECK (SecType IN ('STOCK', 'ETF', 'OPTION'))
) ENGINE = InnoDB;

CREATE TABLE stock (
  Ticker             VARCHAR(21)      NOT NULL,
  SecType            VARCHAR(6)       GENERATED ALWAYS AS ('STOCK') STORED,
  Sector             VARCHAR(30)      NOT NULL,
  SharesOutstanding  BIGINT UNSIGNED  NOT NULL,
  CONSTRAINT pk_stock PRIMARY KEY (Ticker),
  CONSTRAINT fk_stock_isa_security FOREIGN KEY (Ticker, SecType)
    REFERENCES security (Ticker, SecType)
    ON DELETE CASCADE ON UPDATE RESTRICT,
  CONSTRAINT ck_stock_shares CHECK (SharesOutstanding > 0)
) ENGINE = InnoDB;

CREATE TABLE etf (
  Ticker        VARCHAR(21)   NOT NULL,
  SecType       VARCHAR(6)    GENERATED ALWAYS AS ('ETF') STORED,
  Issuer        VARCHAR(60)   NOT NULL,
  ExpenseRatio  DECIMAL(5,3)  NOT NULL,   -- percent per year, e.g. 0.200 = 0.20%
  CONSTRAINT pk_etf PRIMARY KEY (Ticker),
  CONSTRAINT fk_etf_isa_security FOREIGN KEY (Ticker, SecType)
    REFERENCES security (Ticker, SecType)
    ON DELETE CASCADE ON UPDATE RESTRICT,
  CONSTRAINT ck_etf_expense CHECK (ExpenseRatio >= 0 AND ExpenseRatio < 5)
) ENGINE = InnoDB;

-- OPTION_CONTRACT UNDERLYING STOCK (M:1, total for the option) -> NOT NULL FK.
-- One contract covers 100 shares of the underlying (standard US equity option).
CREATE TABLE option_contract (
  Ticker            VARCHAR(21)    NOT NULL,
  SecType           VARCHAR(6)     GENERATED ALWAYS AS ('OPTION') STORED,
  OptType           VARCHAR(4)     NOT NULL,
  Strike            DECIMAL(10,2)  NOT NULL,
  Expiration        DATE           NOT NULL,
  UnderlyingTicker  VARCHAR(21)    NOT NULL,
  CONSTRAINT pk_option_contract PRIMARY KEY (Ticker),
  CONSTRAINT uq_option_terms UNIQUE (UnderlyingTicker, OptType, Strike, Expiration),
  CONSTRAINT fk_option_isa_security FOREIGN KEY (Ticker, SecType)
    REFERENCES security (Ticker, SecType)
    ON DELETE CASCADE ON UPDATE RESTRICT,
  CONSTRAINT fk_option_underlying FOREIGN KEY (UnderlyingTicker)
    REFERENCES stock (Ticker)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT ck_option_type   CHECK (OptType IN ('CALL', 'PUT')),
  CONSTRAINT ck_option_strike CHECK (Strike > 0)
) ENGINE = InnoDB;

-- ETF HOLDS STOCK (M:N, attribute Weight = percent of ETF assets).
CREATE TABLE etf_holding (
  EtfTicker    VARCHAR(21)   NOT NULL,
  StockTicker  VARCHAR(21)   NOT NULL,
  Weight       DECIMAL(6,3)  NOT NULL,
  CONSTRAINT pk_etf_holding PRIMARY KEY (EtfTicker, StockTicker),
  CONSTRAINT fk_holding_etf FOREIGN KEY (EtfTicker)
    REFERENCES etf (Ticker)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT fk_holding_stock FOREIGN KEY (StockTicker)
    REFERENCES stock (Ticker)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT ck_holding_weight CHECK (Weight > 0 AND Weight <= 100)
) ENGINE = InnoDB;

-- ---------------------------------------------------------------------
-- DAILY_PRICE  (weak entity of SECURITY, partial key TradeDate)
-- Price history is financial history, so deleting a security is blocked.
-- ---------------------------------------------------------------------
CREATE TABLE daily_price (
  Ticker      VARCHAR(21)      NOT NULL,
  TradeDate   DATE             NOT NULL,
  OpenPrice   DECIMAL(12,2)    NOT NULL,
  HighPrice   DECIMAL(12,2)    NOT NULL,
  LowPrice    DECIMAL(12,2)    NOT NULL,
  ClosePrice  DECIMAL(12,2)    NOT NULL,
  Volume      BIGINT UNSIGNED  NOT NULL,
  CONSTRAINT pk_daily_price PRIMARY KEY (Ticker, TradeDate),
  CONSTRAINT fk_price_security FOREIGN KEY (Ticker)
    REFERENCES security (Ticker)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT ck_price_positive CHECK (LowPrice > 0),
  CONSTRAINT ck_price_low      CHECK (LowPrice <= LEAST(OpenPrice, ClosePrice)),
  CONSTRAINT ck_price_high     CHECK (HighPrice >= GREATEST(OpenPrice, ClosePrice)),
  CONSTRAINT ck_price_weekday  CHECK (DAYOFWEEK(TradeDate) BETWEEN 2 AND 6)
) ENGINE = InnoDB;

-- ---------------------------------------------------------------------
-- POSITION  (M:N relationship ACCOUNT - SECURITY; attributes Qty, AvgCost)
-- Qty allows fractional shares. No short positions (Qty > 0).
-- AvgCost is per share (per underlying share for options).
-- ---------------------------------------------------------------------
CREATE TABLE position (
  AcctNo   INT            NOT NULL,
  Ticker   VARCHAR(21)    NOT NULL,
  Qty      DECIMAL(14,4)  NOT NULL,
  AvgCost  DECIMAL(12,4)  NOT NULL,
  CONSTRAINT pk_position PRIMARY KEY (AcctNo, Ticker),
  CONSTRAINT fk_position_account FOREIGN KEY (AcctNo)
    REFERENCES account (AcctNo)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT fk_position_security FOREIGN KEY (Ticker)
    REFERENCES security (Ticker)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT ck_position_qty  CHECK (Qty > 0),
  CONSTRAINT ck_position_cost CHECK (AvgCost >= 0)
) ENGINE = InnoDB;

-- ---------------------------------------------------------------------
-- TRADE_ORDER  (ternary relationship ACCOUNT - SECURITY - EXCHANGE,
-- given its own key OrderID because one account may place many orders
-- for the same security on the same exchange).
--   LimitPrice: NULL for MARKET; the limit price for LIMIT; the stop
--   (trigger) price for STOP.
-- ---------------------------------------------------------------------
CREATE TABLE trade_order (
  OrderID      INT            NOT NULL AUTO_INCREMENT,
  AcctNo       INT            NOT NULL,
  Ticker       VARCHAR(21)    NOT NULL,
  ExchCode     CHAR(4)        NOT NULL,
  Side         VARCHAR(4)     NOT NULL,
  OrderType    VARCHAR(6)     NOT NULL,
  Qty          DECIMAL(14,4)  NOT NULL,
  LimitPrice   DECIMAL(12,2)  NULL,
  PlacedAt     DATETIME       NOT NULL,
  OrderStatus  VARCHAR(9)     NOT NULL DEFAULT 'OPEN',
  CONSTRAINT pk_trade_order PRIMARY KEY (OrderID),
  CONSTRAINT fk_order_account FOREIGN KEY (AcctNo)
    REFERENCES account (AcctNo)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT fk_order_security FOREIGN KEY (Ticker)
    REFERENCES security (Ticker)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT fk_order_exchange FOREIGN KEY (ExchCode)
    REFERENCES exchange (ExchCode)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT ck_order_side   CHECK (Side IN ('BUY', 'SELL')),
  CONSTRAINT ck_order_type   CHECK (OrderType IN ('MARKET', 'LIMIT', 'STOP')),
  CONSTRAINT ck_order_qty    CHECK (Qty > 0),
  CONSTRAINT ck_order_status CHECK (OrderStatus IN ('OPEN', 'PARTIAL', 'FILLED', 'CANCELLED')),
  CONSTRAINT ck_order_price  CHECK (
       (OrderType = 'MARKET' AND LimitPrice IS NULL)
    OR (OrderType IN ('LIMIT', 'STOP') AND LimitPrice IS NOT NULL AND LimitPrice > 0))
) ENGINE = InnoDB;

CREATE INDEX ix_order_account_time ON trade_order (AcctNo, PlacedAt);
CREATE INDEX ix_order_status_type  ON trade_order (OrderStatus, OrderType, PlacedAt);

-- ---------------------------------------------------------------------
-- FILL  (weak entity of TRADE_ORDER, partial key FillNo)
-- Executions are an audit record, so deleting an order with fills is blocked.
-- ---------------------------------------------------------------------
CREATE TABLE fill (
  OrderID    INT            NOT NULL,
  FillNo     SMALLINT       NOT NULL,
  FillQty    DECIMAL(14,4)  NOT NULL,
  FillPrice  DECIMAL(12,2)  NOT NULL,
  FilledAt   DATETIME       NOT NULL,
  CONSTRAINT pk_fill PRIMARY KEY (OrderID, FillNo),
  CONSTRAINT fk_fill_order FOREIGN KEY (OrderID)
    REFERENCES trade_order (OrderID)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT ck_fill_no    CHECK (FillNo >= 1),
  CONSTRAINT ck_fill_qty   CHECK (FillQty > 0),
  CONSTRAINT ck_fill_price CHECK (FillPrice > 0)
) ENGINE = InnoDB;

-- ---------------------------------------------------------------------
-- DIVIDEND  (weak entity of STOCK, partial key ExDate)
-- ---------------------------------------------------------------------
CREATE TABLE dividend (
  Ticker          VARCHAR(21)   NOT NULL,
  ExDate          DATE          NOT NULL,
  PayDate         DATE          NOT NULL,
  AmountPerShare  DECIMAL(8,4)  NOT NULL,
  CONSTRAINT pk_dividend PRIMARY KEY (Ticker, ExDate),
  CONSTRAINT fk_dividend_stock FOREIGN KEY (Ticker)
    REFERENCES stock (Ticker)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT ck_dividend_amount CHECK (AmountPerShare > 0),
  CONSTRAINT ck_dividend_dates  CHECK (PayDate >= ExDate)
) ENGINE = InnoDB;

-- ---------------------------------------------------------------------
-- WATCHLIST  (M:N relationship CUSTOMER - SECURITY, attribute AddedAt)
-- ---------------------------------------------------------------------
CREATE TABLE watchlist (
  CustID   INT          NOT NULL,
  Ticker   VARCHAR(21)  NOT NULL,
  AddedAt  DATETIME     NOT NULL,
  CONSTRAINT pk_watchlist PRIMARY KEY (CustID, Ticker),
  CONSTRAINT fk_watch_customer FOREIGN KEY (CustID)
    REFERENCES customer (CustID)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT fk_watch_security FOREIGN KEY (Ticker)
    REFERENCES security (Ticker)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE = InnoDB;

-- =====================================================================
-- Triggers: rules that span rows or tables, which CHECK cannot express.
-- =====================================================================
DELIMITER //

-- A fill may not push the executed total above the order quantity, and an
-- execution cannot happen before the order was placed.
CREATE TRIGGER trg_fill_before_insert
BEFORE INSERT ON fill
FOR EACH ROW
BEGIN
  DECLARE v_order_qty DECIMAL(14,4);
  DECLARE v_placed    DATETIME;
  DECLARE v_filled    DECIMAL(14,4);

  SELECT Qty, PlacedAt INTO v_order_qty, v_placed
    FROM trade_order WHERE OrderID = NEW.OrderID;

  SELECT COALESCE(SUM(FillQty), 0) INTO v_filled
    FROM fill WHERE OrderID = NEW.OrderID;

  IF v_order_qty IS NOT NULL AND v_filled + NEW.FillQty > v_order_qty THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'Fill rejected: total filled quantity would exceed order quantity';
  END IF;

  IF v_placed IS NOT NULL AND NEW.FilledAt < v_placed THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'Fill rejected: FilledAt is earlier than the order PlacedAt';
  END IF;
END //

-- Same rule when a fill is corrected.
CREATE TRIGGER trg_fill_before_update
BEFORE UPDATE ON fill
FOR EACH ROW
BEGIN
  DECLARE v_order_qty DECIMAL(14,4);
  DECLARE v_filled    DECIMAL(14,4);

  SELECT Qty INTO v_order_qty FROM trade_order WHERE OrderID = NEW.OrderID;

  SELECT COALESCE(SUM(FillQty), 0) INTO v_filled
    FROM fill
   WHERE OrderID = NEW.OrderID
     AND NOT (OrderID = OLD.OrderID AND FillNo = OLD.FillNo);

  IF v_filled + NEW.FillQty > v_order_qty THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'Fill rejected: total filled quantity would exceed order quantity';
  END IF;
END //

DELIMITER ;

-- =====================================================================
-- Derived attributes (never stored): Age, MarketValue, UnrealizedPL,
-- PortfolioValue. MySQL views cannot read user variables such as @as_of,
-- so the as-of date is the latest trading day in DAILY_PRICE. The data
-- file loads prices through 2026-11-20, which equals @as_of.
-- =====================================================================

CREATE VIEW v_as_of AS
SELECT MAX(TradeDate) AS AsOfDate
FROM daily_price;

-- Latest close for every security (one row per ticker).
CREATE VIEW v_latest_price AS
SELECT dp.Ticker, dp.TradeDate AS PriceDate, dp.ClosePrice
FROM daily_price dp
WHERE dp.TradeDate = (SELECT MAX(d2.TradeDate)
                      FROM daily_price d2
                      WHERE d2.Ticker = dp.Ticker);

-- Age (derived from DOB).
CREATE VIEW v_customer_age AS
SELECT c.CustID, c.FirstName, c.LastName, c.DOB,
       TIMESTAMPDIFF(YEAR, c.DOB, a.AsOfDate) AS Age
FROM customer c
CROSS JOIN v_as_of a;

-- MarketValue and UnrealizedPL per position.
-- Options: one contract = 100 shares, so value = contracts x 100 x price.
CREATE VIEW v_position_value AS
SELECT p.AcctNo,
       p.Ticker,
       s.SecType,
       p.Qty,
       p.AvgCost,
       lp.ClosePrice                                                  AS LastClose,
       CASE WHEN s.SecType = 'OPTION' THEN 100 ELSE 1 END             AS Multiplier,
       ROUND(p.Qty * CASE WHEN s.SecType = 'OPTION' THEN 100 ELSE 1 END
                   * p.AvgCost, 2)                                    AS CostBasis,
       ROUND(p.Qty * CASE WHEN s.SecType = 'OPTION' THEN 100 ELSE 1 END
                   * lp.ClosePrice, 2)                                AS MarketValue,
       ROUND(p.Qty * CASE WHEN s.SecType = 'OPTION' THEN 100 ELSE 1 END
                   * (lp.ClosePrice - p.AvgCost), 2)                  AS UnrealizedPL
FROM position p
JOIN security s        ON s.Ticker = p.Ticker
JOIN v_latest_price lp ON lp.Ticker = p.Ticker;

-- PortfolioValue per account = cash + market value of all positions.
CREATE VIEW v_portfolio_value AS
SELECT a.AcctNo,
       a.CustID,
       a.AcctType,
       a.CashBalance,
       COALESCE(SUM(pv.MarketValue), 0)                  AS HoldingsValue,
       a.CashBalance + COALESCE(SUM(pv.MarketValue), 0)  AS PortfolioValue
FROM account a
LEFT JOIN v_position_value pv ON pv.AcctNo = a.AcctNo
GROUP BY a.AcctNo, a.CustID, a.AcctType, a.CashBalance;
