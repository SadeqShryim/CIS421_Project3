-- =====================================================================
-- CIS421 Assignment 3: Online Brokerage Database
-- File 02: security (roles and least-privilege accounts)
--
-- Run as root AFTER 01_schema.sql. Re-runnable (drops and recreates).
--
-- Passwords are never written in this file. The caller sets four session
-- variables first; scripts/run_all.sh does this on stdin from .env:
--     SET @admin_pw = '...'; SET @app_pw = '...';
--     SET @analyst_pw = '...'; SET @demo_pw = '...';
-- To run it by hand (e.g. in MySQL Workbench as root inside the
-- container), execute those four SET statements first.
--
-- Design: privileges are granted to ROLES; each login account receives
-- exactly one role as its default role.
--   role_admin    schema owner: DDL + DML on brokerage only, no GRANT OPTION
--   role_app      the brokerage application: reads everything it shows,
--                 writes only customer, account and trading tables, deletes
--                 only where the business allows it
--   role_analyst  read-only reporting on every table and view
--   role_demo     read-only, limited to what the live demo queries read
--
-- Host part '%': clients on the host machine reach MySQL through Docker's
-- port forwarding, so the server sees them coming from the Docker bridge
-- gateway address, not from localhost. Network exposure is limited at the
-- port binding instead: docker-compose.yml publishes 3306 on 127.0.0.1
-- only, so no other machine can connect. root exists only as
-- 'root'@'localhost' (socket inside the container), so root has no
-- network login at all.
-- =====================================================================

-- ---------------------------------------------------------------------
-- 0. Refuse to run without passwords (no defaults, no empty passwords).
-- ---------------------------------------------------------------------
-- SIGNAL cannot be prepared and IF is only allowed inside stored programs,
-- so the check runs in a temporary procedure that is dropped right after.
DROP PROCEDURE IF EXISTS brokerage.chk_security_inputs;
DELIMITER //
CREATE PROCEDURE brokerage.chk_security_inputs()
BEGIN
  IF COALESCE(CHAR_LENGTH(@admin_pw),   0) < 12
  OR COALESCE(CHAR_LENGTH(@app_pw),     0) < 12
  OR COALESCE(CHAR_LENGTH(@analyst_pw), 0) < 12
  OR COALESCE(CHAR_LENGTH(@demo_pw),    0) < 12 THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = '02_security.sql: set @admin_pw, @app_pw, @analyst_pw and @demo_pw (12+ characters) before running';
  END IF;
END //
DELIMITER ;
CALL brokerage.chk_security_inputs();
DROP PROCEDURE brokerage.chk_security_inputs;

-- ---------------------------------------------------------------------
-- 1. Remove any previous accounts and roles; no remote or anonymous root.
-- ---------------------------------------------------------------------
DROP USER IF EXISTS 'brk_admin'@'%', 'brk_app'@'%', 'brk_analyst'@'%', 'brk_demo'@'%';
DROP ROLE IF EXISTS 'role_admin', 'role_app', 'role_analyst', 'role_demo';
DROP USER IF EXISTS 'root'@'%', ''@'%', ''@'localhost';

CREATE ROLE 'role_admin', 'role_app', 'role_analyst', 'role_demo';

-- ---------------------------------------------------------------------
-- 2. role_admin: owns the brokerage schema. DDL and DML on brokerage.*
--    only. No GRANT OPTION, no global or mysql.* privileges.
-- ---------------------------------------------------------------------
GRANT SELECT, INSERT, UPDATE, DELETE,
      CREATE, ALTER, DROP, INDEX, REFERENCES,
      CREATE VIEW, SHOW VIEW, TRIGGER
   ON brokerage.* TO 'role_admin';

