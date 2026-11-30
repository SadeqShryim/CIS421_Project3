"""Generate the Chen-notation ER diagrams for the brokerage database.

Writes two Graphviz sources next to this file:
  er_chen.dot      complete diagram, every attribute
  er_overview.dot  entities, relationships, specializations only (for slides)

Positions are chosen by hand (inches, y grows upward) and rendered with
`neato -n2`, so the layout is fixed and reproducible. Edges are straight
lines, as in the textbook figures. Edit the coordinates here, then run:
  python diagrams/gen_er.py && bash scripts/render_diagrams.sh
"""
from __future__ import annotations

from pathlib import Path

HERE = Path(__file__).resolve().parent
PT = 72.0  # points per inch

# ---------------------------------------------------------------- model
# kind: entity | weak | rel | ident | assoc | spec | subpt | role
NODES: dict[str, dict] = {}
# attribute nodes: id -> (owner, label, style, x, y)
ATTRS: dict[str, tuple] = {}
# edges: (a, b, opts)
EDGES: list[tuple[str, str, dict]] = []


def ent(nid, label, x, y, weak=False):
    NODES[nid] = dict(kind="weak" if weak else "entity", label=label, x=x, y=y)


def rel(nid, label, x, y, ident=False):
    NODES[nid] = dict(kind="ident" if ident else "rel", label=label, x=x, y=y)


def attr(nid, owner, label, x, y, style="plain"):
    """style: plain | key | partial | multi | derived"""
    ATTRS[nid] = (owner, label, style, x, y)


def link(a, b, card=None, total=False, **opts):
    o = dict(opts)
    if card:
        o["card"] = card
    if total:
        o["total"] = True
    EDGES.append((a, b, o))


def spec(nid, superclass, x, y, defining, subclasses, label_at):
    """Disjoint (d), total specialization: double line from the superclass,
    defining attribute written next to that line (label_at), subset mark
    midway to each subclass."""
    NODES[nid] = dict(kind="spec", label="d", x=x, y=y)
    link(superclass, nid, total=True)
    NODES[nid + "_deflabel"] = dict(kind="role", label=defining, x=label_at[0], y=label_at[1])
    for sub in subclasses:
        sx, sy = NODES[sub]["x"], NODES[sub]["y"]
        pid = f"{nid}_{sub}_pt"
        NODES[pid] = dict(kind="subpt", label="", x=(x + sx) / 2, y=(y + sy) / 2)
        EDGES.append((nid, pid, {"subset": True}))
        EDGES.append((pid, sub, {}))


def role(nid, text, x, y, big_at=None):
    """Free-standing text (role names). big_at: position used in the overview,
    whose larger font needs a little more room."""
    NODES[nid] = dict(kind="role", label=text, x=x, y=y, big_at=big_at)


# ================================================================ layout
# ---------------------------------------------------------- CUSTOMER
ent("CUSTOMER", "CUSTOMER", 3.5, 9.3)
attr("c_id", "CUSTOMER", "CustID", 2.35, 10.4, "key")
attr("c_name", "CUSTOMER", "Name", 1.15, 10.35)
attr("c_first", "c_name", "First", 0.55, 11.15)
attr("c_last", "c_name", "Last", 1.4, 11.2)
attr("c_addr", "CUSTOMER", "Address", 3.55, 10.5)
attr("c_street", "c_addr", "Street", 2.4, 11.2)
attr("c_city", "c_addr", "City", 3.2, 11.25)
attr("c_state", "c_addr", "State", 4.0, 11.25)
attr("c_zip", "c_addr", "Zip", 4.75, 11.2)
attr("c_email", "CUSTOMER", "Email", 4.85, 10.4)
attr("c_phone", "CUSTOMER", "Phone", 5.85, 9.95, "multi")
attr("c_dob", "CUSTOMER", "DOB", 5.8, 8.7)
attr("c_join", "CUSTOMER", "JoinDate", 5.05, 8.2)
attr("c_age", "CUSTOMER", "Age", 4.3, 7.85, "derived")

rel("REFERS", "REFERS", 1.15, 8.95)
link("CUSTOMER", "REFERS", tailport="nw", headport="n")
link("CUSTOMER", "REFERS", tailport="sw", headport="s")
role("role_referrer", "referrer  1", 2.05, 9.62, big_at=(1.95, 9.78))
role("role_referred", "referred  M", 2.1, 8.68, big_at=(2.05, 8.5))

rel("OWNS", "OWNS", 3.5, 7.6)
link("CUSTOMER", "OWNS", "1")

