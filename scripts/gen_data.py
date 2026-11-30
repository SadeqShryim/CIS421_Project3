#!/usr/bin/env python3
"""Generate sql/03_data.sql (sample instance) deterministically.

Usage:  python scripts/gen_data.py            (writes sql/03_data.sql)

Why a generator: 16 securities x 10 trading days of OHLC prices must satisfy
the CHECK constraints, every fill price must sit inside that day's low/high
range, and limit prices must be consistent with the fills. Computing these by
hand is error-prone, so they are computed here from a fixed seed. No network,
no clock: running it twice produces the identical file.

All people are fictional (example.com e-mail, 555-01xx phone numbers).
All prices, weights, volumes and share counts are ILLUSTRATIVE ONLY.

Designed scenarios (the queries in sql/04_queries.sql rely on these):
  * Customers 9 and 10 never placed an order (9 owns only a frozen IRA,
    10 has a watchlist but no account).
  * Referrals: 1 referred 2, 3, 4; 2 referred 5, 6; 3 referred 7; 4 referred 10.
  * Accounts 1002 and 1006 hold every Technology stock (AAPL, MSFT, NVDA).
    1003 lacks NVDA and 1007 lacks MSFT (near misses for the division query).
  * Partially filled orders: 6 (20 of 50, PARTIAL, stale), 17 (4 of 10, then
    CANCELLED), 22 (65 of 100, PARTIAL, placed on the as-of day). Order 15 has three fills that
    complete it.
  * Stale open LIMIT orders placed before 2026-11-13: 4, 6, 9. Order 7 is a
    stale open STOP order and must NOT be cancelled by the stale-limit update.
  * MSFT (the 2:1 split example) is held by 1002, 1003, 1006, 1012 and has two
    open, unfilled limit orders: 9 (stale) and 25 (recent).
  * On 2026-11-20 TSLA, NVDA and AMZN are the largest stock decliners.
  * Options expiring within 30 days of 2026-11-20: TSLA 380 put (Nov 27) and
    AAPL 250 call (Dec 18). The NVDA 200 call (Jan 15, 2027) is outside.
"""
from __future__ import annotations

import math
import random
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "sql" / "03_data.sql"
AS_OF = date(2026, 11, 20)
rng = random.Random(421)


def d2(x: float) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def q(v) -> str:
    """SQL literal."""
    if v is None:
        return "NULL"
    if isinstance(v, (int, Decimal)):
        return str(v)
    if isinstance(v, float):
        raise TypeError("use Decimal for SQL numbers")
    return "'" + str(v).replace("'", "''") + "'"


# ---------------------------------------------------------------------------
# Trading calendar: 10 sessions ending on the as-of date.
DAYS = [date(2026, 11, d) for d in (9, 10, 11, 12, 13, 16, 17, 18, 19, 20)]
assert DAYS[-1] == AS_OF and all(d.weekday() < 5 for d in DAYS)
BASE_DATE = date(2026, 11, 6)  # last close before the window (not loaded)

# ---------------------------------------------------------------------------
CUSTOMERS = [
    # id, first, last, street, city, st, zip, dob, join, referred_by
    (1, "Maya", "Patel", "1420 Oakwood Blvd", "Dearborn", "MI", "48128", "1988-03-14", "2019-06-02", None),
    (2, "Jordan", "Reyes", "305 Packard St", "Ann Arbor", "MI", "48104", "1995-07-22", "2020-02-11", 1),
    (3, "Elena", "Kowalski", "88 Griswold St Apt 12", "Detroit", "MI", "48226", "1979-11-05", "2020-05-19", 1),
    (4, "Marcus", "Bennett", "2710 Crooks Rd", "Troy", "MI", "48084", "1992-01-30", "2021-03-08", 1),
    (5, "Aisha", "Rahman", "6120 Schaefer Rd", "Dearborn", "MI", "48126", "2001-09-17", "2021-08-25", 2),
    (6, "Daniel", "Okafor", "1955 N Halsted St", "Chicago", "IL", "60614", "1985-12-02", "2022-01-14", 2),
    (7, "Sofia", "Marino", "47 E Gay St", "Columbus", "OH", "43215", "1999-04-11", "2022-09-30", 3),
    (8, "Henry", "Liu", "901 Congress Ave", "Austin", "TX", "78701", "1970-06-25", "2023-04-03", None),
    (9, "Grace", "Thompson", "1200 Pine St Apt 4B", "Seattle", "WA", "98101", "1963-02-19", "2024-07-15", None),
    (10, "Omar", "Haddad", "33500 Six Mile Rd", "Livonia", "MI", "48152", "2004-10-08", "2026-10-30", 4),
]

