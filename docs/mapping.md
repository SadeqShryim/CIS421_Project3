# ER-to-Relational Mapping

The EER schema (see `diagrams/er_chen`) is mapped to relations with the textbook ER- and EER-to-relational mapping algorithm (Elmasri/Navathe): Step 1 regular entity types, Step 2 weak entity types, Step 3 binary 1:1 relationships, Step 4 binary 1:N relationships, Step 5 binary M:N relationships, Step 6 multivalued attributes, Step 7 n-ary relationships, and Step 8 specialization (options 8A to 8D). The resulting tables are created by `sql/01_schema.sql`.

Table names are lower_snake_case versions of the ER names (CUSTOMER becomes `customer`). MySQL table names are case sensitive on Linux, so the lowercase names are used throughout this document.

## 1. Attribute names that differ from the ER diagram

| ER construct | Column(s) | Reason |
|---|---|---|
| CUSTOMER.Name (composite) | `FirstName`, `LastName` | Only the simple components of a composite attribute are stored (Step 1). |
| CUSTOMER.Address (composite) | `Street`, `City`, `State`, `Zip` | Same rule. |
| CUSTOMER.Phone (multivalued) | `customer_phone.Phone` | Step 6. |
| REFERS (recursive, referrer role) | `customer.ReferredBy` | Column named after the role it plays. |
| ACCOUNT.Status | `AcctStatus` | STATUS is a MySQL keyword; prefixed to avoid it (D-03). |
| EXCHANGE.Name | `ExchName` | NAME is a MySQL keyword; textbook naming style (D-03). |
| SECURITY.Name | `SecName` | Same. |
| Defining attribute of the SECURITY specialization | `SecType` | Implements the attribute-defined specialization. |
| DAILY_PRICE.Open, High, Low, Close | `OpenPrice`, `HighPrice`, `LowPrice`, `ClosePrice` | OPEN and CLOSE are MySQL keywords (D-03). |
| TRADE_ORDER.Status | `OrderStatus` | STATUS is a MySQL keyword. |
| UNDERLYING (option side) | `option_contract.UnderlyingTicker` | Column named after the role of the referenced stock. |
| HOLDS participants | `etf_holding.EtfTicker`, `etf_holding.StockTicker` | Both participants are keyed by a ticker, so each FK is named after its role. |

## 2. Mapping of every ER construct

### Step 1: regular (strong) entity types

| Construct | Resulting table | Primary key | Notes |
|---|---|---|---|
| CUSTOMER | `customer` (CustID, FirstName, LastName, Street, City, State, Zip, Email, DOB, JoinDate) | CustID | Composite Name and Address flattened to simple components. Email is a candidate key (`UNIQUE`). Derived Age is not stored (see "Composite and derived attributes" below). |
| ACCOUNT (superclass) | `account` (AcctNo, OpenDate, CashBalance, AcctStatus, AcctType) | AcctNo | AcctType is the defining attribute of the specialization (Step 8). Derived PortfolioValue is not stored. |
| EXCHANGE | `exchange` (ExchCode, ExchName, Country, TimeZone) | ExchCode | ExchName is a candidate key (`UNIQUE`). |
| SECURITY (superclass) | `security` (Ticker, SecName, SecType) | Ticker | SecType is the defining attribute of the specialization (Step 8). |

The subclass entity types (CASH, MARGIN, IRA, STOCK, ETF, OPTION_CONTRACT) are mapped in Step 8.

### Step 2: weak entity types

For each weak entity type, a relation is created that includes the primary key of the owner as a foreign key; the primary key is the owner key plus the partial key. This also maps the identifying relationship, so no separate table is needed for it.

| Construct | Owner / identifying relationship | Resulting table | Primary key | ON DELETE of owner FK |
|---|---|---|---|---|
| DAILY_PRICE (partial key TradeDate) | SECURITY / PRICE_OF | `daily_price` (Ticker, TradeDate, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume) | (Ticker, TradeDate) | RESTRICT: price history is financial history (D-08). |
| FILL (partial key FillNo) | TRADE_ORDER / ORDER_FILL | `fill` (OrderID, FillNo, FillQty, FillPrice, FilledAt) | (OrderID, FillNo) | RESTRICT: executions are an audit record (D-08). |
| DIVIDEND (partial key ExDate) | STOCK / PAYS | `dividend` (Ticker, ExDate, PayDate, AmountPerShare) | (Ticker, ExDate) | CASCADE: the usual weak-entity rule; a dividend has no meaning without its stock. |

