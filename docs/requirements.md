# Application Background and Database Requirements

## 1. Application background

The application is an online, commission-free retail brokerage similar to Robinhood. Customers sign up through a mobile app, open one or more brokerage accounts, deposit cash, and buy and sell stocks, exchange-traded funds (ETFs) and listed equity options. The brokerage routes each order to an exchange, records every execution (fill) it receives back, and updates the customer's holdings. Customers also follow securities on a watchlist and receive dividends on the stocks they hold.

A database is needed because this information is shared, interrelated and has to stay consistent. The same trade affects the order book, the execution history, the account's holdings and the account's value. Regulators and customers expect a complete history of orders and executions that cannot be silently deleted, and many questions the business asks every day ("What is this account worth today?", "Which orders are only partly filled?", "How much NVIDIA does a customer really own once ETF holdings are counted?") require joining several kinds of data. A relational database with declared keys, foreign keys and constraints keeps these facts consistent and lets the questions be answered with SQL.

## 2. Informal requirements

The brokerage keeps track of the following information.

**Customers.** Each customer has a unique customer number (CustID), a name made up of a first name and a last name, a mailing address made up of street, city, state and ZIP code, an email address, a date of birth and the date the customer joined. No two customers may share an email address. A customer may have several phone numbers, and the brokerage records all of them. The customer's age is not stored; it is derived from the date of birth. A customer must have been at least 18 years old on the date of joining. Customers can refer other customers to the platform: a customer may refer many other customers, and each customer was referred by at most one existing customer. In the referral relationship one customer plays the role of referrer and the other the role of referred customer.

**Accounts.** Each account has a unique account number (AcctNo), an opening date, a cash balance, a status (active, frozen or closed) and an account type. Every account is owned by exactly one customer; a customer may own several accounts, and a customer who has only signed up may own none yet. The cash balance can never be negative. Every account is of exactly one of three types, so the specialization of ACCOUNT on the account type is disjoint and total:

- A *cash account* records its settlement period in business days (between 0 and 3, normally 1).
- A *margin account* records its margin limit (not negative) and its annual interest rate in percent (between 0 and 25).
- An *IRA* (individual retirement account) records whether it is a Roth or a Traditional IRA and its annual contribution limit (a positive amount).

The value of an account (its portfolio value: cash plus the current market value of everything it holds) is derived and is not stored.

**Exchanges.** Each exchange is identified by its four-letter market identifier code (ExchCode, for example XNAS). The brokerage also records the exchange's name, which is unique, its country and its time zone.

**Securities.** Each security is identified by its ticker symbol, which consists of uppercase letters, digits and dots. The brokerage also records the security's name and its security type. Every security is listed on exactly one exchange; an exchange lists many securities. Every security is exactly one of three kinds, so the specialization of SECURITY on the security type is disjoint and total:

- A *stock* records its sector and its number of shares outstanding (a positive number).
- An *ETF* records its issuer and its annual expense ratio in percent (at least 0 and below 5).
- An *option contract* records whether it is a call or a put, its strike price (positive) and its expiration date. Every option contract has exactly one underlying security, which must be a stock; a stock may be the underlying of many option contracts. No two option contracts may have the same underlying stock, option type, strike and expiration. One contract covers 100 shares of the underlying stock.

An ETF holds many stocks and a stock may be held by many ETFs. For each holding the brokerage records the weight of that stock in the ETF, as a percentage greater than 0 and at most 100.

**Daily prices.** For each security the brokerage keeps one price record per trading day: the opening, high, low and closing prices and the trading volume. A daily price has no identity of its own; it is identified by the security it belongs to together with the trading date, so DAILY_PRICE is a weak entity type whose owner is SECURITY and whose partial key is TradeDate. Every price record belongs to exactly one security. Prices must be positive, the low may not exceed the opening or closing price, the high may not be below either of them, and trading dates fall on weekdays only.

**Positions.** An account may hold many securities and a security may be held in many accounts. For each holding (a position) the brokerage records the quantity held and the average cost per share. Quantities may be fractional, because the platform sells fractional shares, but must be positive, because the platform does not allow short selling. For an option position the quantity is a number of contracts and the average cost is per underlying share. The market value of a position and its unrealized profit or loss are derived from the latest closing price and are not stored.