PHONES = [
    (1, "313-555-0101"), (1, "313-555-0102"), (2, "734-555-0103"), (3, "313-555-0104"),
    (3, "313-555-0105"), (4, "248-555-0106"), (5, "313-555-0107"), (6, "312-555-0108"),
    (6, "312-555-0109"), (7, "614-555-0110"), (8, "512-555-0111"), (9, "206-555-0112"),
    (10, "734-555-0113"),
]

ACCOUNTS = [
    # acct, cust, open, cash, status, type, subclass attrs
    (1001, 1, "2019-06-02", "2450.75", "ACTIVE", "CASH", (1,)),
    (1002, 1, "2020-01-15", "8120.40", "ACTIVE", "MARGIN", ("25000.00", "6.750")),
    (1003, 1, "2021-04-01", "1325.00", "ACTIVE", "IRA", ("ROTH", "7500.00")),
    (1004, 2, "2020-02-11", "5600.00", "ACTIVE", "CASH", (1,)),
    (1005, 2, "2022-03-10", "950.20", "ACTIVE", "IRA", ("TRADITIONAL", "7500.00")),
    (1006, 3, "2020-05-19", "15230.10", "ACTIVE", "MARGIN", ("50000.00", "6.250")),
    (1007, 4, "2021-03-08", "310.55", "ACTIVE", "CASH", (1,)),
    (1008, 4, "2023-01-05", "4100.00", "ACTIVE", "IRA", ("ROTH", "7500.00")),
    (1009, 5, "2021-08-25", "742.30", "ACTIVE", "CASH", (1,)),
    (1010, 6, "2022-01-14", "3890.00", "ACTIVE", "MARGIN", ("20000.00", "7.000")),
    (1011, 6, "2022-06-01", "2200.00", "ACTIVE", "IRA", ("TRADITIONAL", "7500.00")),
    (1012, 7, "2022-09-30", "128.45", "ACTIVE", "CASH", (1,)),
    (1013, 8, "2023-04-03", "0.00", "CLOSED", "CASH", (1,)),
    (1014, 8, "2023-04-20", "11250.00", "ACTIVE", "MARGIN", ("40000.00", "5.750")),
    (1015, 9, "2024-07-15", "6400.00", "FROZEN", "IRA", ("ROTH", "8600.00")),
]

EXCHANGES = [
    ("XNYS", "New York Stock Exchange", "United States", "America/New_York"),
    ("XNAS", "Nasdaq Stock Market", "United States", "America/New_York"),
    ("XCBO", "Cboe Options Exchange", "United States", "America/Chicago"),
]

# ticker, name, exch, sector, shares outstanding, base close (Nov 6),
# Nov 19 target close, Nov 20 return, daily vol, base volume
STOCKS = [
    ("AAPL", "Apple Inc.", "XNAS", "Technology", 14800000000, 236.50, 244.80, -0.009, 0.014, 52_000_000),
    ("MSFT", "Microsoft Corp.", "XNAS", "Technology", 7430000000, 488.20, 481.30, 0.004, 0.012, 21_000_000),
    ("NVDA", "NVIDIA Corp.", "XNAS", "Technology", 24300000000, 192.40, 198.70, -0.034, 0.026, 180_000_000),
    ("GOOGL", "Alphabet Inc. Class A", "XNAS", "Communication Services", 5800000000, 284.10, 279.40, -0.011, 0.016, 28_000_000),
    ("AMZN", "Amazon.com Inc.", "XNAS", "Consumer Discretionary", 10700000000, 231.75, 236.20, -0.022, 0.018, 40_000_000),
    ("TSLA", "Tesla Inc.", "XNAS", "Consumer Discretionary", 3220000000, 405.30, 408.10, -0.058, 0.035, 95_000_000),
    ("JPM", "JPMorgan Chase & Co.", "XNYS", "Financials", 2750000000, 302.60, 306.90, 0.011, 0.011, 9_000_000),
    ("JNJ", "Johnson & Johnson", "XNYS", "Health Care", 2410000000, 188.90, 190.20, 0.005, 0.008, 7_000_000),
    ("XOM", "Exxon Mobil Corp.", "XNYS", "Energy", 4250000000, 116.40, 114.80, -0.004, 0.013, 15_000_000),
    ("KO", "The Coca-Cola Co.", "XNYS", "Consumer Staples", 4300000000, 69.85, 70.30, 0.006, 0.007, 13_000_000),
]

