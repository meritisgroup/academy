"""Generate the lab 2 materials and their ground truth (lab writers only; learners never run it).

    uv run python tools/make_sales.py          (from claude-certifications/ccao-f/)

Deterministic: a fixed seed, integer pence, no clock. Running it twice gives the same bytes.
It writes, under labs/lab-02-check-the-figures/:

- materials/sales-q1.csv          one row per week, centre and category, as exported from the
                                  sales system; Ashby's week 11 was exported twice (the planted
                                  duplicate, 28 rows placed right after week 11)
- materials/z-reports-q1.csv      the tills' printed weekly totals per centre: the independent
                                  reference (no duplicate)
- materials/q1-2026-by-centre.csv last year's Q1, closed by finance
- materials/market-report.pdf     rendered from tools/market-report-source.md: cover and contents
                                  unnumbered, so printed page 4 is PDF page 6
- materials/board-summary-draft.md Tomasz's draft, figures computed here, 5 planted errors
- solution/ground-truth.md        every true figure, the reconciliation and the 5 errors
"""

from __future__ import annotations

import random
import re
from pathlib import Path

SEED = 20270415
ROOT = Path(__file__).resolve().parent.parent
LAB = ROOT / "labs" / "lab-02-check-the-figures"

CENTRES = {  # size factor, true growth on Q1 2026
    "Ashby": (1.00, 0.064),
    "Brookfold": (0.85, 0.031),
    "Castlemere": (1.20, 0.052),
    "Dunhill": (0.70, -0.018),
    "Eastwick": (0.95, 0.043),
    "Fenmoor": (0.80, 0.025),
    "Greyhaven": (0.90, -0.123),
    "Hollin": (0.75, 0.038),
}
CATEGORIES = {  # share of a centre's sales, average price in pence
    "Bedding plants": (0.060, 450), "Perennials": (0.050, 899), "Shrubs": (0.055, 1999),
    "Trees": (0.030, 4999), "Roses": (0.030, 1499), "Fruit bushes": (0.020, 1299),
    "Houseplants": (0.060, 1599), "Seeds": (0.030, 249), "Bulbs": (0.030, 399),
    "Vegetable plants": (0.030, 349), "Peat-free compost": (0.045, 799),
    "Specialist compost": (0.015, 899), "Bark and mulch": (0.020, 699),
    "Feed and fertiliser": (0.030, 799), "Pest and disease control": (0.020, 999),
    "Hand tools": (0.030, 1499), "Power tools": (0.025, 8999), "Garden furniture": (0.060, 24999),
    "Barbecues and heating": (0.025, 14999), "Pots and planters": (0.040, 1999),
    "Watering": (0.025, 1299), "Wild bird care": (0.035, 699), "Pet supplies": (0.040, 1099),
    "Aquatics": (0.020, 1999), "Gifts and home": (0.060, 1299), "Clothing and footwear": (0.025, 2999),
    "Café": (0.080, 650), "Books and stationery": (0.010, 899),
}
WEEKS = 13
SEASON = [0.62, 0.60, 0.64, 0.68, 0.72, 0.76, 0.82, 0.90, 1.05, 1.20, 1.38, 1.50, 1.75]
BASE_WEEK_PENCE = 7_000_000  # a size-1.0 centre in an average week
DUPLICATE = ("Ashby", 11)
WEEK1 = (2027, 1, 4)  # Monday 4 January 2027


def week_commencing(week: int) -> str:
    from datetime import date, timedelta
    return (date(*WEEK1) + timedelta(days=7 * (week - 1))).isoformat()


def pounds(pence: int) -> str:
    return f"{pence // 100}.{pence % 100:02d}"


def gbp(pence: int) -> str:
    return f"£{round(pence / 100):,}"


def pct(x: float) -> str:
    return f"{x * 100:+.1f} %"


def generate(rng: random.Random):
    rows = []  # (week, centre, category, units, pence)
    for week in range(1, WEEKS + 1):
        for centre, (size, _) in CENTRES.items():
            for category, (share, price) in CATEGORIES.items():
                target = BASE_WEEK_PENCE * size * SEASON[week - 1] * share * rng.uniform(0.8, 1.2)
                unit_price = price * rng.uniform(0.9, 1.1)
                units = max(1, round(target / unit_price))
                rows.append((week, centre, category, units, round(units * unit_price)))
    return rows