# ----------------------------------------------------------- ACCOUNT
ent("ACCOUNT", "ACCOUNT", 3.5, 6.25)
link("OWNS", "ACCOUNT", "M", total=True)
attr("a_no", "ACCOUNT", "AcctNo", 2.05, 6.95, "key")
attr("a_open", "ACCOUNT", "OpenDate", 1.4, 6.4)
attr("a_cash", "ACCOUNT", "CashBalance", 1.45, 5.8)
attr("a_status", "ACCOUNT", "Status", 1.95, 5.3)
attr("a_type", "ACCOUNT", "AcctType", 2.55, 4.85)
attr("a_pv", "ACCOUNT", "PortfolioValue", 5.0, 6.95, "derived")

ent("CASH_ACCOUNT", "CASH", 1.0, 3.25)
ent("MARGIN_ACCOUNT", "MARGIN", 3.3, 3.25)
ent("IRA_ACCOUNT", "IRA", 5.45, 3.25)
spec("acct_d", "ACCOUNT", 3.5, 4.75, "AcctType",
     ["CASH_ACCOUNT", "MARGIN_ACCOUNT", "IRA_ACCOUNT"], label_at=(4.05, 5.5))
attr("cash_settle", "CASH_ACCOUNT", "SettlementDays", 1.0, 2.35)
attr("mrg_limit", "MARGIN_ACCOUNT", "MarginLimit", 2.75, 2.35)
attr("mrg_rate", "MARGIN_ACCOUNT", "InterestRate", 3.9, 1.85)
attr("ira_type", "IRA_ACCOUNT", "IRAType", 5.05, 2.35)
attr("ira_limit", "IRA_ACCOUNT", "ContributionLimit", 5.95, 1.85)

# ---------------------------------------------------------- WATCHLIST
rel("WATCHLIST", "WATCHLIST", 8.2, 9.3)
link("CUSTOMER", "WATCHLIST", "M")
attr("w_added", "WATCHLIST", "AddedAt", 8.2, 10.1)

# ----------------------------------------------------------- POSITION
rel("POSITION", "POSITION", 8.2, 6.25)
link("ACCOUNT", "POSITION", "M")
attr("p_qty", "POSITION", "Qty", 6.75, 6.95)
attr("p_cost", "POSITION", "AvgCost", 7.5, 7.45)
attr("p_mv", "POSITION", "MarketValue", 8.9, 7.5, "derived")
attr("p_pl", "POSITION", "UnrealizedPL", 10.0, 7.0, "derived")

# -------------------------------------------------------- TRADE_ORDER
NODES["TRADE_ORDER"] = dict(kind="assoc", label="TRADE_ORDER", x=8.2, y=4.1)
link("ACCOUNT", "TRADE_ORDER", "M")
attr("o_id", "TRADE_ORDER", "OrderID", 6.5, 4.45, "key")
attr("o_side", "TRADE_ORDER", "Side", 6.4, 3.9)
attr("o_type", "TRADE_ORDER", "OrderType", 6.75, 3.35)
attr("o_limit", "TRADE_ORDER", "LimitPrice", 10.3, 4.62)
attr("o_placed", "TRADE_ORDER", "PlacedAt", 10.4, 4.12)
attr("o_qty", "TRADE_ORDER", "Qty", 10.25, 3.62)
attr("o_status", "TRADE_ORDER", "Status", 9.95, 3.15)

rel("ORDER_FILL", "ORDER_FILL", 8.2, 2.6, ident=True)
link("TRADE_ORDER", "ORDER_FILL", "1")
ent("FILL", "FILL", 8.2, 1.45, weak=True)
link("ORDER_FILL", "FILL", "N", total=True)
attr("f_no", "FILL", "FillNo", 6.75, 0.85, "partial")
attr("f_qty", "FILL", "FillQty", 7.6, 0.45)
attr("f_price", "FILL", "FillPrice", 8.6, 0.45)
attr("f_at", "FILL", "FilledAt", 9.45, 0.85)

# ----------------------------------------------------------- EXCHANGE
ent("EXCHANGE", "EXCHANGE", 11.0, 1.75)
link("TRADE_ORDER", "EXCHANGE", "P")
attr("x_code", "EXCHANGE", "ExchCode", 10.55, 0.7, "key")
attr("x_name", "EXCHANGE", "Name", 11.45, 0.4)
attr("x_ctry", "EXCHANGE", "Country", 12.3, 0.75)
attr("x_tz", "EXCHANGE", "TimeZone", 12.5, 1.35)

