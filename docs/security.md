# Security Design

## Threat model
The database holds customer identity data and account balances, so the main risks are disclosure of personal data and unauthorized changes to financial records. The design assumes a single developer machine running MySQL in Docker, and protects against other machines on the network, against an application account doing more than its job requires, and against secrets leaking through the git repository.

## Network exposure
`docker-compose.yml` publishes MySQL only on `127.0.0.1`, so no other machine can open a connection. The container is created with `MYSQL_ROOT_HOST=localhost`, so the only root account is `'root'@'localhost'`, which can log in only through the socket inside the container. `sql/02_security.sql` also drops `'root'@'%'` and any anonymous account if they exist. The four application accounts use the host part `'%'` because the Docker port forwarding makes every client on the host appear to come from the Docker bridge address; the 127.0.0.1 binding is what limits who can reach the server. `local_infile` is disabled.

## Secrets handling
Passwords live only in `.env`, which is listed in `.gitignore`. `scripts/init_env.sh` fills `.env` with random 24-character passwords; `.env.example` holds placeholders only. No password appears in any committed file: `02_security.sql` reads them from session variables and builds each `CREATE USER` statement with `PREPARE`, refusing to run if any password is missing or shorter than 12 characters. `scripts/run_all.sh` passes the values on standard input or through the container environment, never as command-line arguments. A pre-commit hook kept in the repository (`.githooks/pre-commit`, enabled with `git config core.hooksPath .githooks`) rejects any commit that adds `.env` and runs gitleaks over the staged changes, and `scripts/gitleaks.sh history` scans the whole history. The container environment also holds the four account passwords so the build script can test each account; anyone who can run `docker inspect` on this machine could read them, which is acceptable for a database that only listens on 127.0.0.1.

## Roles and accounts
Privileges are granted to roles; each login account receives one role as its default role.

| Account | Role | Purpose |
|---|---|---|
| brk_admin | role_admin | schema owner: DDL and DML on `brokerage` only, no GRANT OPTION |
| brk_app | role_app | the brokerage application |
| brk_analyst | role_analyst | read-only reporting |
| brk_demo | role_demo | the live classroom demo |

Privilege matrix (S = SELECT, I = INSERT, U = UPDATE, D = DELETE; "cols" = column-level):

| Table or view | admin | app | analyst | demo |
|---|---|---|---|---|
| customer | all + DDL | S I U | S | S (CustID, FirstName, LastName) |
| customer_phone | all + DDL | S I U D | S | none |
| account | all + DDL | S I U | S | S (AcctNo, CustID, AcctType) |
| cash_account, margin_account, ira_account | all + DDL | S I U | S | none |
| exchange, security, etf, option_contract, daily_price, dividend | all + DDL | S | S | none |
| stock, etf_holding | all + DDL | S | S | S |
| position | all + DDL | S I U D | S | S |
| trade_order | all + DDL | S I U | S | none |
| fill | all + DDL | S I | S | none |
| watchlist | all + DDL | S I U D | S | none |
| v_position_value, v_portfolio_value | all + DDL | S | S | S |
| v_as_of, v_latest_price | all + DDL | S | S | none |
| v_customer_age | all + DDL | S | S | none |

"all + DDL" means SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, DROP, INDEX, REFERENCES, CREATE VIEW, SHOW VIEW and TRIGGER on `brokerage.*`. The application may never delete orders, fills or customers, may not alter a fill once recorded, and cannot write market data (prices, listings, ETF compositions, dividends), which comes from a separate feed loaded by the schema owner. It may delete a position because a holding sold down to zero must be removed (`Qty > 0`); the trade itself stays in `trade_order` and `fill`.

## Views and column-level privileges for the demo
The demo account is granted exactly the objects that the three demo queries read. The two valuation views are defined with `SQL SECURITY DEFINER`, so the demo account can select from them without holding any privilege on the tables behind them (`security`, `daily_price`, `v_latest_price`); this is the use of a view as an authorization mechanism. Column-level privileges hide the rest: on `customer` only `CustID`, `FirstName` and `LastName` are granted, so e-mail, address and date of birth stay hidden, and on `account` only `AcctNo`, `CustID` and `AcctType`, so cash balances stay hidden. `v_customer_age` (which exposes age) is not granted. The demo account has no write privilege of any kind. `stock` and `position` are granted at table level because the division query uses the textbook form `NOT EXISTS (SELECT * ...)`, which needs every column.

## Account lockout
Each application account is created with `FAILED_LOGIN_ATTEMPTS 5 PASSWORD_LOCK_TIME 1`: five consecutive wrong passwords lock the account for one day. To unlock early, run `ALTER USER 'brk_demo'@'%' ACCOUNT UNLOCK;` as root inside the container, or rebuild with `bash scripts/reset_db.sh`.

## Evidence
`sql/06_security_tests.sql` logs in as each account over TCP and checks every claim above; results are in `results/security_tests.txt`.

| Claim | Tests |
|---|---|
| demo reads what the demo queries need | S01, S02, S03 |
| demo cannot read personal columns, balances or other tables | S04, S05, S06, S07, S08, S09 |
| demo cannot write or create objects | S10, S11, S12, S13 |
| analyst reads everything, writes nothing | S14, S15, S16, S17 |
| app performs its business writes | S18, S19, S20, S21 |
| app cannot delete or alter history, change prices, delete customers | S22, S23, S24, S25, S26 |
| app has no DDL and cannot grant | S27, S28, S29 |
| admin has DDL in brokerage only, cannot grant | S30, S31, S32, S33 |
| root cannot log in over the network | S34 |
