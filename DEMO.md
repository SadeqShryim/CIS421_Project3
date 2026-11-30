# Live Demo Guide

This guide is for any group member, including someone who has never used Docker. It covers setting up the
database, checking that everything works, running the three demo queries (from a terminal or from MySQL
Workbench), and a one-page cheat sheet for questions about trading terms.

Plan on 20 minutes for the one-time setup. Do it the day before the presentation, not in class.

---

## 1. One-time setup

### 1.1 Install the tools

| Tool | Why | Where |
|---|---|---|
| Docker Desktop | Runs MySQL 8.4 in a container, so nothing else needs installing | docker.com, "Docker Desktop" |
| Git for Windows | Gives you Git and **Git Bash**, the terminal used below (macOS/Linux: use Terminal) | git-scm.com |
| MySQL Workbench 8.0 (optional) | Graphical client, nicer for showing results to the class | dev.mysql.com, "MySQL Workbench" |

Docker Desktop on Windows asks to enable WSL 2 during installation. Accept, restart if asked, then open
Docker Desktop and wait until the bottom-left corner says **Engine running**. Docker Desktop must be running
whenever you use the database.

### 1.2 Get the project

Open **Git Bash** (Start menu, "Git Bash") and run:

```bash
cd ~/Desktop
git clone https://github.com/SadeqShryim/cis421-brokerage-db.git
cd cis421-brokerage-db
git config core.hooksPath .githooks
```

The repository is private: ask Sadeq to add you as a collaborator first, then accept the e-mail
invitation. The last line enables the safety check that stops anyone from committing passwords.

### 1.3 Create your passwords file

```bash
bash scripts/init_env.sh
```

This writes a file called `.env` with random passwords for your copy of the database. It never leaves your
machine and is never committed. To print just the demo password later:

```bash
grep DEMO_PASSWORD .env | cut -d= -f2
```

Copy only that string (letters and digits, no `DEMO_PASSWORD=` in front). Five wrong passwords lock the
demo account for a day; `bash scripts/reset_db.sh` undoes that.

### 1.4 Build and test everything

```bash
bash scripts/run_all.sh
```

The first run downloads MySQL (about 250 MB) and takes a few minutes; later runs take about one minute.
It deletes any old copy of the database, builds a fresh one, loads the data, runs all 15 queries and all
tests, and compares the results with the expected ones. The last line must be:

```
ALL CHECKS PASSED
```

If it is not, see Troubleshooting (section 5).

---

## 2. Right before presenting

Queries 14 and 15 change the data (a stock split and order cancellations). Before class (not during the
talk: it takes about a minute), make sure Docker Desktop shows "Engine running", open Git Bash and run:

```bash
cd ~/Desktop/cis421-brokerage-db
bash scripts/reset_db.sh
```

It rebuilds the database, rehearses the three demo queries as the demo account, and ends with
`LOAD_ONLY=1: database rebuilt and loaded`. If you see `ok (matches Q03)`, `Q07` and `Q08` above that
line, the live demo will show exactly what the report shows.

---

## 3. Running the demo queries

The demo uses the account **brk_demo**, which can only read the tables the three queries need. It cannot
change anything and cannot see customer e-mails or birth dates. Never demo as root (root cannot log in from
outside the container anyway).

The three queries are in `sql/demo/`:

| File | Query in report | What it shows |
|---|---|---|
| `demo1_portfolio_value.sql` | Q3 | A VIEW computing the derived attribute PortfolioValue (cash + quantity x latest close) |
| `demo2_etf_lookthrough.sql` | Q7 | Real exposure to NVIDIA including shares held inside ETFs (UNION ALL + aggregation) |
| `demo3_division.sql` | Q8 | Accounts holding every Technology stock (relational division with double NOT EXISTS) |

### Option A: terminal (fastest)

From the project folder, in **Git Bash**:

```bash
winpty docker compose exec db mysql -h 127.0.0.1 -u brk_demo -p brokerage
```

or in **PowerShell** / Windows Terminal (no `winpty`):

