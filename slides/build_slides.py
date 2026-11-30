#!/usr/bin/env python3
"""Build slides/presentation.pptx from the repository (python-pptx).

    .venv/Scripts/python slides/build_slides.py               # build the deck
    .venv/Scripts/python slides/build_slides.py --png DIR     # also export PNGs (needs PowerPoint)

Every number on the slides is read from the repository (sql/*.sql and the
results/ files written by scripts/run_all.sh), so the deck always matches the
report. Run scripts/run_all.sh first.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "slides" / "presentation.pptx"

# Palette: deep finance greens, one amber accent.
INK = "0B2E24"      # dark background (title and closing slides)
GREEN = "14532D"    # titles, key numbers
MID = "2F7D5B"      # table headers, secondary accents
SOFT = "E6F0EA"     # card tint on light slides
SOFT2 = "F3F7F4"    # alternate table rows
AMBER = "E9A23B"    # the one sharp accent
TEXT = "1E2A25"
MUTED = "56665F"
RED = "B23A2E"      # errors and losses
WHITE = "FFFFFF"
PALE = "A9D8BE"     # light green text on dark backgrounds
CARD_DARK = "143F33"

HEAD_FONT = "Cambria"
BODY_FONT = "Calibri"
MONO_FONT = "Consolas"

SW, SH = 13.333, 7.5
M = 0.6                      # outer margin
TITLE_Y, TITLE_H = 0.4, 0.9
TOP = 1.55                   # first content row on light slides
CW = SW - 2 * M              # content width


def rgb(h: str) -> RGBColor:
    return RGBColor.from_string(h)


def read(rel: str) -> str:
    p = ROOT / rel
    if not p.exists():
        sys.exit(f"missing input {rel}: run scripts/run_all.sh first")
    return p.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Data from the repository
def ascii_tables(text: str) -> list[tuple[list[str], list[list[str]]]]:
    tables, cur, header = [], None, None
    for line in text.split("\n"):
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip()[1:-1].split("|")]
            if cur is None:
                header, cur = cells, []
            else:
                cur.append(cells)
        elif line.startswith("+"):
            # a border after rows ends the table only if the next line is not a row
            continue
        elif cur is not None:
            tables.append((header, cur))
            cur = None
    if cur is not None:
        tables.append((header, cur))
    return tables


def split_tables(text: str):
    """mysql -t output: each table is border, header, border, rows, border."""
    out, block, borders = [], [], 0
    for line in text.split("\n"):
        if not (line.startswith("+") or line.startswith("|")):
            continue
        block.append(line)
        if line.startswith("+"):
            borders += 1
            if borders == 3:
                rows = [[c.strip() for c in ln.strip()[1:-1].split("|")] for ln in block if ln.startswith("|")]
                out.append((rows[0], rows[1:]))
                block, borders = [], 0
    return out


def records(header, rows):
    return [dict(zip(header, r)) for r in rows]


def money(s: str) -> str:
    v = float(s)
    return f"{v:,.2f}"


def qty(s: str) -> str:
    v = float(s)
    return f"{v:g}"


def concept(qid: str) -> str:
    text = read("sql/04_queries.sql")
    sec = re.split(rf"^-- @@{qid}\s*$", text, flags=re.M)[1]
    head = []
    for line in sec.lstrip("\n").split("\n"):
        if not line.startswith("--"):
            break
        head.append(line[2:].strip())
    joined = " ".join(head)
    return joined.split("Concept:", 1)[1].strip() if "Concept:" in joined else ""


def summary(rel: str) -> tuple[int, int]:
    m = re.search(r"SUMMARY: (\d+) passed, (\d+) failed", read(rel))
    return int(m.group(1)), int(m.group(1)) + int(m.group(2))


def test_block(test_id: str) -> tuple[str, str]:
    """(comment, error line) for one test in results/constraint_tests.txt."""
    chunk = read("results/constraint_tests.txt").split(f"=== {test_id} ", 1)[1].split("\n=== ", 1)[0]
    comment = " ".join(ln.strip()[2:] for ln in chunk.split("\n") if ln.strip().startswith("# "))
    err = next(ln.strip() for ln in chunk.split("\n") if ln.strip().startswith("ERROR"))
    return comment, err


def short_error(err: str) -> str:
    m = re.match(r"ERROR (\d+) \(\w+\)(?: at line \d+)?: (.*)", err)
    num, msg = m.group(1), m.group(2)
    fk = re.search(r"CONSTRAINT `(\w+)`", msg)
    if num in ("1452", "1451") and fk:
        return f"ERROR {num}: foreign key constraint fails ({fk.group(1)})"
    return f"ERROR {num}: {msg}"


def test_sql(test_id: str) -> str:
    text = read("sql/05_constraint_tests.sql")
    sec = re.split(rf"^-- @@{test_id} .*$", text, flags=re.M)[1].split("\n-- @@", 1)[0]
    return " ".join(ln.strip() for ln in sec.split("\n") if ln.strip() and not ln.startswith("--"))


def wrap_sql(sql: str, width: int) -> list[str]:
    words, lines, cur = sql.split(" "), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur)
            cur = "  " + w
        else:
            cur = f"{cur} {w}" if cur else w
    lines.append(cur)
    return lines


schema = read("sql/01_schema.sql")
N_TABLES = len(re.findall(r"^CREATE TABLE", schema, re.M))
N_CHECKS = len(re.findall(r"CONSTRAINT ck_", schema))
N_FKS = len(re.findall(r"FOREIGN KEY", schema))
N_TRIGGERS = len(re.findall(r"^CREATE TRIGGER", schema, re.M))
N_VIEWS = len(re.findall(r"^CREATE VIEW", schema, re.M))
N_QUERIES = len(re.findall(r"^-- @@Q\d+", read("sql/04_queries.sql"), re.M))
C_PASS, C_TOTAL = summary("results/constraint_tests.txt")
S_PASS, S_TOTAL = summary("results/security_tests.txt")
N_VERIFY = len(re.findall(r"^-- @@V\d+", read("sql/05_constraint_tests.sql"), re.M))
N_PRICES = len(split_tables(read("results/instance/daily_price.txt"))[0][1])

# ---------------------------------------------------------------------------
# Presentation helpers
prs = Presentation()
prs.slide_width, prs.slide_height = Inches(SW), Inches(SH)
LAYOUT = prs.slide_layouts[5]  # "Title Only": every slide keeps a real title


def set_theme() -> None:
    """Write the palette and fonts into the theme so PowerPoint's pickers match."""
    part = prs.slide_masters[0].part.part_related_by(RT.THEME)
    xml = part.blob.decode("utf-8")
    xml = re.sub(r'(<a:majorFont><a:latin typeface=")[^"]*', rf"\g<1>{HEAD_FONT}", xml)
    xml = re.sub(r'(<a:minorFont><a:latin typeface=")[^"]*', rf"\g<1>{BODY_FONT}", xml)
    scheme = {"dk1": TEXT, "lt1": WHITE, "dk2": INK, "lt2": SOFT, "accent1": GREEN, "accent2": MID,
              "accent3": AMBER, "accent4": RED, "accent5": MUTED, "accent6": PALE,
              "hlink": MID, "folHlink": MUTED}
    for name, val in scheme.items():
        xml = re.sub(rf"<a:{name}>.*?</a:{name}>", f'<a:{name}><a:srgbClr val="{val}"/></a:{name}>', xml,
                     flags=re.S)
    xml = re.sub(r'<a:clrScheme name="[^"]*"', '<a:clrScheme name="Brokerage"', xml)
    part._blob = xml.encode("utf-8")


