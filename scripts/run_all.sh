#!/usr/bin/env bash
# =====================================================================
# Rebuild the brokerage database from scratch and run everything.
#
#   1. Drop the container AND its volume, start a fresh MySQL 8.4.
#   2. Load sql/01_schema.sql, sql/02_security.sql, sql/03_data.sql.
#   3. Rehearse the live demo (sql/demo/*.sql as brk_demo).
#   4. Run sql/05_constraint_tests.sql (each statement must fail with
#      the expected error) -> results/constraint_tests.txt
#   5. Run sql/06_security_tests.sql (privilege checks per user)
#      -> results/security_tests.txt
#   6. Run every query section of sql/04_queries.sql -> results/QNN.txt
#      (last, because queries 14 and 15 change data)
#   7. Compare results/QNN.txt with tests/golden/QNN.txt.
#
# Idempotent: every run starts from an empty volume.
# Usage:  bash scripts/run_all.sh            (from Git Bash, macOS, Linux)
#         KEEP_DB=1 bash scripts/run_all.sh  (skip the volume reset)
#         LOAD_ONLY=1 bash scripts/run_all.sh (rebuild + load only; see reset_db.sh)
# Exit code is non-zero if any step, test, or golden comparison fails.
# =====================================================================
set -euo pipefail
export MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*'
cd "$(dirname "$0")/.."

[[ -f .env ]] || bash scripts/init_env.sh
set -a; source ./.env; set +a

RESULTS=results
RAW="$RESULTS/_raw"
GOLDEN=tests/golden
mkdir -p "$RESULTS" "$RAW"
FAILURES=0

dc() { docker compose "$@"; }

# Run the mysql client inside the container as root over the local socket.
# root@localhost is the only root account (MYSQL_ROOT_HOST=localhost).
mysql_root() {
  dc exec -T db sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -uroot --default-character-set=utf8mb4 "$@"' sh "$@"
}

# Run the mysql client as one of the application users, over TCP so the
# account's host part ('%') is what MySQL checks.
mysql_as() {
  local who="$1"; shift
  case "$who" in
    root)    mysql_root "$@"; return ;;
    root_tcp)
      # root with the correct password but over TCP: must be refused,
      # because the only root account is 'root'@'localhost'.
      dc exec -T db sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -h 127.0.0.1 -uroot "$@"' sh "$@"; return ;;
    admin)   local var=ADMIN_PASSWORD ;;
    app)     local var=APP_PASSWORD ;;
    analyst) local var=ANALYST_PASSWORD ;;
    demo)    local var=DEMO_PASSWORD ;;
    *) echo "unknown user '$who'" >&2; return 2 ;;
  esac
  dc exec -T -e PWVAR="$var" db sh -c 'eval "export MYSQL_PWD=\"\$$PWVAR\""; exec mysql -h 127.0.0.1 -u"brk_$0" --default-character-set=utf8mb4 "$@"' "$who" "$@"
}

step() { printf '\n==> %s\n' "$*"; }

# ---------------------------------------------------------------------
if [[ "${KEEP_DB:-0}" != "1" ]]; then
  step "Resetting container and volume (project: ${COMPOSE_PROJECT_NAME:-cis421})"
  dc down -v --remove-orphans >/dev/null 2>&1 || true
fi
dc up -d >/dev/null 2>&1 || { dc up -d; exit 1; }

step "Waiting for MySQL to report healthy"
cid="$(dc ps -q db)"
for i in $(seq 1 120); do
  status="$(docker inspect -f '{{.State.Health.Status}}' "$cid" 2>/dev/null || echo starting)"
  [[ "$status" == "healthy" ]] && break
  sleep 2
done
if [[ "$status" != "healthy" ]]; then
  echo "MySQL did not become healthy. Last log lines:" >&2
  dc logs --tail 30 db >&2
  exit 1
fi
echo "MySQL is up: $(mysql_root -N -e 'SELECT VERSION()')"

# ---------------------------------------------------------------------
step "Loading sql/01_schema.sql"
mysql_root < sql/01_schema.sql

if [[ -s sql/02_security.sql ]]; then
  step "Loading sql/02_security.sql (passwords passed on stdin, never on a command line)"
  {
    printf "SET @admin_pw = '%s';\n"   "$ADMIN_PASSWORD"
    printf "SET @app_pw = '%s';\n"     "$APP_PASSWORD"
    printf "SET @analyst_pw = '%s';\n" "$ANALYST_PASSWORD"
    printf "SET @demo_pw = '%s';\n"    "$DEMO_PASSWORD"
    cat sql/02_security.sql
  } | mysql_root
else
  echo "(sql/02_security.sql missing or empty: skipped)"
fi