-- ---------------------------------------------------------------------
-- 3. role_app: the customer-facing brokerage application.
-- ---------------------------------------------------------------------
-- Reads: everything the app displays, including the derived-value views.
GRANT SELECT ON brokerage.customer          TO 'role_app';
GRANT SELECT ON brokerage.customer_phone    TO 'role_app';
GRANT SELECT ON brokerage.account           TO 'role_app';
GRANT SELECT ON brokerage.cash_account      TO 'role_app';
GRANT SELECT ON brokerage.margin_account    TO 'role_app';
GRANT SELECT ON brokerage.ira_account       TO 'role_app';
GRANT SELECT ON brokerage.exchange          TO 'role_app';
GRANT SELECT ON brokerage.security          TO 'role_app';
GRANT SELECT ON brokerage.stock             TO 'role_app';
GRANT SELECT ON brokerage.etf               TO 'role_app';
GRANT SELECT ON brokerage.option_contract   TO 'role_app';
GRANT SELECT ON brokerage.etf_holding       TO 'role_app';
GRANT SELECT ON brokerage.daily_price       TO 'role_app';
GRANT SELECT ON brokerage.dividend          TO 'role_app';
GRANT SELECT ON brokerage.position          TO 'role_app';
GRANT SELECT ON brokerage.trade_order       TO 'role_app';
GRANT SELECT ON brokerage.fill              TO 'role_app';
GRANT SELECT ON brokerage.watchlist         TO 'role_app';
GRANT SELECT ON brokerage.v_as_of           TO 'role_app';
GRANT SELECT ON brokerage.v_latest_price    TO 'role_app';
GRANT SELECT ON brokerage.v_customer_age    TO 'role_app';
GRANT SELECT ON brokerage.v_position_value  TO 'role_app';
GRANT SELECT ON brokerage.v_portfolio_value TO 'role_app';

-- Writes: customer onboarding and profile changes, account opening and
-- status changes, order entry and status changes, executions, holdings,
-- watchlists.
GRANT INSERT, UPDATE ON brokerage.customer       TO 'role_app';
GRANT INSERT, UPDATE ON brokerage.customer_phone TO 'role_app';
GRANT INSERT, UPDATE ON brokerage.account        TO 'role_app';
GRANT INSERT, UPDATE ON brokerage.cash_account   TO 'role_app';
GRANT INSERT, UPDATE ON brokerage.margin_account TO 'role_app';
GRANT INSERT, UPDATE ON brokerage.ira_account    TO 'role_app';
GRANT INSERT, UPDATE ON brokerage.trade_order    TO 'role_app';
GRANT INSERT, UPDATE ON brokerage.position       TO 'role_app';
GRANT INSERT, UPDATE ON brokerage.watchlist      TO 'role_app';
-- Fills are an execution audit trail: the app may record them but never
-- change them (corrections are an administrative action).
GRANT INSERT         ON brokerage.fill           TO 'role_app';

-- Deletes, only where the business allows removing a row:
--   watchlist      a customer removes a ticker from a watchlist
--   customer_phone a customer removes an old phone number
--   position       a holding sold down to zero must be removed, because
--                  position.Qty > 0; the trade itself stays recorded in
--                  trade_order and fill, which the app can never delete.
GRANT DELETE ON brokerage.watchlist      TO 'role_app';
GRANT DELETE ON brokerage.customer_phone TO 'role_app';
GRANT DELETE ON brokerage.position       TO 'role_app';

-- Not granted to the app on purpose: any write to market and reference
-- data (exchange, security and its subclasses, etf_holding, daily_price,
-- dividend). That data comes from an external market-data feed loaded by
-- the schema owner, and the customer-facing application must not be able
-- to change prices. Also not granted: DELETE on customer, account,
-- trade_order, fill; any DDL; DROP; GRANT OPTION.

-- ---------------------------------------------------------------------
-- 4. role_analyst: read-only reporting on every table and view.
-- ---------------------------------------------------------------------
GRANT SELECT ON brokerage.* TO 'role_analyst';