The owner of FILL is TRADE_ORDER, which is a reified ternary relationship and therefore can act as an owner (D-14). The owner of DIVIDEND is the subclass STOCK, so `dividend.Ticker` references `stock`, not `security`.

### Step 3: binary 1:1 relationship types

The design has no binary 1:1 relationship types. The superclass/subclass (IS-A) links behave like 1:1 relationships but are mapped by Step 8.

### Step 4: binary 1:N relationship types

The foreign-key approach is used for every 1:N relationship: the primary key of the 1-side becomes a foreign key in the N-side relation. Total participation of the N-side becomes `NOT NULL`.

| Relationship | Cardinality and participation | Foreign key added | ON DELETE | Justification |
|---|---|---|---|---|
| OWNS (CUSTOMER 1 : N ACCOUNT) | Total for ACCOUNT, partial for CUSTOMER | `account.CustID` NOT NULL, references `customer(CustID)` | RESTRICT | An account and its history must not disappear because its owner is deleted. |
| REFERS (CUSTOMER 1 : N CUSTOMER, recursive, roles referrer and referred) | Partial on both sides | `customer.ReferredBy` NULL allowed, references `customer(CustID)` | SET NULL | The referred customer stays a customer if the referrer is removed; only the link is lost. |
| LISTED_ON (EXCHANGE 1 : N SECURITY) | Total for SECURITY | `security.ExchCode` NOT NULL, references `exchange(ExchCode)` | RESTRICT | An exchange that still lists securities cannot be removed. |
| UNDERLYING (STOCK 1 : N OPTION_CONTRACT) | Total for OPTION_CONTRACT | `option_contract.UnderlyingTicker` NOT NULL, references `stock(Ticker)` | RESTRICT | An option cannot outlive its underlying stock. Referencing `stock` (not `security`) guarantees the underlying is a stock. |

The identifying relationships PRICE_OF, ORDER_FILL and PAYS are also 1:N; they were mapped in Step 2.

### Step 5: binary M:N relationship types

Each M:N relationship becomes its own relation. Its primary key is the combination of the participants' primary keys, each of which is a foreign key. Relationship attributes become columns.