ETFS = [
    # ticker, name, exch, issuer, expense ratio %, base close, base volume
    ("SPY", "SPDR S&P 500 ETF Trust", "XNYS", "State Street Global Advisors", "0.095", 683.20, 70_000_000),
    ("QQQ", "Invesco QQQ Trust", "XNAS", "Invesco", "0.200", 612.40, 38_000_000),
    ("XLK", "Technology Select Sector SPDR Fund", "XNYS", "State Street Global Advisors", "0.080", 291.30, 6_000_000),
]

HOLDINGS = {  # percent of ETF assets (illustrative)
    "SPY": {"AAPL": "6.500", "MSFT": "6.300", "NVDA": "7.500", "AMZN": "3.900", "GOOGL": "4.000",
            "TSLA": "2.000", "JPM": "1.500", "JNJ": "0.900", "XOM": "0.800", "KO": "0.400"},
    "QQQ": {"AAPL": "8.500", "MSFT": "8.000", "NVDA": "9.000", "AMZN": "5.500", "GOOGL": "5.000",
            "TSLA": "3.000"},
    "XLK": {"AAPL": "13.000", "MSFT": "12.500", "NVDA": "14.000"},
}

OPTIONS = [
    # ticker, name, type, strike, expiration, underlying, implied vol (generator only)
    ("TSLA261127P00380000", "TSLA Nov 27 2026 380 Put", "PUT", "380.00", date(2026, 11, 27), "TSLA", 0.60),
    ("AAPL261218C00250000", "AAPL Dec 18 2026 250 Call", "CALL", "250.00", date(2026, 12, 18), "AAPL", 0.28),
    ("NVDA270115C00200000", "NVDA Jan 15 2027 200 Call", "CALL", "200.00", date(2027, 1, 15), "NVDA", 0.50),
]


# ---------------------------------------------------------------------------
# Prices
def gauss(sigma: float) -> float:
    return rng.gauss(0.0, sigma)


def make_ohlc(prev_close: float, ret: float, vol: float):
    o = prev_close * (1 + ret * 0.3 + gauss(vol / 6))
    c = prev_close * (1 + ret)
    h = max(o, c) * (1 + abs(gauss(vol / 3)))
    lo = min(o, c) * (1 - abs(gauss(vol / 3)))
    o, c, h, lo = d2(o), d2(c), d2(h), d2(lo)
    h = max(h, o, c)
    lo = min(lo, o, c)
    return o, h, lo, c


prices: dict[str, dict[date, tuple]] = {}  # ticker -> day -> (o, h, l, c, vol)
daily_ret: dict[str, list[float]] = {}

for tkr, _n, _x, _s, _so, base, tgt19, r20, vol, bvol in STOCKS:
    lr = [gauss(vol) for _ in range(9)]
    shift = (math.log(tgt19 / base) - sum(lr)) / 9
    lr = [x + shift for x in lr]
    rets = [math.exp(x) - 1 for x in lr] + [r20]
    daily_ret[tkr] = rets
    prev = base
    prices[tkr] = {}
    for day, r in zip(DAYS, rets):
        o, h, lo, c = make_ohlc(prev, r, vol)
        v = int(bvol * (0.75 + 0.5 * rng.random()) * (1 + 4 * abs(r)))
        prices[tkr][day] = (o, h, lo, c, v)
        prev = float(c)

for tkr, _n, _x, _iss, _er, base, bvol in ETFS:
    w = {k: float(v) / 100 for k, v in HOLDINGS[tkr].items()}
    rest = 1 - sum(w.values())
    prev = base
    prices[tkr] = {}
    for i, day in enumerate(DAYS):
        r = sum(w[k] * daily_ret[k][i] for k in w) + rest * gauss(0.004)
        o, h, lo, c = make_ohlc(prev, r, 0.009)
        v = int(bvol * (0.75 + 0.5 * rng.random()))
        prices[tkr][day] = (o, h, lo, c, v)
        prev = float(c)