**Orders.** A customer places orders through an account. Each order involves one account, one security and one exchange to which the order is routed, so TRADE_ORDER is a ternary relationship among ACCOUNT, SECURITY and EXCHANGE. An account may place many orders for many securities on many exchanges. Because one account can place several orders for the same security on the same exchange, each order also receives a unique order number (OrderID). The brokerage records the side (buy or sell), the order type (market, limit or stop), the quantity (positive), the limit price, the date and time the order was placed and the order status (open, partially filled, filled or cancelled). A market order has no limit price. A limit order must have a positive limit price; for a stop order the same attribute holds the stop (trigger) price, which must also be positive. The routing exchange does not have to be the exchange the security is listed on.

**Fills.** An order may be executed in several pieces. Each execution (a fill) is numbered within its order (FillNo 1, 2, 3, ...), and the brokerage records the quantity filled, the execution price and the execution date and time. A fill is identified by its order together with its fill number, so FILL is a weak entity type whose owner is TRADE_ORDER and whose partial key is FillNo. Every fill belongs to exactly one order; an order may have no fills (still open, or cancelled before execution), one fill, or several (a partial fill followed by more fills). Fill quantity and price must be positive. The total quantity filled for an order may never exceed the order quantity, and a fill cannot be dated before the order was placed.

**Dividends.** For each stock the brokerage records the dividends it declares: the ex-dividend date, the payment date and the amount per share. A dividend is identified by its stock together with its ex-dividend date, so DIVIDEND is a weak entity type whose owner is STOCK and whose partial key is ExDate. The amount must be positive and the payment date cannot be earlier than the ex-dividend date.

**Watchlists.** A customer may watch many securities and a security may be watched by many customers. For each watched security the brokerage records when it was added to the customer's watchlist.

## 3. Business rules enforced by the database

The schema in `sql/01_schema.sql` enforces the following rules, so invalid data is rejected when it is inserted or updated.

1. Key and uniqueness rules: every primary key above; customer email is unique; exchange name is unique; option terms (underlying, type, strike, expiration) are unique.
2. Format rules (CHECK): state is two uppercase letters, ZIP code is five digits, phone numbers have the form 313-555-0101, email contains an @ and a dot, exchange codes are four uppercase letters, tickers use only uppercase letters, digits and dots.
3. A customer is at least 18 years old on the join date (CHECK).
4. Domain rules (CHECK): account status, account type, IRA type, security type, option type, order side, order type and order status take only the listed values; cash balance, margin limit, quantities, prices, strike, shares outstanding, dividend amount and ETF weight are within the ranges stated above.
5. A market order has no limit price; limit and stop orders have a positive one (CHECK).
6. Daily prices are internally consistent (low at or below open and close, high at or above them) and fall on weekdays (CHECK).
7. An account can appear only in the subclass table that matches its account type, and likewise for securities (composite foreign key on the type attribute, see `docs/DECISIONS.md` D-02).
8. The total filled quantity of an order cannot exceed the order quantity, and a fill cannot be earlier than its order (triggers `trg_fill_before_insert` and `trg_fill_before_update`).
9. Financial history cannot be deleted while it is referenced: a customer with accounts, an account with orders or positions, a security with prices, orders or positions, and an order with fills cannot be deleted (ON DELETE RESTRICT). Phone numbers, subclass rows, dividends and watchlist entries are removed together with their owner (ON DELETE CASCADE). Deleting a referrer leaves the referred customers in place with no referrer (ON DELETE SET NULL).

## 4. Scope

The database stores what a brokerage needs to record orders, executions, holdings and reference data. It does not calculate margin requirements or borrowing, does not price options, and does not receive live market data. All prices, ETF weights and share counts in the sample data are illustrative and are not real market values. All customers are fictional. Every derived value is computed as of a fixed date, 2026-11-20 (the last trading day loaded), so query results are the same on any day the queries are run.