if [[ -s sql/03_data.sql ]]; then
  step "Loading sql/03_data.sql"
  mysql_root < sql/03_data.sql
  mysql_root -t brokerage -e "
    SELECT 'customer' AS tbl, COUNT(*) AS n FROM customer UNION ALL
    SELECT 'account', COUNT(*) FROM account UNION ALL
    SELECT 'security', COUNT(*) FROM security UNION ALL
    SELECT 'daily_price', COUNT(*) FROM daily_price UNION ALL
    SELECT 'trade_order', COUNT(*) FROM trade_order UNION ALL
    SELECT 'fill', COUNT(*) FROM fill;"
  # Snapshot of every base table right after loading (sample instance for
  # the report), ordered by primary key so the files are deterministic.
  mkdir -p "$RESULTS/instance"
  rm -f "$RESULTS"/instance/*.txt
  mysql_root -N brokerage -e "
    SELECT t.TABLE_NAME,
           GROUP_CONCAT(k.COLUMN_NAME ORDER BY k.ORDINAL_POSITION SEPARATOR ',')
    FROM information_schema.TABLES t
    JOIN information_schema.KEY_COLUMN_USAGE k
      ON k.TABLE_SCHEMA = t.TABLE_SCHEMA AND k.TABLE_NAME = t.TABLE_NAME
     AND k.CONSTRAINT_NAME = 'PRIMARY'
    WHERE t.TABLE_SCHEMA = 'brokerage' AND t.TABLE_TYPE = 'BASE TABLE'
    GROUP BY t.TABLE_NAME ORDER BY t.TABLE_NAME;" |
  while read -r tbl pk; do
    mysql_root -t brokerage -e "SELECT * FROM \`$tbl\` ORDER BY $pk;" < /dev/null > "$RESULTS/instance/$tbl.txt"
  done
  echo "Instance snapshot: $(ls "$RESULTS"/instance | wc -l) tables -> $RESULTS/instance/"
else
  echo "(sql/03_data.sql missing or empty: skipped)"
fi

# ---------------------------------------------------------------------
# Live-demo rehearsal: run each sql/demo/*.sql as the SELECT-only demo
# account on the freshly loaded data and compare with the golden output of
# the query it comes from. Proves the demo grants are sufficient and that
# the live output will match the report.
if compgen -G "sql/demo/*.sql" >/dev/null && [[ -s sql/02_security.sql ]]; then
  step "Rehearsing the live demo as brk_demo"
  for f in sql/demo/*.sql; do
    qid="$(head -n 1 "$f" | sed -n 's/.*(\(Q[0-9][0-9]\)).*/\1/p')"
    out="$RAW/demo_$(basename "$f" .sql).txt"
    if mysql_as demo -t < "$f" > "$out" 2> "$out.err" && [[ ! -s "$out.err" ]]; then
      if [[ -f "$GOLDEN/$qid.txt" ]] && diff -q "$GOLDEN/$qid.txt" "$out" >/dev/null; then
        printf '  %-28s ok (matches %s)\n' "$(basename "$f")" "$qid"
      else
        printf '  %-28s DIFFERS from %s\n' "$(basename "$f")" "$GOLDEN/$qid.txt"
        FAILURES=$((FAILURES + 1))
      fi
    else
      printf '  %-28s ERROR %s\n' "$(basename "$f")" "$(tr '\n' ' ' < "$out.err")"
      FAILURES=$((FAILURES + 1))
    fi
  done
fi

if [[ "${LOAD_ONLY:-0}" == "1" ]]; then
  if [[ $FAILURES -ne 0 ]]; then echo "$FAILURES CHECK(S) FAILED"; exit 1; fi
  step "LOAD_ONLY=1: database rebuilt and loaded; skipping queries and tests"
  exit 0
fi

# ---------------------------------------------------------------------
# Split a file on lines that start with '-- @@'. Everything before the
# first marker is the preamble and is prepended to every section.
# Writes $RAW/<prefix>.preamble.sql and $RAW/<ID>.sql, prints the IDs.
split_sections() {
  local file="$1" prefix="$2"
  awk -v raw="$RAW" -v pre="$prefix" '
    BEGIN { out = raw "/" pre ".preamble.sql"; printf "" > out }
    /^-- @@/ {
      id = $2; sub(/^@@/, "", id)
      out = raw "/" id ".sql"; printf "" > out
      print id
    }
    { print >> out }
  ' "$file"
}

# Header of a section: "-- @@ID key=value key=value ..."
header_field() {  # $1 = section file, $2 = key
  head -n 1 "$1" | tr ' ' '\n' | sed -n "s/^$2=//p"
}