def new_slide(title: str, dark: bool = False, title_color: str | None = None):
    s = prs.slides.add_slide(LAYOUT)
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = rgb(INK if dark else WHITE)
    t = s.shapes.title
    t.left, t.top, t.width, t.height = Inches(M), Inches(TITLE_Y), Inches(CW), Inches(TITLE_H)
    tf = t.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    for side in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(tf, side, 0)
    tf.text = title
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.LEFT
    r = p.runs[0]
    r.font.name, r.font.size, r.font.bold = HEAD_FONT, Pt(34), True
    r.font.color.rgb = rgb(title_color or (WHITE if dark else GREEN))
    return s


def text(slide, x, y, w, h, paras, *, size=16, color=TEXT, font=BODY_FONT, bold=False,
         align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, space_after=6, line=1.0, name=None):
    """paras: list of paragraphs; a paragraph is a str or a list of (text, opts) runs."""
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        box.name = name
    tf = box.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.vertical_anchor = anchor
    for side in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(tf, side, 0)
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(space_after)
        p.line_spacing = line
        runs = [(para, {})] if isinstance(para, str) else para
        for txt, o in runs:
            r = p.add_run()
            r.text = txt
            f = r.font
            f.name = o.get("font", font)
            f.size = Pt(o.get("size", size))
            f.bold = o.get("bold", bold)
            f.italic = o.get("italic", False)
            f.color.rgb = rgb(o.get("color", color))
    return box


def card(slide, x, y, w, h, fill=SOFT, radius=0.06, name=None):
    shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.adjustments[0] = radius
    shp.fill.solid()
    shp.fill.fore_color.rgb = rgb(fill)
    shp.line.fill.background()
    shp.shadow.inherit = False
    if name:
        shp.name = name
    return shp


def rect(slide, x, y, w, h, fill, name=None):
    shp = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.fill.solid()
    shp.fill.fore_color.rgb = rgb(fill)
    shp.line.fill.background()
    shp.shadow.inherit = False
    if name:
        shp.name = name
    return shp


def badge(slide, x, y, d, label, fill=GREEN, color=WHITE, size=16):
    """The deck's motif: a solid circle with a number or short label."""
    c = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(d), Inches(d))
    c.fill.solid()
    c.fill.fore_color.rgb = rgb(fill)
    c.line.fill.background()
    c.shadow.inherit = False
    tf = c.text_frame
    for side in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(tf, side, 0)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = label
    r.font.name, r.font.size, r.font.bold = BODY_FONT, Pt(size), True
    r.font.color.rgb = rgb(color)
    c.name = f"Badge {label}"
    return c


def table(slide, x, y, w, header, rows, col_w, *, size=13, row_h=0.36, right=(), head_fill=MID,
          bold_rows=(), color_cells=None):
    shape = slide.shapes.add_table(len(rows) + 1, len(header), Inches(x), Inches(y), Inches(w),
                                   Inches(row_h * (len(rows) + 1)))
    tbl = shape.table
    tbl.first_row = True
    tbl.horz_banding = False
    for i, cw in enumerate(col_w):
        tbl.columns[i].width = Inches(cw)
    for r_i in range(len(rows) + 1):
        tbl.rows[r_i].height = Inches(row_h)
    for r_i, row in enumerate([header] + rows):
        for c_i, val in enumerate(row):
            cell = tbl.cell(r_i, c_i)
            cell.fill.solid()
            cell.fill.fore_color.rgb = rgb(head_fill if r_i == 0 else (WHITE if r_i % 2 else SOFT2))
            cell.margin_left = cell.margin_right = Inches(0.08)
            cell.margin_top = cell.margin_bottom = Inches(0.03)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = cell.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.RIGHT if c_i in right else PP_ALIGN.LEFT
            r = p.add_run()
            r.text = val
            f = r.font
            f.name, f.size = BODY_FONT, Pt(size)
            f.bold = r_i == 0 or (r_i - 1) in bold_rows
            col = WHITE if r_i == 0 else TEXT
            if color_cells and r_i > 0 and (r_i - 1, c_i) in color_cells:
                col = color_cells[(r_i - 1, c_i)]
            f.color.rgb = rgb(col)
    return shape