-- ---------------------------------------------------------------------
-- 5. role_demo: only what the three live demo queries read (Q3 portfolio
--    value view, Q7 ETF look-through, Q8 division; see DECISIONS.md D-18).
--    The two valuation views run with SQL SECURITY DEFINER, so demo can use
--    them without any privilege on the tables behind them (security,
--    daily_price, v_latest_price): a view used as an authorization mechanism.
--    Column-level privileges hide everything else: on customer only the
--    names (no e-mail, address, date of birth), on account only the key,
--    owner and type (no cash balance). v_customer_age exposes DOB and is not
--    granted. stock and position need table-level SELECT because Q8 uses the
--    textbook form NOT EXISTS (SELECT * ...).
-- ---------------------------------------------------------------------
GRANT SELECT (CustID, FirstName, LastName) ON brokerage.customer TO 'role_demo';
GRANT SELECT (AcctNo, CustID, AcctType)    ON brokerage.account  TO 'role_demo';
GRANT SELECT ON brokerage.position          TO 'role_demo';
GRANT SELECT ON brokerage.stock             TO 'role_demo';
GRANT SELECT ON brokerage.etf_holding       TO 'role_demo';
GRANT SELECT ON brokerage.v_position_value  TO 'role_demo';
GRANT SELECT ON brokerage.v_portfolio_value TO 'role_demo';

-- ---------------------------------------------------------------------
-- 6. Login accounts. Created through PREPARE so the password comes from
--    a session variable and never appears as a literal in this file.
--    Five consecutive failed logins lock the account for one day
--    (unlock: ALTER USER ... ACCOUNT UNLOCK as root, or scripts/reset_db.sh).
-- ---------------------------------------------------------------------
SET @ddl = CONCAT('CREATE USER ''brk_admin''@''%'' IDENTIFIED BY ', QUOTE(@admin_pw),
                  ' FAILED_LOGIN_ATTEMPTS 5 PASSWORD_LOCK_TIME 1');
PREPARE create_user FROM @ddl; EXECUTE create_user; DEALLOCATE PREPARE create_user;

SET @ddl = CONCAT('CREATE USER ''brk_app''@''%'' IDENTIFIED BY ', QUOTE(@app_pw),
                  ' FAILED_LOGIN_ATTEMPTS 5 PASSWORD_LOCK_TIME 1');
PREPARE create_user FROM @ddl; EXECUTE create_user; DEALLOCATE PREPARE create_user;

SET @ddl = CONCAT('CREATE USER ''brk_analyst''@''%'' IDENTIFIED BY ', QUOTE(@analyst_pw),
                  ' FAILED_LOGIN_ATTEMPTS 5 PASSWORD_LOCK_TIME 1');
PREPARE create_user FROM @ddl; EXECUTE create_user; DEALLOCATE PREPARE create_user;

SET @ddl = CONCAT('CREATE USER ''brk_demo''@''%'' IDENTIFIED BY ', QUOTE(@demo_pw),
                  ' FAILED_LOGIN_ATTEMPTS 5 PASSWORD_LOCK_TIME 1');
PREPARE create_user FROM @ddl; EXECUTE create_user; DEALLOCATE PREPARE create_user;

-- Clear the password copies from this session.
SET @ddl = NULL,
    @admin_pw = NULL, @app_pw = NULL, @analyst_pw = NULL, @demo_pw = NULL;

-- ---------------------------------------------------------------------
-- 7. One role per account, active automatically at login.
-- ---------------------------------------------------------------------
GRANT 'role_admin'   TO 'brk_admin'@'%';
GRANT 'role_app'     TO 'brk_app'@'%';
GRANT 'role_analyst' TO 'brk_analyst'@'%';
GRANT 'role_demo'    TO 'brk_demo'@'%';

SET DEFAULT ROLE 'role_admin'   TO 'brk_admin'@'%';
SET DEFAULT ROLE 'role_app'     TO 'brk_app'@'%';
SET DEFAULT ROLE 'role_analyst' TO 'brk_analyst'@'%';
SET DEFAULT ROLE 'role_demo'    TO 'brk_demo'@'%';

-- ---------------------------------------------------------------------
-- 8. Summary of what was created (printed when run).
-- ---------------------------------------------------------------------
SELECT user AS account, host, account_locked,
       JSON_EXTRACT(User_attributes, '$.Password_locking.failed_login_attempts') AS max_failed_logins
FROM mysql.user
WHERE user LIKE 'brk\_%' OR user LIKE 'role\_%' OR user = 'root'
ORDER BY user;