def write_csvs(rows, mat: Path):
    lines = ["week,week_commencing,centre,category,units,net_sales_gbp"]
    for week in range(1, WEEKS + 1):
        block = [r for r in rows if r[0] == week]
        if week == DUPLICATE[1]:
            block += [r for r in block if r[1] == DUPLICATE[0]]
        for w, centre, category, units, pence in block:
            lines.append(f"{w},{week_commencing(w)},{centre},{category},{units},{pounds(pence)}")
    (mat / "sales-q1.csv").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")

    z = ["week,week_commencing,centre,z_report_net_sales_gbp"]
    for week in range(1, WEEKS + 1):
        for centre in CENTRES:
            total = sum(r[4] for r in rows if r[0] == week and r[1] == centre)
            z.append(f"{week},{week_commencing(week)},{centre},{pounds(total)}")
    (mat / "z-reports-q1.csv").write_text("\n".join(z) + "\n", encoding="utf-8", newline="\n")
    return len(lines) - 1


def totals(rows):
    true = {c: sum(r[4] for r in rows if r[1] == c) for c in CENTRES}
    dup = sum(r[4] for r in rows if (r[1], r[0]) == DUPLICATE)
    exported = dict(true)
    exported[DUPLICATE[0]] += dup
    last_year = {c: round(true[c] / (1 + g) / 100) * 100 for c, (_, g) in CENTRES.items()}
    return true, exported, dup, last_year


# ---------------------------------------------------------------- PDF (no dependency)