```powershell
docker compose exec db mysql -h 127.0.0.1 -u brk_demo -p brokerage
```

(`winpty` is needed only in the Git Bash window; without it Docker reports "the input device is not a TTY".)
Paste the demo password when it asks (nothing appears while you paste; that is normal; in Git Bash paste
with Shift+Insert or right-click). At the `mysql>` prompt, run each file:

```sql
source /sql/demo/demo1_portfolio_value.sql
source /sql/demo/demo2_etf_lookthrough.sql
source /sql/demo/demo3_division.sql
```

Type `exit` to leave.

### Option B: MySQL Workbench (nicer on a projector)

1. Open Workbench and click the **+** next to "MySQL Connections".
2. Fill in:
   - Connection Name: `CIS421 demo`
   - Hostname: `127.0.0.1`
   - Port: `3306` (or the `MYSQL_PORT` value in your `.env` if you changed it)
   - Username: `brk_demo`
   - Default Schema: `brokerage`
   - Password: click **Store in Vault...** and paste `DEMO_PASSWORD`
3. Click **Test Connection**. If Workbench warns about an "incompatible/nonstandard server version", click
   **Continue Anyway**; MySQL 8.4 works fine with Workbench 8.0.
4. Open the connection, then **File > Open SQL Script...** and pick `sql/demo/demo1_portfolio_value.sql`.
5. Click the lightning-bolt icon (Execute all). The result grid appears at the bottom.
6. Repeat for the other two files. Use **View > Zoom** or Ctrl + mouse wheel so the class can read it.

### What the audience should see

| Demo | Headline result | Talking point |
|---|---|---|
| 1 (Q3) | 15 accounts; largest is 1006 (Elena Kowalski) at 115,756.05; closed account 1013 is 0.00 | PortfolioValue is never stored; the view recomputes it from the latest price, so it can never be stale. The LEFT JOIN keeps accounts with no holdings. |
| 2 (Q7) | 11 accounts; 1006 has about 41,265 of NVDA exposure; 1010 gets 613.43 of its exposure through the XLK ETF | Without look-through, an investor who holds only ETFs appears to own no NVIDIA at all. Uses the M:N relationship ETF HOLDS STOCK with its Weight attribute. |
| 3 (Q8) | Exactly 2 accounts: 1002 and 1006 | "No Technology stock exists that this account does not hold." Account 1003 misses NVDA and 1007 misses MSFT, so they are excluded. |

Full expected output: `results/Q03.txt`, `results/Q07.txt`, `results/Q08.txt`.

---

## 4. If someone asks to see more

- Any other query: open `sql/04_queries.sql`; each query has its English question above it. Read-only
  queries can be run as `brk_analyst` (password `ANALYST_PASSWORD` in `.env`), which may read every table.
- Show that a constraint works: `results/constraint_tests.txt` lists every rejected statement with its error.
- Show the least-privilege setup: as brk_demo, run `DELETE FROM position;` and it fails with error 1142
  (command denied).
- The diagrams are in `diagrams/` (`er_chen.png`, `relational_schema.png`).

---

## 5. Troubleshooting

| Symptom | Fix |
|---|---|
| `Cannot connect to the Docker daemon` / `failed to connect to the docker API` | Start Docker Desktop and wait for "Engine running". |
| `port is already allocated` or Bind for 127.0.0.1:3306 failed | Another MySQL is installed on your machine. Edit `.env`, set `MYSQL_PORT=3307`, rerun `bash scripts/run_all.sh`, and use port 3307 in Workbench. |
| `$'\r': command not found` | Git converted line endings. Run `git config --global core.autocrlf false`, delete the folder, clone again. |
| Workbench: `Access denied for user 'brk_demo'` | Copy the password again from `.env` (no spaces). If you re-ran `init_env.sh --force`, run `bash scripts/reset_db.sh` so the database uses the new passwords. |
| `Access denied` even with the right password, or `Account is blocked` | Five wrong passwords lock the account for a day (a security feature). Run `bash scripts/reset_db.sh` to recreate it. |
| Workbench: `Authentication plugin 'caching_sha2_password' cannot be loaded` | Update Workbench to 8.0 or later. |
| Demo output differs from the report | You ran queries 14/15 since the last reset. Run `bash scripts/reset_db.sh`. |
| Everything is broken | `docker compose down -v` then `bash scripts/run_all.sh` starts from scratch. |