| Relationship | Resulting table | Primary key | Foreign keys and ON DELETE |
|---|---|---|---|
| POSITION (ACCOUNT M : N SECURITY), attributes Qty, AvgCost | `position` (AcctNo, Ticker, Qty, AvgCost) | (AcctNo, Ticker) | `AcctNo` references `account`, RESTRICT; `Ticker` references `security`, RESTRICT. Holdings are financial records. |
| WATCHLIST (CUSTOMER M : N SECURITY), attribute AddedAt | `watchlist` (CustID, Ticker, AddedAt) | (CustID, Ticker) | `CustID` references `customer`, CASCADE; `Ticker` references `security`, CASCADE. A watchlist entry is not financial and has no meaning without both participants. |
| HOLDS (ETF M : N STOCK), attribute Weight | `etf_holding` (EtfTicker, StockTicker, Weight) | (EtfTicker, StockTicker) | `EtfTicker` references `etf`, CASCADE (the composition belongs to the ETF); `StockTicker` references `stock`, RESTRICT (a stock cannot silently disappear from an ETF's composition, D-08). |

The derived attributes MarketValue and UnrealizedPL of POSITION are not stored (see "Composite and derived attributes" below).

### Step 6: multivalued attributes

| Attribute | Resulting table | Primary key | Foreign key and ON DELETE |
|---|---|---|---|
| CUSTOMER.Phone | `customer_phone` (CustID, Phone) | (CustID, Phone) | `CustID` references `customer`, CASCADE. The phone numbers are values of the customer's attribute, so they are removed with the customer. |

### Step 7: n-ary relationship types

| Relationship | Resulting table | Primary key | Foreign keys and ON DELETE |
|---|---|---|---|
| TRADE_ORDER (ternary among ACCOUNT, SECURITY, EXCHANGE, cardinality M:N:P, partial participation for all three), attributes OrderID, Side, OrderType, Qty, LimitPrice, PlacedAt, Status | `trade_order` (OrderID, AcctNo, Ticker, ExchCode, Side, OrderType, Qty, LimitPrice, PlacedAt, OrderStatus) | OrderID | `AcctNo` references `account`, `Ticker` references `security`, `ExchCode` references `exchange`, all NOT NULL and RESTRICT. Orders are financial history. |

Step 7 normally takes the combination of the participants' keys as the primary key. That combination does not identify an order here, because one account can place several orders for the same security on the same exchange, so the relationship has its own key OrderID (D-09). Because it has its own key, the relationship is reified as an associative entity that owns the weak entity FILL (D-14).

### Step 8: specialization

Both specializations are disjoint and total and are attribute-defined (AcctType for ACCOUNT, SecType for SECURITY). Both use **option 8A** (multiple relations, superclass and subclasses): one relation for the superclass with its attributes, and one relation per subclass with the superclass key as both primary key and foreign key.

| Specialization | Superclass table | Subclass tables (subclass-specific columns) |
|---|---|---|
| ACCOUNT on AcctType {CASH, MARGIN, IRA} (d, total) | `account` | `cash_account` (AcctNo, AcctType, SettlementDays); `margin_account` (AcctNo, AcctType, MarginLimit, InterestRate); `ira_account` (AcctNo, AcctType, IRAType, ContributionLimit) |
| SECURITY on SecType {STOCK, ETF, OPTION} (d, total) | `security` | `stock` (Ticker, SecType, Sector, SharesOutstanding); `etf` (Ticker, SecType, Issuer, ExpenseRatio); `option_contract` (Ticker, SecType, OptType, Strike, Expiration, UnderlyingTicker) |

Each subclass table repeats the defining attribute as a stored generated constant (for example `AcctType GENERATED ALWAYS AS ('CASH') STORED`) and its foreign key references the pair (AcctNo, AcctType) or (Ticker, SecType), which is declared `UNIQUE` in the superclass. A subclass row can therefore attach only to a superclass row of the matching type, which enforces disjointness declaratively (D-02). The subclass foreign keys use ON DELETE CASCADE, because a subclass row is part of the same real-world entity as its superclass row. ON UPDATE is RESTRICT on these keys because MySQL does not allow a cascading update into a generated column.

Why not the other options:

- **8B** (subclass relations only) is allowed for a total, disjoint specialization, but other relations must reference any account or any security (`position`, `trade_order`, `daily_price`, `watchlist`), which requires a single superclass relation to reference.
- **8C** (single relation with one type attribute) would put every subclass attribute in one table, where most columns would be NULL and could not be declared NOT NULL. It would also prevent `option_contract.UnderlyingTicker` and `etf_holding` from referencing stocks only.
- **8D** (single relation with several Boolean type flags) is intended for overlapping specializations; both specializations here are disjoint.

### 2.9 Composite and derived attributes

Composite attributes (Name, Address) are stored as their simple components only (Step 1). The composite attribute itself is not stored; it can be rebuilt in a query, for example `CONCAT(FirstName, ' ', LastName)`.

Derived attributes are never stored, so they cannot become inconsistent with the data they are derived from. Each is defined as a view in `sql/01_schema.sql`:

| Derived attribute | Entity / relationship | View | Derivation |
|---|---|---|---|
| Age | CUSTOMER | `v_customer_age` | Whole years from DOB to the as-of date. |
| MarketValue | POSITION | `v_position_value` | Qty x latest close (x 100 for option contracts, D-07). |
| UnrealizedPL | POSITION | `v_position_value` | Qty x (latest close minus AvgCost) (x 100 for options). |
| PortfolioValue | ACCOUNT | `v_portfolio_value` | CashBalance plus the sum of MarketValue over the account's positions. |

Two helper views support these: `v_as_of` (the as-of date, defined as the latest TradeDate loaded, because MySQL views cannot read the user variable `@as_of`, D-06) and `v_latest_price` (each security's latest close).

## 3. Foreign keys and referential actions

All 23 foreign keys in the schema. ON UPDATE is CASCADE everywhere except the six subclass foreign keys (RESTRICT, see Step 8).

| # | Table.column(s) | References | ON DELETE | Construct |
|---|---|---|---|---|
| 1 | `customer.ReferredBy` | `customer(CustID)` | SET NULL | REFERS (Step 4) |
| 2 | `customer_phone.CustID` | `customer(CustID)` | CASCADE | Phone (Step 6) |
| 3 | `account.CustID` | `customer(CustID)` | RESTRICT | OWNS (Step 4) |
| 4 | `cash_account.(AcctNo, AcctType)` | `account(AcctNo, AcctType)` | CASCADE | IS-A (Step 8A) |
| 5 | `margin_account.(AcctNo, AcctType)` | `account(AcctNo, AcctType)` | CASCADE | IS-A (Step 8A) |
| 6 | `ira_account.(AcctNo, AcctType)` | `account(AcctNo, AcctType)` | CASCADE | IS-A (Step 8A) |
| 7 | `security.ExchCode` | `exchange(ExchCode)` | RESTRICT | LISTED_ON (Step 4) |
| 8 | `stock.(Ticker, SecType)` | `security(Ticker, SecType)` | CASCADE | IS-A (Step 8A) |
| 9 | `etf.(Ticker, SecType)` | `security(Ticker, SecType)` | CASCADE | IS-A (Step 8A) |
| 10 | `option_contract.(Ticker, SecType)` | `security(Ticker, SecType)` | CASCADE | IS-A (Step 8A) |
| 11 | `option_contract.UnderlyingTicker` | `stock(Ticker)` | RESTRICT | UNDERLYING (Step 4) |
| 12 | `etf_holding.EtfTicker` | `etf(Ticker)` | CASCADE | HOLDS (Step 5) |
| 13 | `etf_holding.StockTicker` | `stock(Ticker)` | RESTRICT | HOLDS (Step 5) |
| 14 | `daily_price.Ticker` | `security(Ticker)` | RESTRICT | PRICE_OF, weak entity (Step 2) |
| 15 | `position.AcctNo` | `account(AcctNo)` | RESTRICT | POSITION (Step 5) |
| 16 | `position.Ticker` | `security(Ticker)` | RESTRICT | POSITION (Step 5) |
| 17 | `trade_order.AcctNo` | `account(AcctNo)` | RESTRICT | TRADE_ORDER (Step 7) |
| 18 | `trade_order.Ticker` | `security(Ticker)` | RESTRICT | TRADE_ORDER (Step 7) |
| 19 | `trade_order.ExchCode` | `exchange(ExchCode)` | RESTRICT | TRADE_ORDER (Step 7) |
| 20 | `fill.OrderID` | `trade_order(OrderID)` | RESTRICT | ORDER_FILL, weak entity (Step 2) |
| 21 | `dividend.Ticker` | `stock(Ticker)` | CASCADE | PAYS, weak entity (Step 2) |
| 22 | `watchlist.CustID` | `customer(CustID)` | CASCADE | WATCHLIST (Step 5) |
| 23 | `watchlist.Ticker` | `security(Ticker)` | CASCADE | WATCHLIST (Step 5) |

## 4. Final relational schema

Primary key attributes are underlined. Each foreign key is listed below its relation.

customer(<u>CustID</u>, FirstName, LastName, Street, City, State, Zip, Email, DOB, JoinDate, ReferredBy)
- ReferredBy: F.K. referencing customer(CustID)
- Email: candidate key (UNIQUE)

customer_phone(<u>CustID</u>, <u>Phone</u>)
- CustID: F.K. referencing customer(CustID)

account(<u>AcctNo</u>, CustID, OpenDate, CashBalance, AcctStatus, AcctType)
- CustID: F.K. referencing customer(CustID)

cash_account(<u>AcctNo</u>, AcctType, SettlementDays)
- (AcctNo, AcctType): F.K. referencing account(AcctNo, AcctType); AcctType is always 'CASH'

margin_account(<u>AcctNo</u>, AcctType, MarginLimit, InterestRate)
- (AcctNo, AcctType): F.K. referencing account(AcctNo, AcctType); AcctType is always 'MARGIN'

ira_account(<u>AcctNo</u>, AcctType, IRAType, ContributionLimit)
- (AcctNo, AcctType): F.K. referencing account(AcctNo, AcctType); AcctType is always 'IRA'

exchange(<u>ExchCode</u>, ExchName, Country, TimeZone)
- ExchName: candidate key (UNIQUE)

security(<u>Ticker</u>, SecName, SecType, ExchCode)
- ExchCode: F.K. referencing exchange(ExchCode)

stock(<u>Ticker</u>, SecType, Sector, SharesOutstanding)
- (Ticker, SecType): F.K. referencing security(Ticker, SecType); SecType is always 'STOCK'

etf(<u>Ticker</u>, SecType, Issuer, ExpenseRatio)
- (Ticker, SecType): F.K. referencing security(Ticker, SecType); SecType is always 'ETF'

option_contract(<u>Ticker</u>, SecType, OptType, Strike, Expiration, UnderlyingTicker)
- (Ticker, SecType): F.K. referencing security(Ticker, SecType); SecType is always 'OPTION'
- UnderlyingTicker: F.K. referencing stock(Ticker)
- (UnderlyingTicker, OptType, Strike, Expiration): candidate key (UNIQUE)

etf_holding(<u>EtfTicker</u>, <u>StockTicker</u>, Weight)
- EtfTicker: F.K. referencing etf(Ticker)
- StockTicker: F.K. referencing stock(Ticker)

daily_price(<u>Ticker</u>, <u>TradeDate</u>, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume)
- Ticker: F.K. referencing security(Ticker)

position(<u>AcctNo</u>, <u>Ticker</u>, Qty, AvgCost)
- AcctNo: F.K. referencing account(AcctNo)
- Ticker: F.K. referencing security(Ticker)

trade_order(<u>OrderID</u>, AcctNo, Ticker, ExchCode, Side, OrderType, Qty, LimitPrice, PlacedAt, OrderStatus)
- AcctNo: F.K. referencing account(AcctNo)
- Ticker: F.K. referencing security(Ticker)
- ExchCode: F.K. referencing exchange(ExchCode)

fill(<u>OrderID</u>, <u>FillNo</u>, FillQty, FillPrice, FilledAt)
- OrderID: F.K. referencing trade_order(OrderID)

dividend(<u>Ticker</u>, <u>ExDate</u>, PayDate, AmountPerShare)
- Ticker: F.K. referencing stock(Ticker)

watchlist(<u>CustID</u>, <u>Ticker</u>, AddedAt)
- CustID: F.K. referencing customer(CustID)
- Ticker: F.K. referencing security(Ticker)

Views (derived attributes, not stored): v_as_of(AsOfDate), v_latest_price(Ticker, PriceDate, ClosePrice), v_customer_age(CustID, FirstName, LastName, DOB, Age), v_position_value(AcctNo, Ticker, SecType, Qty, AvgCost, LastClose, Multiplier, CostBasis, MarketValue, UnrealizedPL), v_portfolio_value(AcctNo, CustID, AcctType, CashBalance, HoldingsValue, PortfolioValue).

## 5. Constraints not expressible declaratively in MySQL

1. **Total participation in a specialization.** "Every account appears in exactly one subclass table" (and the same for securities) would need a constraint checked at the end of a transaction. MySQL has no deferred constraints, and a trigger on `account` cannot see a subclass row that is inserted afterwards. Disjointness is enforced declaratively (Step 8); totality is maintained by inserting the superclass row and its subclass row together in the load procedure and is checked by a verification query (an account with no subclass row must not exist) in `sql/05_constraint_tests.sql` (D-02).
2. **Total filled quantity of an order does not exceed the order quantity, and a fill is not earlier than its order.** These rules span several rows and two tables, which a CHECK constraint cannot express. They are enforced by the triggers `trg_fill_before_insert` and `trg_fill_before_update`, which raise SQLSTATE 45000 (MySQL error 1644) (D-10).
3. **The weights of one ETF's holdings sum to at most 100.** A CHECK constraint sees one row at a time, so it can only bound each weight (greater than 0, at most 100). The sum rule is verified with a query that must return no rows: `SELECT EtfTicker FROM etf_holding GROUP BY EtfTicker HAVING SUM(Weight) > 100`.
4. **Derived attributes.** Age, MarketValue, UnrealizedPL and PortfolioValue are computed by views (see "Composite and derived attributes") instead of being stored and kept up to date.
5. **Other cross-table rules not enforced.** An account's OpenDate is not checked against its owner's JoinDate, and an option position's quantity is not required to be a whole number of contracts. Neither is declared (each would need a trigger); both are verified by queries in `sql/05_constraint_tests.sql` (V08 and V09) that must return no rows.