def notes(slide, txt: str) -> None:
    slide.notes_slide.notes_text_frame.text = " ".join(txt.split())


set_theme()

# ===========================================================================
# 1. Title
s = new_slide("An Online Brokerage Database", dark=True)
s.shapes.title.top, s.shapes.title.height = Inches(1.75), Inches(1.9)
s.shapes.title.width = Inches(6.6)
s.shapes.title.text_frame.paragraphs[0].runs[0].font.size = Pt(48)
s.shapes.title.text_frame.vertical_anchor = MSO_ANCHOR.BOTTOM
text(s, M, 1.1, 6.6, 0.4, ["CIS 421 DATABASE MANAGEMENT SYSTEMS  |  FALL 2026"], size=14, bold=True, color=AMBER)
text(s, M, 3.8, 6.6, 0.9, ["Assignment 3: relational design and implementation in MySQL 8.4"], size=20, color=PALE)
text(s, M, 4.85, 6.6, 1.0, [[("Group members", {"bold": True, "color": AMBER, "size": 14})],
                             "Sadeq Shryim, [Member 2], [Member 3],", "[Member 4], [Member 5]"],
     size=16, color=WHITE, space_after=2)
text(s, M, 6.55, 6.6, 0.4, ["University of Michigan-Dearborn  |  December 1, 2026"], size=13, color=PALE)

# Candlestick chart drawn from the sample data (AAPL, 10 trading days).
prices = [r for r in records(*split_tables(read("results/instance/daily_price.txt"))[0]) if r["Ticker"] == "AAPL"]
lo = min(float(r["LowPrice"]) for r in prices)
hi = max(float(r["HighPrice"]) for r in prices)
cx0, cy0, cw_, ch_ = 7.75, 1.35, 4.95, 4.6
card(s, cx0 - 0.3, cy0 - 0.3, cw_ + 0.6, ch_ + 1.05, fill=CARD_DARK, radius=0.04, name="Chart panel")
step = cw_ / len(prices)


def ypos(v: float) -> float:
    return cy0 + (hi - v) / (hi - lo) * ch_


for i, r in enumerate(prices):
    o, h, l_, c = (float(r[k]) for k in ("OpenPrice", "HighPrice", "LowPrice", "ClosePrice"))
    xc = cx0 + step * (i + 0.5)
    col = "4CC38A" if c >= o else AMBER
    rect(s, xc - 0.015, ypos(h), 0.03, max(ypos(l_) - ypos(h), 0.02), col, name=f"Wick {r['TradeDate']}")
    top, bot = ypos(max(o, c)), ypos(min(o, c))
    rect(s, xc - 0.16, top, 0.32, max(bot - top, 0.04), col, name=f"Candle {r['TradeDate']}")
text(s, cx0, cy0 + ch_ + 0.2, cw_, 0.35,
     ["AAPL daily prices, Nov 9 to Nov 20, 2026 (illustrative sample data)"],
     size=11, color=PALE, align=PP_ALIGN.CENTER)
notes(s, """Good morning. We are presenting Assignment 3: a relational database for an online,
commission-free brokerage, similar to Robinhood. We designed it from requirements to an ER diagram in Chen
notation, mapped it to relations with the textbook algorithm, and implemented it in MySQL 8.4 with real
constraints, sample data and fifteen queries. The chart on the right is drawn from our own sample data:
ten trading days of Apple prices. All prices in the project are illustrative, and every result is computed
as of Friday, November 20, 2026, so the numbers never change. At the end we will run three queries live.""")

# ===========================================================================
# 2. What the database tracks
s = new_slide("What the brokerage database keeps track of")
items = [
    ("Customers and accounts",
     "Composite name and address, several phone numbers, referrals. Every account is a cash, margin or IRA account."),
    ("Securities and markets",
     "Stocks, ETFs and listed options on three exchanges, with daily prices, dividends and ETF holdings."),
    ("Orders and executions",
     "Market, limit and stop orders. Every execution (fill) is recorded, so partial fills are visible."),
    ("Holdings and watchlists",
     "Positions with quantity and average cost. Market value and profit are derived, never stored."),
]
for i, (h, d) in enumerate(items):
    y = TOP + 0.1 + i * 1.3
    badge(s, M, y, 0.6, str(i + 1))
    text(s, M + 0.85, y - 0.02, 6.1, 1.2, [[(h, {"bold": True, "size": 19, "color": GREEN})], d],
         size=15, color=TEXT, space_after=3)
stats = [(str(N_TABLES), "relations in MySQL 8.4"), (str(N_QUERIES), "queries and updates"),
         (f"{C_PASS}", f"constraint tests, {C_PASS} of {C_TOTAL} pass"),
         (f"{S_PASS}", f"security tests, {S_PASS} of {S_TOTAL} pass")]