---

## 6. Cheat sheet: trading terms for Q&A

**Market order.** Buy or sell immediately at the best available price. No price is specified, which is why
`LimitPrice` is NULL for market orders (a CHECK constraint enforces this).

**Limit order.** Buy at or below, or sell at or above, a stated price. It may wait ("rest") until the market
reaches that price, so it can stay open for days.

**Stop order.** Becomes a market order once the price reaches the stop (trigger) price; usually a sell stop
below the current price to limit losses. In our schema the stop price is stored in `LimitPrice`.

**Fill / partial fill.** A fill is one execution of an order. A large order may be filled in pieces at
different prices; if only part executes, it is partially filled. FILL is a weak entity of TRADE_ORDER
(partial key FillNo), and a trigger stops fills from exceeding the order quantity.

**Stale order.** An open limit order that has waited too long (we use 7 days). Query 15 cancels them.

**Position.** How many shares of a security an account holds and their average cost per share.
Unrealized P/L = quantity x (latest price - average cost): profit or loss on paper, not yet sold.

**ETF (exchange-traded fund).** A fund that holds a basket of stocks and trades like a single stock. SPY
tracks the S&P 500; QQQ tracks the Nasdaq-100; XLK holds technology stocks. Weight = percent of the fund
in one stock. "Look-through" counts the stocks inside the ETFs you own.

**Option.** A contract giving the right to buy (call) or sell (put) 100 shares of a stock at the strike
price until the expiration date. In the money: exercising would be worth something now (call: stock above
strike; put: stock below strike). We store options but do not price them.

**Stock split (2-for-1).** The company doubles the number of shares and halves the price; the value of a
holding does not change. Query 14 doubles quantities and halves cost and prices in one transaction.

**Dividend, ex-date, pay date.** A cash payment per share. You must own the stock before the ex-date to get
it; it is paid on the pay date. DIVIDEND is a weak entity of STOCK (partial key ExDate).

**Account types.** Cash account: trades only with deposited money; trades settle in one business day (T+1).
Margin account: may borrow from the broker up to a limit at an interest rate. IRA: tax-advantaged
retirement account, Roth (taxed now, tax-free later) or Traditional (tax-deferred), with a yearly
contribution limit.

**Exchange / MIC.** Where trades execute. MIC codes: XNYS (New York Stock Exchange), XNAS (Nasdaq), XCBO
(Cboe Options). An order can execute on an exchange other than where the stock is listed, which is why
EXCHANGE is a separate participant in the ternary TRADE_ORDER.

**Fractional shares.** Buying less than one share (for example 2.5 shares of AAPL); quantities are
DECIMAL, not INTEGER.

### Database questions you may get

- *Why is TRADE_ORDER a ternary relationship drawn as a box around a diamond?* It relates an account, a
  security and an exchange, and it must own the weak entity FILL; only an entity type can own a weak entity,
  so the relationship is converted into an (associative) entity with its own key OrderID.
- *Why is ACCOUNT specialized "disjoint, total"?* Every account is exactly one of CASH, MARGIN, IRA. The
  composite foreign key (AcctNo, AcctType) makes MySQL reject a subclass row of the wrong type.
- *Why are derived attributes views?* Storing PortfolioValue would go stale every time a price changes.
- *Why RESTRICT on orders, fills and prices?* Financial history must never disappear because a parent row
  was deleted. CASCADE is used only for phones, subclass rows, dividends and watchlists.
- *Why triggers?* "Fills cannot exceed the order quantity" involves several rows; a CHECK constraint can only
  look at one row.
- *How is division done in SQL?* There is no DIVIDE operator, so "accounts that hold all Technology stocks"
  becomes "accounts for which no Technology stock exists that they do not hold": two nested NOT EXISTS.