def norm_cdf(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def bs(s: float, k: float, t: float, sigma: float, call: bool, r: float = 0.04) -> float:
    """Black-Scholes, used ONLY to fabricate plausible illustrative option prices."""
    if t <= 0:
        return max(s - k, 0) if call else max(k - s, 0)
    d1 = (math.log(s / k) + (r + sigma * sigma / 2) * t) / (sigma * math.sqrt(t))
    d2_ = d1 - sigma * math.sqrt(t)
    if call:
        return s * norm_cdf(d1) - k * math.exp(-r * t) * norm_cdf(d2_)
    return k * math.exp(-r * t) * norm_cdf(-d2_) - s * norm_cdf(-d1)


for tkr, _n, typ, strike, exp, und, iv in OPTIONS:
    k = float(strike)
    call = typ == "CALL"
    prices[tkr] = {}
    for day in DAYS:
        uo, uh, ul, uc, _ = prices[und][day]
        t = (exp - day).days / 365
        val = lambda s: max(0.01, bs(float(s), k, t, iv, call))  # noqa: E731
        o, c = d2(val(uo)), d2(val(uc))
        h = d2(val(uh if call else ul))
        lo = d2(val(ul if call else uh))
        h, lo = max(h, o, c), min(lo, o, c)
        v = int(rng.randint(800, 9000) * (1 + 6 * abs(daily_ret[und][DAYS.index(day)])))
        prices[tkr][day] = (o, h, lo, c, v)


def fill_px(tkr: str, day_idx: int, frac: float) -> Decimal:
    o, h, lo, c, _ = prices[tkr][DAYS[day_idx]]
    return d2(float(lo) + frac * (float(h) - float(lo)))


def min_low(tkr: str, from_idx: int) -> float:
    return min(float(prices[tkr][d][2]) for d in DAYS[from_idx:])


def max_high(tkr: str, from_idx: int) -> float:
    return max(float(prices[tkr][d][1]) for d in DAYS[from_idx:])


def round_up(x: float, step: float = 0.05) -> Decimal:
    return d2(math.ceil(x / step - 1e-9) * step)


def round_down(x: float, step: float = 0.05) -> Decimal:
    return d2(math.floor(x / step + 1e-9) * step)


# ---------------------------------------------------------------------------
# Orders. Each fill is (day index, time, qty, fraction of that day's range).
# Limit rules:
#   ("fill+", x)    BUY limit at or above the highest fill price (+x)
#   ("fill-", x)    SELL limit at or below the lowest fill price (-x)
#   ("below", f)    resting BUY limit / SELL stop: f x lowest low from placement on
#   ("above", f)    resting SELL limit: f x highest high from placement on
#   ("stopfill", x) triggered SELL stop: stop price = fill price + x
ORDERS = [
    # id, acct, ticker, exch, side, type, qty, rule, (day, time), status, fills
    (1, 1001, "AAPL", "XNAS", "BUY", "MARKET", "5", None, (0, "09:45:12"), "FILLED", [(0, "09:45:13", "5", 0.35)]),
    (2, 1002, "NVDA", "XNAS", "BUY", "MARKET", "20", None, (0, "10:02:40"), "FILLED", [(0, "10:02:41", "20", 0.50)]),
    (3, 1006, "AAPL", "XNYS", "BUY", "LIMIT", "20", ("fill+", 0.15), (0, "11:20:05"), "FILLED", [(0, "13:05:30", "20", 0.25)]),
    (4, 1004, "GOOGL", "XNAS", "BUY", "LIMIT", "10", ("below", 0.95), (0, "15:10:00"), "OPEN", []),
    (5, 1010, "NVDA270115C00200000", "XCBO", "BUY", "MARKET", "5", None, (1, "10:15:00"), "FILLED", [(1, "10:15:02", "5", 0.60)]),
    (6, 1010, "JPM", "XNYS", "BUY", "LIMIT", "50", ("fill+", 0.00), (3, "09:50:00"), "PARTIAL", [(3, "14:22:10", "20", 0.00)]),
    (7, 1009, "TSLA", "XNAS", "SELL", "STOP", "5", ("below", 0.95), (1, "12:00:00"), "OPEN", []),
    (8, 1003, "MSFT", "XNAS", "BUY", "MARKET", "2", None, (1, "10:30:00"), "FILLED", [(1, "10:30:01", "2", 0.40)]),
    (9, 1006, "MSFT", "XNAS", "BUY", "LIMIT", "10", ("below", 0.94), (2, "09:35:00"), "OPEN", []),
    (10, 1001, "SPY", "XNYS", "BUY", "MARKET", "2", None, (2, "11:11:11"), "FILLED", [(2, "11:11:12", "2", 0.50)]),
    (11, 1005, "SPY", "XNYS", "BUY", "LIMIT", "5", ("below", 0.97), (3, "10:00:00"), "CANCELLED", []),
    (12, 1002, "AAPL261218C00250000", "XCBO", "BUY", "LIMIT", "2", ("fill+", 0.05), (3, "10:45:00"), "FILLED", [(3, "11:02:17", "2", 0.40)]),
    (13, 1007, "AAPL", "XNAS", "BUY", "MARKET", "2.5", None, (3, "13:30:00"), "FILLED", [(3, "13:30:01", "2.5", 0.55)]),
    (14, 1011, "XOM", "XNYS", "SELL", "STOP", "10", ("stopfill", 0.12), (4, "09:31:00"), "FILLED", [(4, "14:40:05", "10", 0.15)]),
    (15, 1014, "AMZN", "XNAS", "BUY", "LIMIT", "40", ("fill+", 0.10), (4, "10:05:00"), "FILLED",
     [(4, "10:05:30", "15", 0.30), (4, "10:41:02", "15", 0.35), (5, "09:48:40", "10", 0.20)]),
    (16, 1006, "TSLA261127P00380000", "XCBO", "BUY", "LIMIT", "3", ("fill+", 0.10), (5, "10:20:00"), "FILLED", [(5, "10:21:45", "3", 0.50)]),
    (17, 1002, "TSLA", "XNAS", "SELL", "LIMIT", "10", ("fill-", 0.00), (5, "13:00:00"), "CANCELLED", [(5, "15:10:12", "4", 0.85)]),
    (18, 1012, "GOOGL", "XNAS", "BUY", "MARKET", "3", None, (5, "09:40:00"), "FILLED", [(5, "09:40:01", "3", 0.70)]),
    (19, 1008, "KO", "XNYS", "BUY", "LIMIT", "20", ("below", 0.97), (6, "11:00:00"), "OPEN", []),
    (20, 1004, "AMZN", "XNAS", "SELL", "MARKET", "5", None, (6, "14:15:00"), "FILLED", [(6, "14:15:01", "5", 0.45)]),
    (21, 1009, "AMZN", "XNYS", "BUY", "MARKET", "2", None, (6, "10:10:10"), "FILLED", [(6, "10:10:11", "2", 0.50)]),
    (22, 1006, "NVDA", "XNAS", "BUY", "LIMIT", "100", ("fill+", 0.00), (9, "13:45:00"), "PARTIAL",
     [(9, "14:02:10", "40", 0.04), (9, "14:31:45", "25", 0.06)]),
    (23, 1003, "QQQ", "XNAS", "BUY", "MARKET", "1.5", None, (7, "12:00:00"), "FILLED", [(7, "12:00:01", "1.5", 0.50)]),
    (24, 1010, "XLK", "XNYS", "SELL", "LIMIT", "5", ("fill-", 0.05), (7, "10:30:00"), "FILLED", [(7, "10:31:10", "5", 0.70)]),
    (25, 1002, "MSFT", "XNAS", "BUY", "LIMIT", "5", ("below", 0.98), (8, "10:00:00"), "OPEN", []),
    (26, 1014, "SPY", "XNYS", "BUY", "MARKET", "3", None, (8, "15:45:00"), "FILLED", [(8, "15:45:01", "3", 0.60)]),
    (27, 1001, "KO", "XNYS", "SELL", "MARKET", "10", None, (8, "10:20:00"), "FILLED", [(8, "10:20:01", "10", 0.40)]),
    (28, 1006, "TSLA", "XNAS", "SELL", "MARKET", "5", None, (9, "09:33:00"), "FILLED", [(9, "09:33:01", "5", 0.80)]),
    (29, 1007, "NVDA", "XNAS", "BUY", "MARKET", "2.5", None, (9, "14:50:00"), "FILLED", [(9, "14:50:01", "2.5", 0.15)]),
    (30, 1012, "MSFT", "XNYS", "BUY", "LIMIT", "1", ("fill+", 0.20), (9, "10:05:00"), "FILLED", [(9, "10:05:40", "1", 0.30)]),
    (31, 1005, "JPM", "XNYS", "BUY", "MARKET", "5", None, (9, "11:15:00"), "FILLED", [(9, "11:15:01", "5", 0.60)]),
    (32, 1002, "AAPL", "XNAS", "SELL", "LIMIT", "10", ("above", 1.05), (9, "15:30:00"), "OPEN", []),
    (33, 1001, "AAPL", "XNAS", "BUY", "LIMIT", "3", ("fill+", 0.10), (6, "09:55:00"), "FILLED", [(6, "10:03:20", "3", 0.30)]),
]

order_rows, fill_rows = [], []
fill_price_of: dict[int, Decimal] = {}
for oid, acct, tkr, exch, side, otype, qty, rule, (pd, pt), status, fills in ORDERS:
    fps = [fill_px(tkr, fd, frac) for fd, _t, _q, frac in fills]
    limit = None
    if rule:
        kind, x = rule
        if kind == "fill+":
            limit = round_up(float(max(fps)) + x)
        elif kind == "fill-":
            limit = round_down(float(min(fps)) - x)
        elif kind == "below":
            limit = round_down(min_low(tkr, pd) * x)
        elif kind == "above":
            limit = round_up(max_high(tkr, pd) * x)
        elif kind == "stopfill":
            limit = d2(float(fps[0]) + x)
    placed = datetime.fromisoformat(f"{DAYS[pd]} {pt}")
    order_rows.append((oid, acct, tkr, exch, side, otype, Decimal(qty), limit, placed, status))
    total = Decimal(0)
    for n, ((fd, ft, fq, _frac), fp) in enumerate(zip(fills, fps), start=1):
        filled_at = datetime.fromisoformat(f"{DAYS[fd]} {ft}")
        assert filled_at >= placed, (oid, n)
        if otype == "LIMIT" and side == "BUY":
            assert fp <= limit, (oid, fp, limit)
        if otype == "LIMIT" and side == "SELL":
            assert fp >= limit, (oid, fp, limit)
        total += Decimal(fq)
        fill_rows.append((oid, n, Decimal(fq), fp, filled_at))
    assert total <= Decimal(qty)
    if status == "FILLED":
        assert total == Decimal(qty), oid
    if status == "PARTIAL":
        assert 0 < total < Decimal(qty), oid
    if status == "OPEN":
        assert total == 0, oid
    if fps:
        fill_price_of[oid] = fps[0]

# Resting orders must not have been fillable inside the window.
for oid, acct, tkr, exch, side, otype, qty, limit, placed, status in order_rows:
    if status == "OPEN" and limit is not None:
        pd = DAYS.index(placed.date())
        if (side == "BUY" and otype == "LIMIT") or (side == "SELL" and otype == "STOP"):
            assert float(limit) < min_low(tkr, pd), oid
        if side == "SELL" and otype == "LIMIT":
            assert float(limit) > max_high(tkr, pd), oid
    if status == "PARTIAL":
        # After the last fill, the market never came back through the limit.
        last = max(DAYS.index(f[4].date()) for f in fill_rows if f[0] == oid)
        if last + 1 < len(DAYS):
            if side == "BUY":
                assert float(limit) < min_low(tkr, last + 1), (oid, limit, min_low(tkr, last + 1))
            else:
                assert float(limit) > max_high(tkr, last + 1), oid

# ---------------------------------------------------------------------------
# Current holdings snapshot (after every fill above). Positions also include
# shares bought before the order history in this database begins.
POSITIONS = [
    (1001, "AAPL", "23", "201.3500"), (1001, "KO", "30", "61.2500"), (1001, "SPY", "7", "616.4000"),
    (1002, "AAPL", "50", "185.2000"), (1002, "MSFT", "20", "410.0000"), (1002, "NVDA", "100", "135.6000"),
    (1002, "TSLA", "6", "350.0000"), (1002, "AAPL261218C00250000", "2", f"{fill_price_of[12]}00"),
    (1003, "AAPL", "25", "172.0000"), (1003, "MSFT", "14", "409.1000"), (1003, "QQQ", "11.5", "532.7000"),
    (1003, "JNJ", "15", "155.0000"),
    (1004, "GOOGL", "30", "170.0000"), (1004, "AMZN", "13", "185.5000"), (1004, "XLK", "12", "230.0000"),
    (1005, "SPY", "20", "560.0000"), (1005, "JPM", "30", "248.5000"), (1005, "XOM", "40", "108.2000"),
    (1006, "AAPL", "120", "214.8000"), (1006, "MSFT", "40", "450.2500"), (1006, "NVDA", "215", "158.9000"),
    (1006, "TSLA", "20", "420.0000"), (1006, "TSLA261127P00380000", "3", f"{fill_price_of[16]}00"),
    (1007, "AAPL", "2.5", f"{fill_price_of[13]}00"), (1007, "NVDA", "15", "176.9000"), (1007, "QQQ", "3.25", "600.0000"),
    (1008, "SPY", "8", "610.0000"), (1008, "KO", "60", "68.9000"),
    (1009, "TSLA", "5", "255.0000"), (1009, "AMZN", "12", "226.1000"),
    (1010, "NVDA", "60", "165.0000"), (1010, "NVDA270115C00200000", "5", f"{fill_price_of[5]}00"),
    (1010, "JPM", "50", "286.0000"), (1010, "XLK", "15", "270.0000"),
    (1011, "JNJ", "35", "160.0000"), (1011, "KO", "100", "66.0000"), (1011, "XOM", "40", "112.0000"),
    (1012, "GOOGL", "11", "289.0000"), (1012, "MSFT", "4", "503.5000"),
    (1014, "AMZN", "80", "215.0000"), (1014, "SPY", "13", "650.0000"),
    (1015, "QQQ", "15", "480.0000"),
]

DIVIDENDS = [
    ("AAPL", "2026-08-10", "2026-08-13", "0.2600"), ("AAPL", "2026-11-09", "2026-11-12", "0.2700"),
    ("MSFT", "2026-08-20", "2026-09-10", "0.9100"), ("MSFT", "2026-11-19", "2026-12-10", "1.0000"),
    ("NVDA", "2026-09-11", "2026-10-02", "0.0100"), ("NVDA", "2026-12-04", "2026-12-28", "0.0100"),
    ("GOOGL", "2026-09-08", "2026-09-15", "0.2200"), ("GOOGL", "2026-12-08", "2026-12-15", "0.2200"),
    ("JPM", "2026-10-06", "2026-10-30", "1.5000"), ("JNJ", "2026-11-24", "2026-12-09", "1.3000"),
    ("XOM", "2026-11-13", "2026-12-10", "1.0300"), ("KO", "2026-12-01", "2026-12-15", "0.5300"),
]
for _t, ex, pay, _a in DIVIDENDS:
    assert date.fromisoformat(ex).weekday() < 5 and date.fromisoformat(pay).weekday() < 5, (ex, pay)

WATCHLIST = [
    (1, "TSLA", "2026-03-02 08:15:00"), (1, "AMZN", "2026-05-19 19:40:00"),
    (2, "NVDA", "2025-11-03 12:00:00"), (2, "XLK", "2026-01-22 09:05:00"),
    (3, "AAPL261218C00250000", "2026-11-02 10:30:00"), (3, "TSLA", "2025-12-12 16:45:00"),
    (5, "AAPL", "2025-08-30 21:10:00"), (5, "TSLA", "2025-08-30 21:12:00"), (5, "SPY", "2026-02-14 11:00:00"),
    (7, "NVDA", "2026-06-06 13:13:00"), (8, "JPM", "2026-07-01 07:30:00"),
    (9, "QQQ", "2024-07-20 10:00:00"), (9, "JNJ", "2025-04-02 15:20:00"),
    (10, "AAPL", "2026-10-30 18:01:00"), (10, "NVDA", "2026-10-30 18:02:00"), (10, "TSLA", "2026-10-30 18:03:00"),
]


# ---------------------------------------------------------------------------
def insert(table: str, cols: list[str], rows: list[tuple]) -> str:
    body = ",\n".join("  (" + ", ".join(q(v) for v in r) + ")" for r in rows)
    return f"INSERT INTO {table} ({', '.join(cols)}) VALUES\n{body};\n"


def email(first: str, last: str) -> str:
    return f"{first.lower()}.{last.lower()}@example.com"


out: list[str] = []
w = out.append
w("""-- =====================================================================
-- CIS421 Assignment 3: Online Brokerage Database
-- File 03: sample data (DML)
--
-- GENERATED by scripts/gen_data.py. Edit the generator, then run
--   python scripts/gen_data.py
--
-- All people are fictional (example.com addresses, 555-01xx numbers).
-- No real personal data. Prices, ETF weights, volumes and share counts are
-- ILLUSTRATIVE ONLY and are not market data.
--
-- As-of date for every query: 2026-11-20 (the last trading day loaded).
-- Rows are inserted parent-first, inside one transaction, with foreign key
-- checks ON, so the load itself exercises every constraint.
-- =====================================================================
USE brokerage;
SET @as_of = '2026-11-20';

START TRANSACTION;
""")

w("\n-- Customers (ReferredBy points at an earlier customer: recursive REFERS)\n")
w(insert("customer",
         ["CustID", "FirstName", "LastName", "Street", "City", "State", "Zip", "Email", "DOB", "JoinDate", "ReferredBy"],
         [(c[0], c[1], c[2], c[3], c[4], c[5], c[6], email(c[1], c[2]), c[7], c[8], c[9]) for c in CUSTOMERS]))

w("\n-- Multivalued attribute Phone\n")
w(insert("customer_phone", ["CustID", "Phone"], PHONES))

w("\n-- Accounts (superclass) and their subclass rows\n")
w(insert("account", ["AcctNo", "CustID", "OpenDate", "CashBalance", "AcctStatus", "AcctType"],
         [(a[0], a[1], a[2], Decimal(a[3]), a[4], a[5]) for a in ACCOUNTS]))
w(insert("cash_account", ["AcctNo", "SettlementDays"],
         [(a[0], a[6][0]) for a in ACCOUNTS if a[5] == "CASH"]))
w(insert("margin_account", ["AcctNo", "MarginLimit", "InterestRate"],
         [(a[0], Decimal(a[6][0]), Decimal(a[6][1])) for a in ACCOUNTS if a[5] == "MARGIN"]))
w(insert("ira_account", ["AcctNo", "IRAType", "ContributionLimit"],
         [(a[0], a[6][0], Decimal(a[6][1])) for a in ACCOUNTS if a[5] == "IRA"]))

w("\n-- Exchanges (ISO 10383 MIC codes)\n")
w(insert("exchange", ["ExchCode", "ExchName", "Country", "TimeZone"], EXCHANGES))

w("\n-- Securities (superclass) and subclass rows\n")
sec_rows = [(s[0], s[1], "STOCK", s[2]) for s in STOCKS] + \
           [(e[0], e[1], "ETF", e[2]) for e in ETFS] + \
           [(o[0], o[1], "OPTION", "XCBO") for o in OPTIONS]
w(insert("security", ["Ticker", "SecName", "SecType", "ExchCode"], sec_rows))
w(insert("stock", ["Ticker", "Sector", "SharesOutstanding"], [(s[0], s[3], s[4]) for s in STOCKS]))
w(insert("etf", ["Ticker", "Issuer", "ExpenseRatio"], [(e[0], e[3], Decimal(e[4])) for e in ETFS]))
w(insert("option_contract", ["Ticker", "OptType", "Strike", "Expiration", "UnderlyingTicker"],
         [(o[0], o[2], Decimal(o[3]), o[4].isoformat(), o[5]) for o in OPTIONS]))

w("\n-- ETF HOLDS STOCK (Weight = percent of fund assets, illustrative)\n")
w(insert("etf_holding", ["EtfTicker", "StockTicker", "Weight"],
         [(e, s, Decimal(wt)) for e, comp in HOLDINGS.items() for s, wt in comp.items()]))

w("\n-- Daily prices: 10 trading days, 2026-11-09 .. 2026-11-20 (ILLUSTRATIVE)\n")
for tkr in [s[0] for s in STOCKS] + [e[0] for e in ETFS] + [o[0] for o in OPTIONS]:
    rows = [(tkr, d.isoformat(), *prices[tkr][d][:4], prices[tkr][d][4]) for d in DAYS]
    w(insert("daily_price", ["Ticker", "TradeDate", "OpenPrice", "HighPrice", "LowPrice", "ClosePrice", "Volume"], rows))

w("\n-- Dividends (weak entity of STOCK)\n")
w(insert("dividend", ["Ticker", "ExDate", "PayDate", "AmountPerShare"],
         [(t, ex, pay, Decimal(a)) for t, ex, pay, a in DIVIDENDS]))

w("\n-- Current positions (holdings snapshot)\n")
w(insert("position", ["AcctNo", "Ticker", "Qty", "AvgCost"],
         [(a, t, Decimal(qt), Decimal(c)) for a, t, qt, c in POSITIONS]))

w("\n-- Orders (ternary ACCOUNT-SECURITY-EXCHANGE). Times are US Eastern.\n")
w(insert("trade_order", ["OrderID", "AcctNo", "Ticker", "ExchCode", "Side", "OrderType", "Qty",
                         "LimitPrice", "PlacedAt", "OrderStatus"],
         [(r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8].strftime("%Y-%m-%d %H:%M:%S"), r[9])
          for r in order_rows]))

w("\n-- Fills (weak entity of TRADE_ORDER). The fill trigger checks every row.\n")
w(insert("fill", ["OrderID", "FillNo", "FillQty", "FillPrice", "FilledAt"],
         [(r[0], r[1], r[2], r[3], r[4].strftime("%Y-%m-%d %H:%M:%S")) for r in fill_rows]))

w("\n-- Watchlists\n")
w(insert("watchlist", ["CustID", "Ticker", "AddedAt"], WATCHLIST))

w("\nCOMMIT;\n")

OUT.write_text("".join(out), encoding="utf-8", newline="\n")
print(f"wrote {OUT.relative_to(ROOT)}: {len(order_rows)} orders, {len(fill_rows)} fills, "
      f"{sum(len(v) for v in prices.values())} prices, {len(POSITIONS)} positions")