gx, gy, gw, gh, gap = 7.75, TOP + 0.1, 2.35, 2.35, 0.28
for i, (num, lab) in enumerate(stats):
    x = gx + (i % 2) * (gw + gap)
    y = gy + (i // 2) * (gh + gap)
    card(s, x, y, gw, gh, name=f"Stat {lab}")
    text(s, x + 0.25, y + 0.3, gw - 0.5, 1.1, [num], font=HEAD_FONT, size=54, bold=True, color=GREEN)
    text(s, x + 0.25, y + 1.4, gw - 0.5, 0.8, [lab], size=15, color=MUTED)
notes(s, """Here is what the database stores. Customers have a composite name and address, can have
several phone numbers, and can refer other customers. Each customer owns accounts, and every account is
exactly one of cash, margin or IRA. The brokerage lists stocks, ETFs and options on three exchanges and
keeps their daily prices and dividends. Customers place market, limit and stop orders, and every
execution, called a fill, is recorded separately, which is how we can see partially filled orders. The
numbers on the right come straight from our build: eighteen relations, fifteen queries and updates, and
every constraint and security test passes on a clean rebuild.""")

# ===========================================================================
# 3. ER diagram
s = new_slide("Conceptual design: ER diagram in Chen notation")
img = ROOT / "diagrams" / "er_overview.png"
from PIL import Image  # noqa: E402

with Image.open(img) as im:
    iw, ih = im.size
max_h = SH - TOP - 0.45
pic_w = max_h * iw / ih
s.shapes.add_picture(str(img), Inches(M), Inches(TOP - 0.05), width=Inches(pic_w))
lx = M + pic_w + 0.35
lw = SW - M - lx
text(s, lx, TOP, lw, 0.4, [[("Notation", {"bold": True, "size": 18, "color": GREEN})]])
legend = [
    ("rect", "Entity type"), ("rect2", "Weak entity type"), ("dia", "Relationship type"),
    ("dia2", "Identifying relationship"), ("circ", "Disjoint specialization"), ("dbl", "Total participation"),
]
for i, (kind, lab) in enumerate(legend):
    y = TOP + 0.6 + i * 0.68
    x = lx
    if kind in ("rect", "rect2"):
        shp = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(0.62), Inches(0.38))
        shp.fill.background()
        shp.shadow.inherit = False
        shp.line.color.rgb, shp.line.width = rgb(TEXT), Pt(1.25)
        if kind == "rect2":
            inner = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x + 0.06), Inches(y + 0.06),
                                       Inches(0.50), Inches(0.26))
            inner.fill.background()
            inner.shadow.inherit = False
            inner.line.color.rgb, inner.line.width = rgb(TEXT), Pt(1.25)
    elif kind in ("dia", "dia2"):
        shp = s.shapes.add_shape(MSO_SHAPE.DIAMOND, Inches(x), Inches(y - 0.02), Inches(0.62), Inches(0.42))
        shp.fill.background()
        shp.shadow.inherit = False
        shp.line.color.rgb, shp.line.width = rgb(TEXT), Pt(1.25)
        if kind == "dia2":
            inner = s.shapes.add_shape(MSO_SHAPE.DIAMOND, Inches(x + 0.1), Inches(y + 0.05),
                                       Inches(0.42), Inches(0.28))
            inner.fill.background()
            inner.shadow.inherit = False
            inner.line.color.rgb, inner.line.width = rgb(TEXT), Pt(1.25)
    elif kind == "circ":
        shp = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x + 0.12), Inches(y - 0.02), Inches(0.4), Inches(0.4))
        shp.fill.background()
        shp.shadow.inherit = False
        shp.line.color.rgb, shp.line.width = rgb(TEXT), Pt(1.25)
        tf = shp.text_frame
        for side in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
            setattr(tf, side, 0)
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        r = p.add_run()
        r.text = "d"
        r.font.size, r.font.color.rgb, r.font.name = Pt(14), rgb(TEXT), BODY_FONT
    elif kind == "dbl":
        rect(s, x, y + 0.13, 0.62, 0.03, TEXT)
        rect(s, x, y + 0.23, 0.62, 0.03, TEXT)
    text(s, x + 0.8, y - 0.02, lw - 0.8, 0.45, [lab], size=14, color=TEXT, anchor=MSO_ANCHOR.MIDDLE)
text(s, lx, TOP + 4.75, lw, 0.75, ["Full diagram with every attribute: report Figure 1 (diagrams/er_chen.png)."],
     size=12, color=MUTED)
notes(s, """This is our ER diagram in Chen notation, shown here without attributes so it fits on a slide;
the report has the full version with every attribute. CUSTOMER owns ACCOUNT, one to many, with total
participation on the account side because every account needs an owner. REFERS is a recursive relationship
on CUSTOMER. Both ACCOUNT and SECURITY are specialized, shown by the circle with a d for disjoint, and the
double line means the specialization is total. The double rectangles are weak entities: daily prices,
dividends and fills. Position, watchlist and holds are many-to-many relationships with their own
attributes, and TRADE_ORDER in the middle is a ternary relationship, which I will explain next.""")

