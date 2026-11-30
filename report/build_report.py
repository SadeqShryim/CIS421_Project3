#!/usr/bin/env python3
"""Build report/report.docx (and report/report.pdf through Microsoft Word).

    .venv/Scripts/python report/build_report.py          # docx + pdf
    .venv/Scripts/python report/build_report.py --no-pdf # docx only

Everything is assembled from files in the repository, so the report always
matches the code and the latest run of scripts/run_all.sh:
  docs/requirements.md, docs/mapping.md, docs/security.md, report/content/*.md,
  diagrams/*.png, sql/*.sql, results/instance/*.txt, results/verbose/QNN.txt,
  results/constraint_tests.txt, results/security_tests.txt
Run scripts/run_all.sh first.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT_DOCX = ROOT / "report" / "report.docx"
OUT_PDF = ROOT / "report" / "report.pdf"
CONTENT = ROOT / "report" / "content"

BODY_FONT = "Calibri"
MONO_FONT = "Consolas"
HEAD_COLOR = RGBColor(0x1F, 0x3A, 0x5F)
GRAY_FILL = "F2F2F2"
HEAD_FILL = "D9E2F3"

MEMBERS = ["Sadeq Shryim", "[Member 2]", "[Member 3]", "[Member 4]", "[Member 5]"]


def read(rel: str) -> str:
    p = ROOT / rel
    if not p.exists():
        sys.exit(f"missing input: {rel} (run scripts/run_all.sh first)")
    return p.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Low-level formatting helpers
def shade(element, fill: str) -> None:
    """Background shading for a paragraph (pPr) or table cell (tcPr)."""
    pr = element.get_or_add_pPr() if hasattr(element, "get_or_add_pPr") else element.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    pr.append(shd)


def add_field(paragraph, instr: str) -> None:
    run = paragraph.add_run()
    for kind, text in (("begin", None), (None, instr), ("separate", None), (None, "1"), ("end", None)):
        if kind:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), kind)
        else:
            el = OxmlElement("w:instrText" if text == instr else "w:t")
            el.set(qn("xml:space"), "preserve")
            el.text = text
        run._r.append(el)


def keep_with_next(paragraph) -> None:
    paragraph.paragraph_format.keep_with_next = True


def set_repeat_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:tblHeader")
    el.set(qn("w:val"), "true")
    tr_pr.append(el)


def no_split(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:cantSplit")
    el.set(qn("w:val"), "true")
    tr_pr.append(el)


def set_cell_margins(table, left=60, right=60, top=20, bottom=20) -> None:
    tbl_pr = table._tbl.tblPr
    mar = OxmlElement("w:tblCellMar")
    for side, val in (("left", left), ("right", right), ("top", top), ("bottom", bottom)):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:w"), str(val))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tbl_pr.append(mar)


# ---------------------------------------------------------------------------
# Inline markdown: **bold**, *italic*, `code`, <u>underline</u>
INLINE = re.compile(r"(\*\*.+?\*\*|<u>.+?</u>|`[^`]+`|\*[^*\s][^*]*\*)")


def add_inline(paragraph, text: str, size: float | None = None, mono: bool = False) -> None:
    text = text.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")
    for part in INLINE.split(text):
        if not part:
            continue
        bold = italic = under = code = False
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            part, bold = part[2:-2], True
        elif part.startswith("<u>") and part.endswith("</u>"):
            part, under = part[3:-4], True
        elif part.startswith("`") and part.endswith("`") and len(part) > 2:
            part, code = part[1:-1], True
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            part, italic = part[1:-1], True
        # nested underline inside bold/italic text
        for sub in re.split(r"(<u>.+?</u>)", part):
            if not sub:
                continue
            u = under
            if sub.startswith("<u>"):
                sub, u = sub[3:-4], True
            run = paragraph.add_run(sub)
            run.bold, run.italic, run.underline = bold or None, italic or None, u or None
            if code or mono:
                run.font.name = MONO_FONT
                run.font.size = Pt((size or 11) - 1.5 if code and not mono else (size or 9))
            elif size:
                run.font.size = Pt(size)


# ---------------------------------------------------------------------------
class Report:
    def __init__(self) -> None:
        self.doc = Document()
        self.fig_no = 0
        self.tab_no = 0
        self._setup()

    # -- document setup ------------------------------------------------------
    def _setup(self) -> None:
        d = self.doc
        st = d.styles["Normal"]
        st.font.name = BODY_FONT
        st.font.size = Pt(11)
        st.element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)
        st.paragraph_format.space_after = Pt(6)
        st.paragraph_format.line_spacing = 1.12
        for lvl, size in ((1, 16), (2, 13), (3, 11.5)):
            hs = d.styles[f"Heading {lvl}"]
            hs.font.name = BODY_FONT
            rfonts = hs.element.rPr.find(qn("w:rFonts"))
            if rfonts is None:
                rfonts = OxmlElement("w:rFonts")
                hs.element.rPr.append(rfonts)
            for att in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
                rfonts.set(qn(att), BODY_FONT)
            for att in ("w:asciiTheme", "w:hAnsiTheme", "w:cstheme", "w:eastAsiaTheme"):
                if rfonts.get(qn(att)) is not None:
                    del rfonts.attrib[qn(att)]
            hs.font.size = Pt(size)
            hs.font.bold = True
            hs.font.color.rgb = HEAD_COLOR
            hs.paragraph_format.space_before = Pt(18 if lvl == 1 else 12)
            hs.paragraph_format.space_after = Pt(6)
        sec = d.sections[0]
        for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
            setattr(sec, side, Inches(1))
        footer_p = sec.footer.paragraphs[0]
        footer_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        add_field(footer_p, "PAGE")
        for r in footer_p.runs:
            r.font.size = Pt(9)

    def usable_width(self) -> float:
        s = self.doc.sections[-1]
        return (s.page_width - s.left_margin - s.right_margin) / 914400

    def new_section(self, landscape: bool, tight: bool = False) -> None:
        sec = self.doc.add_section(WD_SECTION.NEW_PAGE)
        w, h = Inches(8.5), Inches(11)
        if landscape:
            sec.orientation = WD_ORIENT.LANDSCAPE
            sec.page_width, sec.page_height = h, w
            margin = Inches(0.6)
        else:
            sec.orientation = WD_ORIENT.PORTRAIT
            sec.page_width, sec.page_height = w, h
            margin = Inches(0.6 if tight else 1)
        for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
            setattr(sec, side, margin)

    # -- blocks ----------------------------------------------------------------
    def heading(self, text: str, level: int) -> None:
        p = self.doc.add_heading(text, level=level)
        keep_with_next(p)

    def para(self, text: str, italic: bool = False, size: float | None = None, align=None):
        p = self.doc.add_paragraph()
        add_inline(p, text, size=size)
        if italic:
            for r in p.runs:
                r.italic = True
        if align is not None:
            p.alignment = align
        return p

    def code(self, text: str, size: float = 8.5) -> None:
        lines = text.rstrip("\n").split("\n")
        for i, line in enumerate(lines):
            p = self.doc.add_paragraph()
            pf = p.paragraph_format
            pf.space_after = Pt(0)
            pf.space_before = Pt(0)
            pf.line_spacing = 1.0
            pf.left_indent = Inches(0.1)
            if i < len(lines) - 1:
                pf.keep_with_next = True
            shade(p._p, GRAY_FILL)
            run = p.add_run(line if line else " ")
            run.font.name = MONO_FONT
            run.font.size = Pt(size)
        self.doc.add_paragraph().paragraph_format.space_after = Pt(2)

    def caption(self, kind: str, text: str) -> None:
        if kind == "Figure":
            self.fig_no += 1
            n = self.fig_no
        else:
            self.tab_no += 1
            n = self.tab_no
        p = self.doc.add_paragraph()
        r = p.add_run(f"{kind} {n}. ")
        r.bold = True
        r.font.size = Pt(9.5)
        add_inline(p, text, size=9.5)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if kind == "Table":
            keep_with_next(p)

    def figure(self, rel: str, caption: str, max_h: float) -> None:
        path = ROOT / rel
        if not path.exists():
            sys.exit(f"missing figure {rel}")
        with Image.open(path) as im:
            w_px, h_px = im.size
        width = self.usable_width()
        height = width * h_px / w_px
        if height > max_h:
            width = max_h * w_px / h_px
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.add_run().add_picture(str(path), width=Inches(width))
        keep_with_next(p)
        self.caption("Figure", caption)

    def _widths(self, header, rows, mono: bool, size_hint):
        """Column widths: never narrower than the longest word in a column.
        Monospace tables step the font down until they fit; prose tables fill
        the page width."""
        avail = self.usable_width() - 0.05
        ncols = len(header)
        cols = [[header[i]] + [r[i] for r in rows] for i in range(ncols)]
        maxlen = [max(len(x) for x in c) for c in cols]
        maxword = [max((len(w) for x in c for w in x.split()), default=1) for c in cols]
        pad = 0.1
        if mono:
            for size in ([size_hint] if size_hint else [8, 7.5, 7, 6.5, 6]):
                cw = size / 72 * 0.55
                need = [(m + 1) * cw + pad for m in maxlen]
                if sum(need) <= avail:
                    return size, need
            minw = [(w + 1) * cw + pad for w in maxword]
        else:
            size = size_hint or 9.5
            cw = size / 72 * 0.5
            minw = [(w + 1) * cw * 1.08 + pad for w in maxword]
            need = [max(min(m, 70) * cw + pad, mn) for m, mn in zip(maxlen, minw)]
            if sum(need) <= avail:
                grow = (avail - sum(need)) / sum(need)
                return size, [n * (1 + grow) for n in need]
        excess = sum(need) - avail
        slack = [n - mn for n, mn in zip(need, minw)]
        if sum(slack) >= excess > 0:
            return size, [n - excess * sl / sum(slack) for n, sl in zip(need, slack)]
        return size, [mn * avail / sum(minw) for mn in minw]

    def table(self, header: list[str], rows: list[list[str]], mono: bool = True,
              size: float | None = None, widths: list[float] | None = None, numeric_right: bool = True) -> None:
        ncols = len(header)
        if widths is None:
            size, widths = self._widths(header, rows, mono, size)
        elif size is None:
            size = 8
        t = self.doc.add_table(rows=1, cols=ncols)
        t.style = "Table Grid"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        set_cell_margins(t)
        num = re.compile(r"^-?[\d,]+(\.\d+)?%?$")
        right = [numeric_right and rows and all(num.match(r[i]) or r[i] in ("", "NULL") for r in rows)
                 for i in range(ncols)]
        hdr = t.rows[0]
        set_repeat_header(hdr)
        for i, text in enumerate(header):
            cell = hdr.cells[i]
            cell.width = Inches(widths[i])
            shade(cell._tc, HEAD_FILL)
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.keep_with_next = True
            run = p.add_run(text)
            run.bold = True
            run.font.size = Pt(size)
            if mono:
                run.font.name = MONO_FONT
            if right[i]:
                p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        for r in rows:
            row = t.add_row()
            no_split(row)
            for i, text in enumerate(r):
                cell = row.cells[i]
                cell.width = Inches(widths[i])
                p = cell.paragraphs[0]
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.line_spacing = 1.0
                if mono:
                    run = p.add_run(text)
                    run.font.name = MONO_FONT
                    run.font.size = Pt(size)
                else:
                    add_inline(p, text, size=size)
                if right[i]:
                    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        self.doc.add_paragraph().paragraph_format.space_after = Pt(2)

    # -- markdown --------------------------------------------------------------
    def markdown(self, text: str, heading_offset: int = 0, skip_title: bool = True) -> None:
        lines = text.replace("\r\n", "\n").split("\n")
        i = 0
        para_buf: list[str] = []

        def flush():
            if para_buf:
                self.para(" ".join(s.strip() for s in para_buf))
                para_buf.clear()

        while i < len(lines):
            line = lines[i]
            s = line.strip()
            if s.startswith("```"):
                flush()
                j = i + 1
                block = []
                while j < len(lines) and not lines[j].strip().startswith("```"):
                    block.append(lines[j])
                    j += 1
                self.code("\n".join(block))
                i = j + 1
                continue
            m = re.match(r"^(#{1,6})\s+(.*)$", s)
            if m:
                flush()
                level = len(m.group(1))
                if not (skip_title and level == 1):
                    self.heading(re.sub(r"^\d+(\.\d+)*\.?\s+", "", m.group(2)), min(level + heading_offset, 4))
                i += 1
                continue
            if s.startswith("|"):
                flush()
                block = []
                while i < len(lines) and lines[i].strip().startswith("|"):
                    block.append(lines[i].strip())
                    i += 1
                cells = [[c.strip() for c in b.strip("|").split("|")] for b in block]
                cells = [c for c in cells if not all(re.fullmatch(r":?-{2,}:?", x) for x in c)]
                self.table(cells[0], cells[1:], mono=False, numeric_right=False)
                continue
            m = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)$", line)
            if m:
                flush()
                indent = len(m.group(1)) // 2
                item = m.group(3)
                i += 1
                while i < len(lines) and lines[i].startswith("  ") and lines[i].strip() \
                        and not re.match(r"^\s*([-*]|\d+\.)\s+", lines[i]):
                    item += " " + lines[i].strip()
                    i += 1
                style = "List Number" if m.group(2)[0].isdigit() else "List Bullet"
                if indent:
                    style += " 2"
                p = self.doc.add_paragraph(style=style)
                p.paragraph_format.space_after = Pt(2)
                add_inline(p, item)
                continue
            if not s:
                flush()
            else:
                para_buf.append(s)
            i += 1
        flush()


# ---------------------------------------------------------------------------
# Parsers
def md_sections(text: str, level: int = 2) -> dict[str, str]:
    """Split markdown on headings of the given level -> {heading: body}."""
    out: dict[str, str] = {}
    cur, buf = None, []
    for line in text.split("\n"):
        m = re.match(rf"^{'#' * level}\s+(.*)$", line)
        if m:
            if cur is not None:
                out[cur] = "\n".join(buf).strip("\n")
            cur, buf = re.sub(r"^\d+(\.\d+)*\.?\s+", "", m.group(1)).strip(), []
        elif cur is not None:
            buf.append(line)
    if cur is not None:
        out[cur] = "\n".join(buf).strip("\n")
    return out


def ascii_tables(text: str) -> list[tuple[list[str], list[list[str]]]]:
    tables, cur, header = [], None, None
    for line in text.split("\n"):
        if line.startswith("+"):
            continue
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip()[1:-1].split("|")]
            if cur is None:
                header, cur = cells, []
            else:
                cur.append(cells)
        else:
            if cur is not None:
                tables.append((header, cur))
                cur = None
    if cur is not None:
        tables.append((header, cur))
    return tables


def split_ascii_blocks(text: str) -> list[list[str]]:
    """Group consecutive '+'/'|' lines into one table each (border-delimited)."""
    blocks, cur, borders = [], [], 0
    for line in text.split("\n"):
        if line.startswith("+") or line.startswith("|"):
            cur.append(line)
            if line.startswith("+"):
                borders += 1
                if borders == 3:
                    blocks.append(cur)
                    cur, borders = [], 0
        elif cur:
            blocks.append(cur)
            cur, borders = [], 0
    if cur:
        blocks.append(cur)
    return blocks


def parse_ascii_block(block: list[str]) -> tuple[list[str], list[list[str]]]:
    rows = [[c.strip() for c in ln.strip()[1:-1].split("|")] for ln in block if ln.startswith("|")]
    return rows[0], rows[1:]


def query_sections() -> list[dict]:
    text = read("sql/04_queries.sql")
    parts = re.split(r"^-- @@(Q\d+)\s*$", text, flags=re.M)
    out = []
    for qid, body in zip(parts[1::2], parts[2::2]):
        head = []
        for line in body.lstrip("\n").split("\n"):
            if line.startswith("--"):
                head.append(line[2:].strip())
            else:
                break
        joined = " ".join(h for h in head if h)
        m = re.match(rf"^{qid}\.\s*(.*?)\s*Concept:\s*(.*)$", joined)
        question, concept = (m.group(1), m.group(2)) if m else (joined, "")
        out.append({"id": qid, "question": question, "concept": concept})
    return out


def verbose_blocks(qid: str) -> list[tuple[str, str]]:
    """[(statement, output)] from results/verbose/QNN.txt, preamble removed."""
    text = read(f"results/verbose/{qid}.txt")
    lines = text.split("\n")
    blocks, i = [], 0
    sep = "-" * 14
    while i < len(lines):
        if lines[i] == sep:
            j = i + 1
            stmt = []
            while j < len(lines) and lines[j] != sep:
                stmt.append(lines[j])
                j += 1
            k = j + 1
            out = []
            while k < len(lines) and lines[k] != sep:
                out.append(lines[k])
                k += 1
            blocks.append(("\n".join(stmt).strip("\n"), "\n".join(out).strip("\n")))
            i = k
        else:
            i += 1
    return blocks


def expect_results(rel: str) -> list[dict]:
    text = read(rel)
    tests = []
    for chunk in re.split(r"^=== ", text, flags=re.M)[1:]:
        lines = chunk.rstrip().split("\n")
        m = re.match(r"(\S+)\s+user=(\S+)\s+expect=(\S+)\s+->\s+(\S+)", lines[0])
        if not m:
            continue
        comments = [ln.strip()[2:] for ln in lines[1:] if ln.strip().startswith("# ")]
        output = [ln[4:] for ln in lines[1:] if not ln.strip().startswith("# ") and ln.strip()
                  and not ln.startswith("SUMMARY")]
        tests.append({"id": m.group(1), "user": m.group(2), "expect": m.group(3), "verdict": m.group(4),
                      "comment": " ".join(comments), "output": "\n".join(output)})
    return tests


def sql_sections(rel: str) -> dict[str, str]:
    text = read(rel)
    parts = re.split(r"^-- @@(\S+).*$", text, flags=re.M)
    keep = lambda ln: ln.strip() and not ln.startswith("--") and not re.match(r"^\s*/\*.*\*/\s*$", ln)  # noqa: E731
    return {k: "\n".join(ln for ln in v.split("\n") if keep(ln)).strip()
            for k, v in zip(parts[1::2], parts[2::2])}


def short_error(output: str) -> str:
    m = re.search(r"ERROR (\d+) \((\w+)\)(?: at line \d+)?: (.*)", output)
    if not m:
        return output.strip().split("\n")[-1][:160] if output.strip() else "(no error)"
    msg = m.group(3)
    msg = re.sub(r"\(`brokerage`\.`(\w+)`, CONSTRAINT `(\w+)` FOREIGN KEY .*\)$", r"(\1, \2)", msg)
    return f"{m.group(1)}: {msg}"


# ---------------------------------------------------------------------------
def build() -> Report:
    R = Report()
    d = R.doc

    # Title page --------------------------------------------------------------
    for _ in range(5):
        d.add_paragraph()
    R.para("CIS 421: Database Management Systems", size=14, align=WD_ALIGN_PARAGRAPH.CENTER)
    R.para("Fall 2026", size=12, align=WD_ALIGN_PARAGRAPH.CENTER)
    d.add_paragraph()
    p = R.para("**Assignment 3: Relational Database Design and Implementation**", size=20,
               align=WD_ALIGN_PARAGRAPH.CENTER)
    for r in p.runs:
        r.font.color.rgb = HEAD_COLOR
    R.para("A Database for an Online Brokerage", size=16, align=WD_ALIGN_PARAGRAPH.CENTER)
    for _ in range(3):
        d.add_paragraph()
    R.para("**Group members**", size=12, align=WD_ALIGN_PARAGRAPH.CENTER)
    for m in MEMBERS:
        R.para(m, size=12, align=WD_ALIGN_PARAGRAPH.CENTER).paragraph_format.space_after = Pt(0)
    for _ in range(4):
        d.add_paragraph()
    R.para("University of Michigan-Dearborn", size=12, align=WD_ALIGN_PARAGRAPH.CENTER)
    R.para("November 30, 2026", size=12, align=WD_ALIGN_PARAGRAPH.CENTER)
    d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    # Table of contents -------------------------------------------------------
    p = d.add_paragraph()
    r = p.add_run("Contents")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(16), HEAD_COLOR
    add_field(d.add_paragraph(), 'TOC \\o "1-2" \\h \\z \\u')
    d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    req = md_sections(read("docs/requirements.md"))
    mapping = md_sections(read("docs/mapping.md"))

    # 1-2 ---------------------------------------------------------------------
    R.heading("1. Application Background", 1)
    R.markdown(req["Application background"])
    R.para("Design decisions are cited in this report as D-01 to D-22; each is stated with its reason in "
           "Appendix D.", italic=True, size=10)

    R.heading("2. Database Requirements", 1)
    R.heading("2.1 Informal requirements", 2)
    R.markdown(req["Informal requirements"], heading_offset=1)
    R.heading("2.2 Business rules enforced by the database", 2)
    R.markdown(req["Business rules enforced by the database"], heading_offset=1)
    R.heading("2.3 Scope", 2)
    R.markdown(req["Scope"], heading_offset=1)

    # 3 ER diagram --------------------------------------------------------------
    R.heading("3. Conceptual Design: ER Diagram", 1)
    R.markdown(read("report/content/03_er_design.md"))
    R.para("The complete diagram with every attribute is Figure 1 on the next page; Figure 2 shows the "
           "same model without attributes.")
    R.new_section(landscape=True)
    R.figure("diagrams/er_chen.png", "ER diagram of the brokerage database (Chen notation, all attributes).", 6.6)
    R.new_section(landscape=True)
    R.figure("diagrams/er_overview.png", "Entity types, relationship types and specializations (attributes omitted).", 6.6)
    R.new_section(landscape=False)

    # 4 Relational schema -------------------------------------------------------
    R.heading("4. Relational Schema and ER-to-Relational Mapping", 1)
    intro = read("docs/mapping.md").split("\n## ")[0].split("\n", 1)[1].strip()
    if intro:
        R.markdown(intro)
    R.heading("4.1 Relational schema", 2)
    R.markdown(mapping["Final relational schema"], heading_offset=1)
    R.heading("4.2 Mapping of every ER construct", 2)
    R.markdown(mapping["Mapping of every ER construct"], heading_offset=1)
    R.heading("4.3 Attribute names that differ from the ER diagram", 2)
    R.markdown(mapping["Attribute names that differ from the ER diagram"], heading_offset=1)
    R.heading("4.4 Foreign keys and referential actions", 2)
    R.markdown(mapping["Foreign keys and referential actions"], heading_offset=1)
    R.heading("4.5 Constraints not expressible declaratively in MySQL", 2)
    R.markdown(mapping["Constraints not expressible declaratively in MySQL"], heading_offset=1)
    R.new_section(landscape=False, tight=True)
    R.figure("diagrams/relational_schema.png",
             "Relational schema. Primary keys are underlined; arrows run from each foreign key to the key it references.", 9.1)
    R.new_section(landscape=False)

    # 5 Implementation ----------------------------------------------------------
    R.heading("5. Implementation in MySQL", 1)
    R.markdown(read("report/content/05_implementation.md"))
    R.para("The complete DDL is reproduced in Appendix A.")

    # 6 Sample instance ---------------------------------------------------------
    R.new_section(landscape=True)
    R.heading("6. Sample Database Instance", 1)
    inst_dir = ROOT / "results" / "instance"
    order = ["customer", "customer_phone", "account", "cash_account", "margin_account", "ira_account",
             "exchange", "security", "stock", "etf", "option_contract", "etf_holding", "daily_price",
             "dividend", "position", "trade_order", "fill", "watchlist"]
    counts = []
    parsed = {}
    for t in order:
        tabs = ascii_tables(read(f"results/instance/{t}.txt"))
        parsed[t] = tabs[0]
        counts.append([t, str(len(tabs[0][1]))])
    R.para("The tables below show the database state immediately after `sql/03_data.sql` is loaded "
           "(before the two updates in Section 7 run). Table 1 gives the number of rows in each relation.")
    R.caption("Table", "Number of tuples in each relation.")
    R.table(["Relation", "Tuples"], counts, mono=True, size=9)
    for t in order:
        header, rows = parsed[t]
        R.heading(f"6.{order.index(t) + 1} {t}", 2)
        note = ""
        if t == "daily_price":
            shown = [r for r in rows if r[0] in ("AAPL", "TSLA261127P00380000")]
            note = (f" Only AAPL and one option are shown here; the relation holds {len(rows)} tuples "
                    "(16 securities, 10 trading days each). Prices are illustrative.")
            rows = shown
        R.caption("Table", f"Relation {t}.{note}")
        R.table(header, rows)
        _ = inst_dir

    # 7 Queries -----------------------------------------------------------------
    R.new_section(landscape=False)
    R.heading("7. SQL Queries and Results", 1)
    R.para("Each query below states the question in English, the course concept it demonstrates, the SQL "
           "statements and the output produced by the MySQL client. Every statement was run by "
           "`scripts/run_all.sh` against the sample instance with `@as_of = '2026-11-20'`; the outputs "
           "are copied from `results/verbose/`. Queries 14 and 15 modify the database, so they show the "
           "relevant rows before and after the update.")
    for q in query_sections():
        m = re.match(r"^(.+?[?.])(\s|$)", q["question"])
        short = m.group(1) if m else q["question"]
        R.heading(f"{q['id']}. {short}", 2)
        if short != q["question"]:
            keep_with_next(R.para(f"**Question:** {q['question']}"))
        p = R.para(f"**Concept:** {q['concept']}")
        keep_with_next(p)
        # The client echoes each comment line as its own block. Skip the
        # preamble (before the @@ marker) and the question/concept header
        # (before the first real statement); later comments become captions.
        in_section = seen_stmt = False
        label: list[str] = []
        for stmt, out in verbose_blocks(q["id"]):
            body = "\n".join(ln for ln in stmt.split("\n") if not ln.strip().startswith("--")).strip()
            comments = [ln.strip()[2:].strip() for ln in stmt.split("\n") if ln.strip().startswith("--")]
            if not body:
                if any(c.startswith(f"@@{q['id']}") for c in comments):
                    in_section = True
                elif in_section and seen_stmt:
                    label += [c for c in comments if c]
                continue
            if not in_section:
                continue
            seen_stmt = True
            if label:
                lp = R.para(" ".join(label), italic=True, size=10)
                keep_with_next(lp)
                label = []
            R.code(body)
            tables = split_ascii_blocks(out)
            for blk in tables:
                h, rows = parse_ascii_block(blk)
                R.table(h, rows)
            rest = [ln for ln in out.split("\n") if ln and not ln.startswith(("+", "|"))]
            if rest:
                p = R.para(" ".join(rest), italic=True, size=9)
                p.paragraph_format.space_after = Pt(8)

    # 8 Constraint tests --------------------------------------------------------
    R.heading("8. Integrity Constraint Tests", 1)
    ctests = expect_results("results/constraint_tests.txt")
    passed = sum(t["verdict"] == "PASS" for t in ctests)
    R.para("`sql/05_constraint_tests.sql` contains statements that violate the constraints on purpose. "
           "Each test states the MySQL error it must raise; the build passes a test only if exactly that "
           "error occurs. Each test runs inside a transaction that is rolled back, so the sample data is "
           "unchanged. Verification queries (expected result: no rows) check the rules that MySQL cannot "
           "declare, such as total specialization. A few tests are expected to succeed: they show the "
           f"referential actions (CASCADE, SET NULL) working. Result: {passed} of {len(ctests)} tests passed. "
           "The full statements and messages are in Appendix B.")
    R.caption("Table", "Constraint tests: expected error and the error MySQL actually returned.")
    R.table(["Test", "Rule tested", "Expected", "Actual result", "Verdict"],
            [[t["id"], t["comment"], t["expect"],
              short_error(t["output"]) if t["expect"] not in ("OK", "EMPTY") else
              ("no rows" if t["expect"] == "EMPTY" else "succeeded"), t["verdict"]] for t in ctests],
            mono=False, size=8, numeric_right=False,
            widths=[0.45, 2.45, 0.7, 2.3, 0.6])

    # 9 Security ----------------------------------------------------------------
    R.heading("9. Security Design", 1)
    R.markdown(read("docs/security.md"), heading_offset=1)
    stests = expect_results("results/security_tests.txt")
    spassed = sum(t["verdict"] == "PASS" for t in stests)
    R.para(f"Table {R.tab_no + 1} lists the privilege tests in `sql/06_security_tests.sql`. "
           f"Result: {spassed} of {len(stests)} tests passed. Full statements are in Appendix C.")
    R.caption("Table", "Security tests: each statement is run as the named user.")
    R.table(["Test", "User", "What is checked", "Expected", "Actual result", "Verdict"],
            [[t["id"], t["user"], t["comment"], t["expect"],
              short_error(t["output"]) if t["expect"] not in ("OK", "EMPTY") else "succeeded", t["verdict"]]
             for t in stests],
            mono=False, size=8, numeric_right=False,
            widths=[0.45, 0.6, 2.1, 0.65, 2.1, 0.6])

    # 10 Responsibilities -------------------------------------------------------
    R.heading("10. Member Responsibilities", 1)
    R.caption("Table", "Division of work among group members.")
    R.markdown(read("report/content/10_responsibilities.md"))

    # Appendices ----------------------------------------------------------------
    d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    R.heading("Appendix A. Complete DDL (sql/01_schema.sql)", 1)
    R.code(read("sql/01_schema.sql"), size=7.5)

    d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    R.heading("Appendix B. Constraint Test Statements and Messages", 1)
    csql = sql_sections("sql/05_constraint_tests.sql")
    for t in ctests:
        p = R.para(f"**{t['id']}** (expect {t['expect']}, {t['verdict']}): {t['comment']}", size=9.5)
        keep_with_next(p)
        R.code(csql.get(t["id"], ""), size=7.5)
        if t["output"].strip():
            R.code(t["output"], size=7.5)

    d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    R.heading("Appendix C. Security Test Statements", 1)
    ssql = sql_sections("sql/06_security_tests.sql")
    for t in stests:
        p = R.para(f"**{t['id']}** as {t['user']} (expect {t['expect']}, {t['verdict']}): {t['comment']}", size=9.5)
        keep_with_next(p)
        R.code(ssql.get(t["id"], ""), size=7.5)
        if t["output"].strip():
            R.code(t["output"], size=7.5)

    d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    R.heading("Appendix D. Design Decisions", 1)
    R.markdown(read("docs/DECISIONS.md"))
    return R


def lint(doc_path: Path) -> list[str]:
    """Report style violations: em/en dashes, emoji, leftover markdown."""
    doc = Document(str(doc_path))
    texts = [p.text for p in doc.paragraphs]
    for t in doc.tables:
        for row in t.rows:
            for c in row.cells:
                texts.append(c.text)
    problems = []
    for t in texts:
        if re.search("[–—]", t):
            problems.append(f"dash: {t[:80]}")
        if re.search("[\U0001F300-\U0001FAFF☀-➿]", t):
            problems.append(f"emoji: {t[:80]}")
        if "**" in t or "<u>" in t:
            problems.append(f"markdown left over: {t[:80]}")
    return problems


def to_pdf(docx: Path, pdf: Path) -> None:
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    word = win32com.client.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    try:
        doc = word.Documents.Open(str(docx), ReadOnly=False, AddToRecentFiles=False)
        for toc in doc.TablesOfContents:
            toc.Update()
        doc.Fields.Update()
        doc.Save()
        doc.ExportAsFixedFormat(str(pdf), 17, OpenAfterExport=False, OptimizeFor=0,
                                CreateBookmarks=1, DocStructureTags=True,
                                IncludeDocProps=True)
        pages = doc.ComputeStatistics(2)
        doc.Close(False)
        print(f"wrote {pdf.relative_to(ROOT)} ({pages} pages)")
    finally:
        word.Quit()


if __name__ == "__main__":
    report = build()
    cp = report.doc.core_properties
    cp.title = "A Database for an Online Brokerage"
    cp.subject = "CIS 421 Assignment 3"
    cp.author = "Sadeq Shryim and group"
    cp.last_modified_by = "Sadeq Shryim"
    cp.comments = ""
    report.doc.save(str(OUT_DOCX))
    print(f"wrote {OUT_DOCX.relative_to(ROOT)}")
    issues = lint(OUT_DOCX)
    for s in issues:
        print("STYLE:", s)
    if "--no-pdf" not in sys.argv:
        to_pdf(OUT_DOCX, OUT_PDF)
    sys.exit(1 if issues else 0)