# ---------------------------------------------------------------------
# Expectation harness shared by 05 and 06. Each section header is
#   -- @@ID expect=<OK|EMPTY|errno> [user=<root|root_tcp|admin|app|analyst|demo>]
#   OK    : runs without error (output kept as evidence)
#   EMPTY : runs without error and returns no rows (verification query)
#   errno : fails with exactly that MySQL error number
# The section runs inside START TRANSACTION ... ROLLBACK, so a test that
# unexpectedly succeeds leaves no trace.
run_expect_file() {
  local file="$1" prefix="$2" out="$3"
  local pass=0 fail=0
  : > "$out"
  for id in $(split_sections "$file" "$prefix"); do
    local sec="$RAW/$id.sql"
    local expect user
    expect="$(header_field "$sec" expect)"; user="$(header_field "$sec" user)"
    user="${user:-root}"
    { cat "$RAW/$prefix.preamble.sql"; echo "START TRANSACTION;"; cat "$sec"; echo "ROLLBACK;"; } > "$RAW/$id.run.sql"
    local got rc=0
    got="$(mysql_as "$user" -t < "$RAW/$id.run.sql" 2>&1)" || rc=$?
    got="$(printf '%s\n' "$got" | grep -v 'Using a password on the command line' || true)"
    local verdict
    if [[ "$expect" == "OK" ]]; then
      [[ $rc -eq 0 ]] && verdict=PASS || verdict=FAIL
    elif [[ "$expect" == "EMPTY" ]]; then
      # Verification query: must run without error and return no rows.
      [[ $rc -eq 0 && -z "$(printf '%s' "$got" | tr -d '[:space:]')" ]] && verdict=PASS || verdict=FAIL
      [[ "$verdict" == PASS ]] && got="(no rows: constraint holds)"
    else
      if [[ $rc -ne 0 ]] && grep -q "^ERROR ${expect} " <<<"$got"; then verdict=PASS; else verdict=FAIL; fi
    fi
    [[ "$verdict" == PASS ]] && pass=$((pass + 1)) || fail=$((fail + 1))
    {
      echo "=== $id  user=$user  expect=$expect  ->  $verdict"
      grep -E '^-- ' "$sec" | grep -v '^-- @@' | sed 's/^-- /    # /'
      printf '%s\n' "$got" | sed 's/^/    /'
      echo
    } >> "$out"
    printf '  %-5s %-7s %s\n' "$id" "$user" "$verdict"
  done
  echo "  -> $pass passed, $fail failed"
  printf 'SUMMARY: %d passed, %d failed\n' "$pass" "$fail" >> "$out"
  FAILURES=$((FAILURES + fail))
}

if [[ -s sql/05_constraint_tests.sql ]]; then
  step "Running sql/05_constraint_tests.sql (every statement must fail as expected)"
  run_expect_file sql/05_constraint_tests.sql constraints "$RESULTS/constraint_tests.txt"
else
  echo "(sql/05_constraint_tests.sql missing or empty: skipped)"
fi

if [[ -s sql/06_security_tests.sql ]]; then
  step "Running sql/06_security_tests.sql (least-privilege checks)"
  run_expect_file sql/06_security_tests.sql security "$RESULTS/security_tests.txt"
else
  echo "(sql/06_security_tests.sql missing or empty: skipped)"
fi

# ---------------------------------------------------------------------
# Queries run last: Q14 and Q15 modify data, and every test above is
# meant to see the instance exactly as loaded.
if [[ -s sql/04_queries.sql ]]; then
  step "Running sql/04_queries.sql -> $RESULTS/QNN.txt"
  rm -f "$RESULTS"/Q*.txt "$RESULTS"/verbose/Q*.txt
  mkdir -p "$RESULTS/verbose"
  for id in $(split_sections sql/04_queries.sql queries); do
    cat "$RAW/queries.preamble.sql" "$RAW/$id.sql" > "$RAW/$id.run.sql"
    # One execution, two views of it:
    #   results/verbose/QNN.txt : every statement echoed with its output,
    #                             row counts and "Empty set" (used by the report)
    #   results/QNN.txt         : result tables only (compared with golden files)
    if mysql_root -t -vv < "$RAW/$id.run.sql" 2> "$RAW/$id.err" | grep -v '^Bye$' > "$RESULTS/verbose/$id.txt"        && [[ ! -s "$RAW/$id.err" ]]; then
      grep -E '^[+|]' "$RESULTS/verbose/$id.txt" > "$RESULTS/$id.txt" || true
      rows=$(grep -c '^| ' "$RESULTS/$id.txt" || true)
      printf '  %-4s ok    (%s table lines)\n' "$id" "$rows"
    else
      printf '  %-4s ERROR %s\n' "$id" "$(tr '\n' ' ' < "$RAW/$id.err")"
      FAILURES=$((FAILURES + 1))
    fi
  done
else
  echo "(sql/04_queries.sql missing or empty: skipped)"
fi

# ---------------------------------------------------------------------
step "Comparing results with $GOLDEN/"
if compgen -G "$GOLDEN/Q*.txt" >/dev/null; then
  for g in "$GOLDEN"/Q*.txt; do
    id="$(basename "$g" .txt)"
    r="$RESULTS/$id.txt"
    if [[ ! -s "$r" ]]; then
      echo "  $id MISSING or EMPTY result"; FAILURES=$((FAILURES + 1))
    elif diff -q "$g" "$r" >/dev/null; then
      echo "  $id matches golden"
    else
      echo "  $id DIFFERS from golden:"; diff "$g" "$r" | head -20 | sed 's/^/      /'
      FAILURES=$((FAILURES + 1))
    fi
  done
else
  echo "  (no golden files yet)"
fi

step "Done"
if [[ $FAILURES -eq 0 ]]; then
  echo "ALL CHECKS PASSED"
else
  echo "$FAILURES CHECK(S) FAILED"
  exit 1
fi