# ===========================================================================
# 4. Key modeling decisions
s = new_slide("Four modeling decisions that shape the schema")
cards4 = [
    ("Disjoint, total specializations",
     "ACCOUNT is CASH, MARGIN or IRA; SECURITY is STOCK, ETF or OPTION. A subclass row references "
     "(key, type) in its superclass, so MySQL rejects a row of the wrong type.",
     "AcctType GENERATED ALWAYS AS ('CASH')"),
    ("TRADE_ORDER is a reified ternary",
     "An order relates an account, a security and an exchange (M:N:P). It has its own key OrderID and is "
     "drawn as an associative entity, so it can own the weak entity FILL.",
     "FK to account, security, exchange"),
    ("Weak entities with partial keys",
     "DAILY_PRICE of SECURITY (TradeDate), DIVIDEND of STOCK (ExDate), FILL of TRADE_ORDER (FillNo). "
     "The primary key is the owner's key plus the partial key.",
     "PRIMARY KEY (OrderID, FillNo)"),
    ("Derived attributes are views",
     "Age, MarketValue, UnrealizedPL and PortfolioValue are computed from stored data at query time, so "
     "they never go stale when a price changes.",
     "CashBalance + SUM(MarketValue)"),
]
bw, bh, gx, gy = (CW - 0.35) / 2, 2.55, 0.35, 0.3
for i, (h, body, code) in enumerate(cards4):
    x = M + (i % 2) * (bw + gx)
    y = TOP + (i // 2) * (bh + gy)
    card(s, x, y, bw, bh, name=f"Decision {i + 1}")
    badge(s, x + 0.3, y + 0.28, 0.55, str(i + 1))
    text(s, x + 1.05, y + 0.3, bw - 1.3, 0.5, [[(h, {"bold": True, "size": 19, "color": GREEN})]],
         anchor=MSO_ANCHOR.MIDDLE)
    text(s, x + 1.05, y + 0.88, bw - 1.3, 1.15, [body], size=14, color=TEXT, line=1.05)
    text(s, x + 1.05, y + 2.0, bw - 1.3, 0.35, [code], font=MONO_FONT, size=13, color=MID)
notes(s, """These four decisions shape everything else. First, both specializations are disjoint and
total. We enforce disjointness in the DBMS itself: each subclass table stores its type as a generated
constant and references the pair key plus type in the superclass, so MySQL rejects, for example, margin
details for a cash account. Second, an order involves three participants, so it is a ternary relationship.
Because FILL must be owned by an entity, we reify the order into an associative entity with its own key.
Third, prices, dividends and fills are weak entities identified by their owner plus a partial key. And
fourth, every derived attribute is a view, so it can never disagree with the data.""")

# ===========================================================================
# 5. Mapping
s = new_slide(f"From ER diagram to {N_TABLES} relations")
steps = [
    ("1", "Regular entity types", "customer, account, exchange, security"),
    ("2", "Weak entity types", "daily_price, fill, dividend"),
    ("4", "Binary 1:N", "foreign keys for OWNS, REFERS, LISTED_ON, UNDERLYING"),
    ("5", "Binary M:N", "position, watchlist, etf_holding"),
    ("6", "Multivalued attribute", "customer_phone"),
    ("7", "Ternary relationship", "trade_order"),
    ("8A", "Specialization", "cash / margin / ira_account, stock, etf, option_contract"),
]
for i, (n, h, d) in enumerate(steps):
    y = TOP + i * 0.75
    badge(s, M, y, 0.55, n, size=14 if len(n) == 1 else 13)
    text(s, M + 0.8, y - 0.04, 2.6, 0.62, [[(h, {"bold": True, "color": GREEN})]], size=16,
         anchor=MSO_ANCHOR.MIDDLE)
    text(s, M + 3.45, y - 0.04, 4.0, 0.62, [d], size=14, color=TEXT, anchor=MSO_ANCHOR.MIDDLE)
text(s, M, TOP + 7 * 0.75 + 0.02, 7.4, 0.4,
     ["Steps of the Elmasri and Navathe mapping algorithm (step 3, binary 1:1, does not occur)."],
     size=12, color=MUTED)
rx, rw = 8.35, SW - M - 8.35
acts = [
    ("RESTRICT", RED, "History is never deleted",
     "trade_order, fill, daily_price, position, and account to customer"),
    ("CASCADE", MID, "The row is part of its owner",
     "customer_phone, subclass rows, dividend, watchlist, ETF side of holdings"),
    ("SET NULL", AMBER, "Optional link",
     "customer.ReferredBy when the referrer is deleted"),
]
for i, (k, col, h, d) in enumerate(acts):
    y = TOP + i * 1.78
    card(s, rx, y, rw, 1.58, name=f"Action {k}")
    text(s, rx + 0.3, y + 0.2, rw - 0.6, 0.4, [[(f"ON DELETE {k}", {"bold": True, "color": col, "font": MONO_FONT})]],
         size=15)
    text(s, rx + 0.3, y + 0.6, rw - 0.6, 0.95, [[(h, {"bold": True})], d], size=14, color=TEXT, space_after=2)
notes(s, f"""We mapped the diagram with the textbook algorithm. Step one gives the four regular entities,
step two the three weak entities, whose keys include the owner's key. One-to-many relationships become
foreign keys, many-to-many relationships become their own tables, the multivalued phone attribute gets
its own table, and the ternary order becomes trade_order with a foreign key to each participant. For the
specializations we used option 8A: one table for the superclass and one per subclass. That gives
{N_TABLES} relations. On the right is our rule for deletes: financial history is RESTRICT, rows that are
really part of their owner CASCADE, and the optional referral link is set to NULL.""")

# ===========================================================================
# 6. Integrity
s = new_slide("Integrity: the DBMS rejects bad data")
facts = [(str(N_CHECKS), "CHECK constraints"), (str(N_FKS), "foreign keys, each with an explicit ON DELETE"),
         (str(N_TRIGGERS), "triggers for rules that span rows"),
         (str(N_VERIFY), "verification queries that must return no rows")]
for i, (n, lab) in enumerate(facts):
    y = TOP + i * 1.32
    card(s, M, y, 3.95, 1.12, name=f"Fact {lab}")
    text(s, M + 0.25, y + 0.1, 1.25, 0.92, [n], font=HEAD_FONT, size=40, bold=True, color=GREEN,
         anchor=MSO_ANCHOR.MIDDLE)
    text(s, M + 1.5, y + 0.1, 2.3, 0.92, [lab], size=15, color=TEXT, anchor=MSO_ANCHOR.MIDDLE)
ex = [("T05", "Disjointness: account 1001 is a CASH account"),
      ("T18", "CHECK: a MARKET order cannot carry a LimitPrice"),
      ("T46", "Trigger: order 22 already has 65 of 100 shares filled")]
ex_x, ex_w = 4.9, SW - M - 4.9
for i, (tid, lab) in enumerate(ex):
    y = TOP + i * 1.78
    card(s, ex_x, y, ex_w, 1.62, fill=INK, radius=0.05, name=f"Example {tid}")
    _c, err = test_block(tid)
    sql_lines = wrap_sql(test_sql(tid), 80)
    text(s, ex_x + 0.25, y + 0.14, ex_w - 0.5, 0.3, [[(lab, {"bold": True, "color": AMBER})]], size=14)
    text(s, ex_x + 0.25, y + 0.5, ex_w - 0.5, 0.75, sql_lines, font=MONO_FONT, size=11, color=WHITE,
         space_after=0)
    ey = y + min(1.22, 0.62 + 0.19 * len(sql_lines) + 0.05)
    text(s, ex_x + 0.25, ey, ex_w - 0.5, 0.32, [short_error(err)], font=MONO_FONT, size=11,
         color="F08A7E", space_after=0)
notes(s, f"""The schema does not trust the data. There are {N_CHECKS} CHECK constraints, for example
non-negative cash, prices that are consistent with the day's high and low, trading only on weekdays, and
customers who are at least eighteen. All {N_FKS} foreign keys have an explicit delete rule. Rules that
involve several rows need triggers: a fill can never push an order above its quantity, and it cannot
happen before the order was placed. On the right are three real statements from our test file and the
exact errors MySQL returned. In total {C_PASS} of {C_TOTAL} constraint tests behave exactly as expected,
and each one runs in a transaction that is rolled back.""")

# ===========================================================================
# 7. Query highlights
s = new_slide("Query highlights")
q8 = records(*split_tables(read("results/Q08.txt"))[0])
q7 = records(*split_tables(read("results/Q07.txt"))[0])
q10 = records(*split_tables(read("results/Q10.txt"))[0])
via_only = sum(1 for r in q7 if float(r["DirectExp"]) == 0 and float(r["ViaEtfExp"]) > 0)
colw = (CW - 2 * 0.3) / 3
cols = [
    ("Q8", "Who holds every Technology stock?", "Division with a double NOT EXISTS",
     ["Acct", "Owner", "Type"], [[r["AcctNo"], f"{r['FirstName']} {r['LastName']}", r["AcctType"]] for r in q8],
     [0.7, 1.95, 1.05], (),
     "Accounts 1003 (no NVDA) and 1007 (no MSFT) are one stock short, so they drop out."),
    ("Q7", "Real exposure to NVDA", "UNION ALL of direct and via-ETF holdings, then GROUP BY",
     ["Acct", "Direct", "Via ETF", "Total"],
     [[r["AcctNo"], money(r["DirectExp"]), money(r["ViaEtfExp"]), money(r["TotalExp"])] for r in q7[:5]],
     [0.6, 1.05, 0.95, 1.1], (1, 2, 3),
     f"{via_only} of {len(q7)} accounts own NVDA only through ETFs."),
    ("Q10", "Which orders are only partly filled?", "Aggregation: order Qty vs SUM(FillQty)",
     ["Order", "Ticker", "Filled", "Status"],
     [[r["OrderID"], r["Ticker"], f"{qty(r['Filled'])} of {qty(r['Qty'])}", r["Status"].title()] for r in q10],
     [0.7, 0.8, 1.05, 1.15], (),
     f"Order 22 needed {q10[-1]['Fills']} executions at an average price of {q10[-1]['AvgPx']}."),
]
for i, (qid, h, con, hdr, rows, cw, right, take) in enumerate(cols):
    x = M + i * (colw + 0.3)
    card(s, x, TOP, colw, 5.4, name=f"Highlight {qid}")
    badge(s, x + 0.28, TOP + 0.28, 0.62, qid, size=15)
    text(s, x + 1.08, TOP + 0.26, colw - 1.3, 0.7, [[(h, {"bold": True, "color": GREEN})]], size=17,
         anchor=MSO_ANCHOR.MIDDLE, line=0.95)
    text(s, x + 0.28, TOP + 1.12, colw - 0.56, 0.62, [con], size=14, color=MUTED, line=1.0)
    tw = sum(cw)
    table(s, x + (colw - tw) / 2, TOP + 1.85, tw, hdr, rows, cw, size=13, row_h=0.37, right=right)
    ty = TOP + 1.85 + 0.37 * (len(rows) + 1) + 0.35
    text(s, x + 0.28, ty, colw - 0.56, 1.0, [take], size=14, color=TEXT, line=1.05)
notes(s, f"""Three of our fifteen queries. Query 8 is relational division: SQL has no divide operator, so
we ask for accounts where no Technology stock exists that the account does not hold. Only accounts 1002
and 1006 qualify; two others are each missing one stock. Query 7 looks through ETFs: holding SPY or QQQ
means owning a slice of NVIDIA. We union direct holdings with ETF value times the stock's weight, then
aggregate. {via_only} of the {len(q7)} accounts own NVIDIA only through ETFs. Query 10 compares each
order's quantity with the sum of its fills and finds the three partially filled orders, including one
that was later cancelled.""")

# ===========================================================================
# 8. Updates
s = new_slide("Updates that keep the data consistent")
q14 = split_tables(read("results/Q14.txt"))
pos_b, ord_b, px_b, pv_b = (records(*t) for t in q14[0:4])
upd = [records(*t)[0] for t in q14[4:7]]
pos_a, ord_a, px_a, pv_a = (records(*t) for t in q14[7:11])


def pick(rs, key, val):
    return next(r for r in rs if r[key] == val)


pb, pa = pick(pos_b, "AcctNo", "1006"), pick(pos_a, "AcctNo", "1006")
ob, oa = pick(ord_b, "OrderID", "9"), pick(ord_a, "OrderID", "9")
vb, va = pick(pv_b, "AcctNo", "1006"), pick(pv_a, "AcctNo", "1006")
lw8 = 7.55
card(s, M, TOP, lw8, 5.4, name="Split card")
badge(s, M + 0.28, TOP + 0.28, 0.62, "Q14", size=14)
text(s, M + 1.08, TOP + 0.26, lw8 - 1.3, 0.62, [[("2-for-1 split of MSFT in one transaction", {"bold": True,
                                                                                               "color": GREEN})]],
     size=18, anchor=MSO_ANCHOR.MIDDLE)
rows14 = [
    ["Account 1006 holding", f"{qty(pb['Qty'])} @ {pb['AvgCost'].rstrip('0').rstrip('.')}",
     f"{qty(pa['Qty'])} @ {pa['AvgCost'].rstrip('0').rstrip('.')}"],
    ["Cost basis, account 1006", money(pb["CostBasis"]), money(pa["CostBasis"])],
    ["Open buy limit order 9", f"{qty(ob['Qty'])} @ {ob['LimitPrice']}", f"{qty(oa['Qty'])} @ {oa['LimitPrice']}"],
    ["MSFT close, Nov 20", px_b[0]["ClosePrice"], px_a[0]["ClosePrice"]],
    ["Portfolio value, account 1006", money(vb["PortfolioValue"]), money(va["PortfolioValue"])],
]
table(s, M + 0.3, TOP + 1.15, lw8 - 0.6, ["", "Before", "After"], rows14, [3.25, 2.0, 2.0 - 0.05],
      size=14, row_h=0.46, right=(1, 2))
n_pos, n_ord, n_px = (u["rows_updated"] for u in upd)
text(s, M + 0.3, TOP + 4.15, lw8 - 0.6, 1.1,
     [f"Rows changed before COMMIT: {n_pos} positions, {n_ord} open orders, {n_px} daily prices. "
      "Value is unchanged apart from half-cent rounding of the adjusted prices."],
     size=14, color=TEXT, line=1.05)
q15 = split_tables(read("results/Q15.txt"))
b15, a15 = records(*q15[0]), records(*q15[-1])
n15 = records(*q15[1])[0]["rows_updated"]
cancelled = [r["OrderID"] for r, a in zip(b15, a15) if r["Status"] != a["Status"]]
stop_open = [a for a in a15 if a["Type"] == "STOP" and a["Status"] == "OPEN"]
rx8, rw8 = M + lw8 + 0.3, CW - lw8 - 0.3
card(s, rx8, TOP, rw8, 5.4, name="Stale orders card")
badge(s, rx8 + 0.28, TOP + 0.28, 0.62, "Q15", size=14)
text(s, rx8 + 1.08, TOP + 0.26, rw8 - 1.3, 0.62, [[("Cancel stale limit orders", {"bold": True, "color": GREEN})]],
     size=18, anchor=MSO_ANCHOR.MIDDLE)
text(s, rx8 + 0.3, TOP + 1.05, 1.3, 1.2, [n15], font=HEAD_FONT, size=60, bold=True, color=AMBER)
text(s, rx8 + 1.55, TOP + 1.25, rw8 - 1.85, 1.0,
     [f"orders cancelled ({', '.join(cancelled)})", "open LIMIT orders older than 7 days"],
     size=14, color=TEXT, space_after=4)
rows15 = [[a["OrderID"], a["Type"], a["Placed"][5:], a["Status"].title()]
          for a in sorted(a15, key=lambda r: int(r["OrderID"])) if a["OrderID"] in cancelled or a in stop_open]
table(s, rx8 + 0.3, TOP + 2.45, rw8 - 0.6, ["Order", "Type", "Placed", "After"], rows15,
      [0.75, 0.85, 0.95, rw8 - 0.6 - 2.55], size=14, row_h=0.42,
      color_cells={(i, 3): (MID if r[3] == "Open" else RED) for i, r in enumerate(rows15)})
text(s, rx8 + 0.3, TOP + 4.7, rw8 - 0.6, 0.6, ["Stop order 7 is just as old but is not a LIMIT order, so it stays open."],
     size=14, color=MUTED, line=1.0)
notes(s, f"""Two of our statements change data, and we show the rows before and after. Query 14 applies
a two-for-one split of Microsoft. Several tables must change together: holdings double and their average
cost halves, open orders double in quantity and halve in price, and the price history is split-adjusted.
We run all of it in one transaction, so either every change happens or none does. The check is that cost
basis stays exactly the same and the account value moves only by rounding cents. Query 15 cancels limit
orders that have been open for more than a week: {n15} rows change. The old stop order is deliberately
left alone, because the WHERE clause targets limit orders only.""")

# ===========================================================================
# 9. Security
s = new_slide("Security: least privilege by design")
roles = [
    ("brk_admin", "Schema owner", "DDL and DML on the brokerage database only. No GRANT option."),
    ("brk_app", "Application", "Places orders and records fills. Can never delete orders, fills or prices."),
    ("brk_analyst", "Reporting", "SELECT on every table and view, nothing else."),
    ("brk_demo", "Live demo", "SELECT on two views and three tables; customer and account limited to a few columns."),
]
for i, (u, r_, d) in enumerate(roles):
    y = TOP + i * 1.32
    card(s, M, y, 7.3, 1.15, name=f"Role {u}")
    text(s, M + 0.3, y + 0.12, 2.3, 0.92, [[(u, {"font": MONO_FONT, "bold": True, "color": GREEN, "size": 16})],
                                          [(r_, {"color": MUTED, "size": 14})]], space_after=2,
         anchor=MSO_ANCHOR.MIDDLE)
    text(s, M + 2.6, y + 0.12, 4.5, 0.92, [d], size=14, color=TEXT, anchor=MSO_ANCHOR.MIDDLE, line=1.05)
sx, sw_ = M + 7.3 + 0.4, CW - 7.3 - 0.4
checks = ["Server port bound to 127.0.0.1 only",
          "root exists only inside the container; root over TCP is refused (error 1045)",
          "Random passwords in a gitignored .env, never on a command line",
          "gitleaks scans every commit for secrets"]
for i, c in enumerate(checks):
    y = TOP + i * 0.98
    badge(s, sx, y + 0.185, 0.48, str(i + 1), fill=MID, size=14)
    text(s, sx + 0.7, y, sw_ - 0.7, 0.85, [c], size=15, color=TEXT, anchor=MSO_ANCHOR.MIDDLE, line=1.0)
card(s, sx, TOP + 4.05, sw_, 1.27, fill=GREEN, name="Security tests")
text(s, sx + 0.3, TOP + 4.12, 2.3, 1.1, [f"{S_PASS}/{S_TOTAL}"], font=HEAD_FONT, size=40, bold=True, color=WHITE,
     anchor=MSO_ANCHOR.MIDDLE)
text(s, sx + 2.45, TOP + 4.12, sw_ - 2.65, 1.1, ["privilege tests pass, run as each user"], size=15, color=WHITE,
     anchor=MSO_ANCHOR.MIDDLE)
notes(s, f"""Security is built in, not added later. Privileges are granted to roles, and four login
accounts each get one role. The admin owns the schema but cannot grant privileges. The application can
place orders and record fills but can never delete financial history. The analyst can only read. The demo
account, which we will use in a minute, can read only what the demo needs. It reads portfolio values
through two views that run with the owner's rights, so it never touches the price tables, and it sees only
names on the customer table and no balances on the account table. The server is reachable only from this
laptop, root cannot log in over the network, passwords are random and never committed, and every commit is
scanned for secrets. {S_PASS} of {S_TOTAL} security tests prove these claims.""")

# ===========================================================================
# 10. Live demo
s = new_slide("Live demo, then questions", dark=True)
demos = [
    ("1", "demo1_portfolio_value.sql", "Q3: portfolio value of every account", "A view computes the derived "
     "attribute PortfolioValue from the latest prices"),
    ("2", "demo2_etf_lookthrough.sql", "Q7: real exposure to NVIDIA", "Direct shares plus the NVIDIA slice of "
     "every ETF held"),
    ("3", "demo3_division.sql", "Q8: accounts holding every Technology stock", "Relational division with a "
     "double NOT EXISTS"),
]
dw = (CW - 2 * 0.3) / 3
for i, (n, f, h, d) in enumerate(demos):
    x = M + i * (dw + 0.3)
    card(s, x, TOP + 0.1, dw, 3.6, fill=CARD_DARK, name=f"Demo {n}")
    badge(s, x + 0.3, TOP + 0.4, 0.62, n, fill=AMBER, color=INK, size=18)
    text(s, x + 0.3, TOP + 1.25, dw - 0.6, 0.85, [[(h, {"bold": True, "color": WHITE})]], size=18, line=1.0)
    text(s, x + 0.3, TOP + 2.15, dw - 0.6, 0.8, [d], size=15, color=PALE, line=1.05)
    text(s, x + 0.3, TOP + 3.1, dw - 0.6, 0.4, [f], font=MONO_FONT, size=13, color=AMBER)
text(s, M, TOP + 4.15, CW, 0.5,
     [[("Run as brk_demo, a SELECT-only account.  ", {"color": WHITE}),
       ("Output matches results/Q03, Q07 and Q08 in the report.", {"color": PALE})]], size=16)
text(s, M, TOP + 4.75, CW, 0.5, ["Thank you. Questions?"], font=HEAD_FONT, size=26, bold=True, color=AMBER)
notes(s, """Now the live demo. Before class we ran bash scripts/reset_db.sh, which rebuilds the database
from scratch so the output matches the report exactly. We log in as brk_demo, the read-only account, either
in MySQL Workbench or with docker compose exec, and run the three files in the sql/demo folder. First, the
portfolio value view: every account's cash plus the market value of its holdings, with Elena Kowalski's
margin account on top. Second, NVIDIA exposure including shares held inside ETFs. Third, the division
query, which returns exactly two accounts. Step-by-step instructions and a cheat sheet of trading terms are
in DEMO.md in the repository. Thank you, we are happy to take questions.""")

# ===========================================================================
prs.core_properties.title = "An Online Brokerage Database"
prs.core_properties.subject = "CIS 421 Assignment 3"
prs.core_properties.author = "Sadeq Shryim and group"
prs.core_properties.last_modified_by = "Sadeq Shryim"
prs.core_properties.comments = ""
prs.save(str(OUT))
print(f"wrote {OUT.relative_to(ROOT)} ({len(prs.slides)} slides)")


def export_png(out_dir: Path) -> None:
    import win32com.client

    out_dir.mkdir(parents=True, exist_ok=True)
    app = win32com.client.Dispatch("PowerPoint.Application")
    pres = app.Presentations.Open(str(OUT), ReadOnly=True, Untitled=False, WithWindow=False)
    try:
        for i in range(1, pres.Slides.Count + 1):
            pres.Slides(i).Export(str(out_dir / f"slide{i:02d}.png"), "PNG", 1920, 1080)
    finally:
        pres.Close()
        if app.Presentations.Count == 0:
            app.Quit()
    print(f"exported PNGs to {out_dir}")


if "--png" in sys.argv:
    export_png(Path(sys.argv[sys.argv.index("--png") + 1]).resolve())