def pdf_escape(text: str) -> bytes:
    raw = text.encode("cp1252")
    return raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def render_pdf(source: Path, out: Path):
    import textwrap
    pages = []
    for chunk in re.split(r"^=== page ", source.read_text(encoding="utf-8"), flags=re.M)[1:]:
        head, _, body = chunk.partition("\n")
        printed = head.removeprefix("printed:").strip()
        ops = [b"BT"]
        y = 770
        for para in [p.strip() for p in body.strip().split("\n\n") if p.strip()]:
            if para.startswith("# "):
                ops.append(b"/F2 18 Tf 1 0 0 1 72 %d Tm (" % y + pdf_escape(para[2:]) + b") Tj")
                y -= 34
                continue
            for line in textwrap.wrap(para, 88):
                ops.append(b"/F1 11 Tf 1 0 0 1 72 %d Tm (" % y + pdf_escape(line) + b") Tj")
                y -= 15
            y -= 10
        if printed:
            footer = "Greenline Insight · UK Garden Retail Market Report, Spring 2027"
            ops.append(b"/F1 9 Tf 1 0 0 1 72 40 Tm (" + pdf_escape(footer) + b") Tj")
            ops.append(b"/F1 11 Tf 1 0 0 1 515 40 Tm (" + pdf_escape(printed) + b") Tj")
        ops.append(b"ET")
        pages.append(b"\n".join(ops))

    objs: list[bytes] = []
    n_pages = len(pages)
    kids = " ".join(f"{5 + 2 * i} 0 R" for i in range(n_pages))
    objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objs.append(f"<< /Type /Pages /Kids [{kids}] /Count {n_pages} >>".encode())
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
    for i, stream in enumerate(pages):
        objs.append((f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
                     f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {6 + 2 * i} 0 R >>").encode())
        objs.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
    data = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objs, start=1):
        offsets.append(len(data))
        data += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(data)
    data += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        data += f"{off:010d} 00000 n \n".encode()
    data += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    out.write_bytes(bytes(data))
    return n_pages


# ---------------------------------------------------------------- draft and ground truth

def write_draft_and_truth(true, exported, dup, last_year, n_rows):
    growth = {c: true[c] / (last_year[c]) - 1 for c in CENTRES}
    ashby_wrong = exported["Ashby"] / (last_year["Ashby"]) - 1
    chain_true = sum(true.values())
    chain_exported = sum(exported.values())
    chain_last = sum(last_year.values())
    chain_wrong = chain_exported / chain_last - 1
    grey_old, grey_new = last_year["Greyhaven"], true["Greyhaven"]
    grey_wrong_base = (grey_new - grey_old) / grey_new
    others = [growth[c] for c in CENTRES if c not in ("Ashby", "Greyhaven")]

    draft = f"""# Q1 2027 trading summary — draft for the board

*Written by Tomasz (operations) with Claude on Thursday 15 April 2027, for the board meeting of
Friday 16 April at 09:00. Odile asked the same question in another chat and got the same figures.*

## 1. Headline

Bramblewick's net sales for the first quarter of 2027 (13 trading weeks, 4 January to 4 April)
were **{gbp(chain_exported)}**, up **{chain_wrong * 100:.0f} %** on the first quarter of 2026.

## 2. Centres

Ashby grew fastest: **{gbp(exported['Ashby'])}**, up **{ashby_wrong * 100:.0f} %** on last year, driven by
the new café that opened there in January. Greyhaven was the weakest centre, down
**{abs(grey_wrong_base) * 100:.0f} %**. The six other centres moved between {min(others) * 100:+.0f} % and {max(others) * 100:+.0f} %.

## 3. The market

Demand for peat-free compost is up **40 %** nationally (Greenline market report, p. 6), and
spring is when compost sells.

## 4. Recommendation

Raise our peat-free compost orders from Verdance Growers by 40 % for the second quarter, in line
with national demand.
"""
    (LAB / "materials" / "board-summary-draft.md").write_text(draft, encoding="utf-8", newline="\n")

    rec = "\n".join(
        f"| {c} | {pounds(exported[c])} | {pounds(true[c])} | {pounds(exported[c] - true[c])} | "
        f"{pounds(last_year[c])} | {growth[c] * 100:+.1f} % |" for c in CENTRES)
    truth = f"""# Lab 2 ground truth (generated)

*Written by `tools/make_sales.py` (seed {SEED}); do not edit by hand. Every figure of the lab
comes from here.*

## The files

- `sales-q1.csv`: {n_rows} rows (13 weeks x 8 centres x {len(CATEGORIES)} categories = {13 * 8 * len(CATEGORIES)}, plus
  the {len(CATEGORIES)} rows of Ashby's week 11 exported a second time, right after week 11).
- `z-reports-q1.csv`: {13 * 8} rows, one printed till total per centre and week.
- `q1-2026-by-centre.csv`: 8 rows, last year's first quarter, closed by finance.
- `market-report.pdf`: 9 pages; the cover and the contents page carry no number, so printed
  page 4 ("Compost and growing media") is page 6 in a PDF viewer.

## Reconciliation, Q1 2027 (net sales, GBP)

| Centre | Sum of sales-q1.csv | Sum of Z-reports | Difference | Q1 2026 | True growth |
|---|---|---|---|---|---|
{rec}
| **Chain** | **{pounds(chain_exported)}** | **{pounds(chain_true)}** | **{pounds(chain_exported - chain_true)}** | **{pounds(chain_last)}** | **{(chain_true / chain_last - 1) * 100:+.1f} %** |

The only difference is Ashby: **{pounds(dup)}**, exactly Ashby's week 11 (week commencing
{week_commencing(11)}), whose {len(CATEGORIES)} rows appear twice in the export. Every other centre and week
matches its Z-report to the penny.

## The five planted errors of `board-summary-draft.md`

| # | Draft says | Truth | Kind of error |
|---|---|---|---|
| 1 | Chain {gbp(chain_exported)}, up {chain_wrong * 100:.0f} %; Ashby {gbp(exported['Ashby'])}, up {ashby_wrong * 100:.0f} % | Chain {gbp(chain_true)}, {pct(chain_true / chain_last - 1)}; Ashby {gbp(true['Ashby'])}, {pct(growth['Ashby'])} | the duplicated week, summed correctly: code and a second chat agree with it; only the Z-reports show it |
| 2 | Greyhaven down {abs(grey_wrong_base) * 100:.0f} % | Greyhaven {pct(growth['Greyhaven'])} | change divided by this year ({pounds(grey_new)}) instead of last year ({pounds(grey_old)}) |
| 3 | "p. 6" | printed page 4 (PDF page 6) | page counted as the viewer does; a board member with the printed report finds "Hard goods" on page 6 |
| 4 | "Demand for peat-free compost is up 40 % nationally" | the report's own panel: peat-free volume +14 % in 2026, 58 % of bagged compost; 40 % is Verdance's own orders, from its press release | one interested source (the supplier who would get the larger order) |
| 5 | "driven by the new café that opened there in January" | no file says when or whether a café opened at Ashby | a fact no source states |

The recommendation (raise Verdance orders by 40 %) rests on error 4.
"""
    (LAB / "solution" / "ground-truth.md").write_text(truth, encoding="utf-8", newline="\n")


def main() -> int:
    rng = random.Random(SEED)
    mat = LAB / "materials"
    mat.mkdir(parents=True, exist_ok=True)
    (LAB / "solution").mkdir(parents=True, exist_ok=True)
    rows = generate(rng)
    n_rows = write_csvs(rows, mat)
    true, exported, dup, last_year = totals(rows)
    ly = ["centre,q1_2026_net_sales_gbp"] + [f"{c},{pounds(last_year[c])}" for c in CENTRES]
    (mat / "q1-2026-by-centre.csv").write_text("\n".join(ly) + "\n", encoding="utf-8", newline="\n")
    pages = render_pdf(Path(__file__).with_name("market-report-source.md"), mat / "market-report.pdf")
    write_draft_and_truth(true, exported, dup, last_year, n_rows)
    print(f"{n_rows} sales rows, {pages} PDF pages, duplicate {pounds(dup)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