# ----------------------------------------------------------- SECURITY
ent("SECURITY", "SECURITY", 12.2, 6.6)
link("POSITION", "SECURITY", "N")
link("WATCHLIST", "SECURITY", "N")
link("TRADE_ORDER", "SECURITY", "N")
attr("s_tick", "SECURITY", "Ticker", 13.1, 7.6, "key")
attr("s_name", "SECURITY", "Name", 13.85, 7.2)
attr("s_type", "SECURITY", "SecType", 14.05, 6.65)

rel("LISTED_ON", "LISTED_ON", 11.8, 4.3)
link("SECURITY", "LISTED_ON", "M", total=True)
link("LISTED_ON", "EXCHANGE", "1")

rel("PRICE_OF", "PRICE_OF", 12.2, 8.15, ident=True)
link("SECURITY", "PRICE_OF", "1")
ent("DAILY_PRICE", "DAILY_PRICE", 12.2, 9.45, weak=True)
link("PRICE_OF", "DAILY_PRICE", "N", total=True)
attr("dp_date", "DAILY_PRICE", "TradeDate", 10.65, 9.95, "partial")
attr("dp_open", "DAILY_PRICE", "Open", 11.0, 10.6)
attr("dp_high", "DAILY_PRICE", "High", 11.85, 10.95)
attr("dp_low", "DAILY_PRICE", "Low", 12.6, 10.95)
attr("dp_close", "DAILY_PRICE", "Close", 13.4, 10.6)
attr("dp_vol", "DAILY_PRICE", "Volume", 13.8, 9.95)

ent("ETF", "ETF", 12.75, 3.6)
ent("STOCK", "STOCK", 14.6, 3.1)
ent("OPTION_CONTRACT", "OPTION_CONTRACT", 16.7, 5.35)
spec("sec_d", "SECURITY", 14.0, 5.35, "SecType", ["ETF", "STOCK", "OPTION_CONTRACT"],
     label_at=(13.05, 5.62))

attr("etf_issuer", "ETF", "Issuer", 12.05, 2.95)
attr("etf_expense", "ETF", "ExpenseRatio", 12.15, 2.35)
attr("st_sector", "STOCK", "Sector", 15.85, 2.65)
attr("st_shares", "STOCK", "SharesOutstanding", 16.35, 2.05)
attr("op_type", "OPTION_CONTRACT", "OptType", 15.85, 6.2)
attr("op_strike", "OPTION_CONTRACT", "Strike", 16.75, 6.35)
attr("op_exp", "OPTION_CONTRACT", "Expiration", 17.65, 6.2)

rel("HOLDS", "HOLDS", 13.65, 2.5)
link("ETF", "HOLDS", "M")
link("HOLDS", "STOCK", "N")
attr("h_weight", "HOLDS", "Weight", 13.2, 1.8)

rel("UNDERLYING", "UNDERLYING", 16.7, 4.0)
link("OPTION_CONTRACT", "UNDERLYING", "M", total=True)
link("UNDERLYING", "STOCK", "1")

rel("PAYS", "PAYS", 14.6, 1.85, ident=True)
link("STOCK", "PAYS", "1")
ent("DIVIDEND", "DIVIDEND", 14.6, 0.8, weak=True)
link("PAYS", "DIVIDEND", "N", total=True)
attr("dv_ex", "DIVIDEND", "ExDate", 13.35, 0.45, "partial")
attr("dv_pay", "DIVIDEND", "PayDate", 14.6, 0.1)
attr("dv_amt", "DIVIDEND", "AmountPerShare", 16.3, 0.55)

# composite attribute links (component -> composite) and owner links
for aid, (owner, *_rest) in ATTRS.items():
    link(owner, aid)


# ================================================================ output
FONT = "DejaVu Sans"


def q(s: str) -> str:
    return '"' + s.replace('"', r'\"') + '"'


def pos(x, y, scale=1.0):
    return f'"{x * scale * PT:.1f},{y * scale * PT:.1f}!"'


def attr_label(label, style):
    if style == "key":
        return f"<<U>{label}</U>>"
    if style == "partial":
        return ('<<TABLE BORDER="0" CELLBORDER="0" CELLPADDING="0" CELLSPACING="0">'
                f'<TR><TD BORDER="1" SIDES="B" STYLE="dashed">{label}</TD></TR></TABLE>>')
    return q(label)


def node_line(nid, n, scale, big):
    k = n["kind"]
    x, y = n["big_at"] if big and n.get("big_at") else (n["x"], n["y"])
    p = pos(x, y, scale)
    ef = 17 if big else 13
    rf = 14 if big else 11
    if k in ("entity", "weak"):
        extra = ", peripheries=2" if k == "weak" else ""
        return (f'  {nid} [shape=box, label=<<B>{n["label"]}</B>>, fontsize={ef}, '
                f'penwidth=1.5, margin="0.10,0.05"{extra}, pos={p}];')
    if k in ("rel", "ident"):
        extra = ", peripheries=2" if k == "ident" else ""
        return (f'  {nid} [shape=diamond, label={q(n["label"])}, fontsize={rf}, '
                f'margin="0.02,0.01", height={0.62 if big else 0.5}{extra}, pos={p}];')
    if k == "assoc":
        w, h = (2.5, 1.0) if big else (2.05, 0.8)
        return (f'  {nid} [shape=box, label="", fixedsize=true, width={w}, height={h}, '
                f'penwidth=1.5, pos={p}];\n'
                f'  {nid}_diamond [shape=diamond, label=<<B>{n["label"]}</B>>, fontsize={rf}, '
                f'fixedsize=true, width={w - 0.18:.2f}, height={h - 0.12:.2f}, pos={p}];')
    if k == "spec":
        return (f'  {nid} [shape=circle, label="d", fontsize={ef}, fixedsize=true, '
                f'width={0.45 if big else 0.36}, pos={p}];')
    if k == "subpt":
        return f'  {nid} [shape=point, width=0.01, height=0.01, style=invis, pos={p}];'
    if k == "role":
        return (f'  {nid} [shape=plaintext, label={q(n["label"])}, fontsize={16 if big else 12}, '
                f'margin=0, width=0, height=0, pos={p}];')
    raise ValueError(k)


def edge_line(a, b, o, big):
    attrs = []
    ta = a + (":" + o["tailport"] if "tailport" in o else "")
    hb = b + (":" + o["headport"] if "headport" in o else "")
    if o.get("total"):
        attrs.append('color="black:invis:black"')
    if "card" in o:
        attrs.append(f'label=" {o["card"]} "')
    if o.get("subset"):
        attrs.append(f"dir=forward, arrowhead=curve, arrowsize={1.6 if big else 1.3}")
    return f"  {ta} -- {hb}" + (f" [{', '.join(attrs)}]" if attrs else "") + ";"


HEADER = """// engine: neato -n2
// GENERATED by diagrams/gen_er.py. Edit the generator, not this file.
//
// Chen notation (Elmasri/Navathe):
//   entity: rectangle             weak entity: double rectangle
//   relationship: diamond         identifying relationship: double diamond
//   attribute: oval               key: underlined     partial key: dashed underline
//   multivalued: double oval      derived: dashed oval
//   composite: oval connected to its component ovals
//   total participation: double line      partial participation: single line
//   specialization: circle "d" (disjoint); double line from the superclass
//     (total); defining attribute written on that line; subset mark (cup
//     opening toward the superclass) on each line to a subclass
//   TRADE_ORDER: reified ternary relationship (associative entity), drawn as a
//     diamond inside a rectangle (docs/DECISIONS.md D-14)
"""


def write(path: Path, title: str, with_attrs: bool, scale: float, big: bool):
    out = [HEADER, "graph ER {"]
    out.append(f'  graph [splines=line, outputorder=edgesfirst, pad=0.25, '
               f'fontname="{FONT}", fontsize={26 if big else 20}, labelloc=t, '
               f'label=<<B>{title}</B>>];')
    out.append(f'  node [fontname="{FONT}"];')
    out.append(f'  edge [fontname="{FONT}", fontsize={16 if big else 12}, penwidth=1.1];')
    out.append("")
    for nid, n in NODES.items():
        out.append(node_line(nid, n, scale, big))
    if with_attrs:
        out.append("")
        out.append(f'  node [shape=ellipse, fontsize=11, height=0.3, width=0.5, margin="0.06,0.02"];')
        for aid, (owner, label, style, x, y) in ATTRS.items():
            extra = ""
            if style == "multi":
                extra = ", peripheries=2"
            elif style == "derived":
                extra = ", style=dashed"
            out.append(f"  {aid} [label={attr_label(label, style)}{extra}, pos={pos(x, y, scale)}];")
    out.append("")
    for a, b, o in EDGES:
        if not with_attrs and (a in ATTRS or b in ATTRS):
            continue
        out.append(edge_line(a, b, o, big))
    out.append("}")
    path.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    write(HERE / "er_chen.dot", "Online Brokerage: ER Diagram (Chen notation)",
          with_attrs=True, scale=1.0, big=False)
    write(HERE / "er_overview.dot", "Online Brokerage: ER Overview (attributes omitted)",
          with_attrs=False, scale=1.0, big=True)
    print("wrote er_chen.dot, er_overview.dot")
