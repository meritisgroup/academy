# Lab 2 ground truth (generated)

*Written by `tools/make_sales.py` (seed 20270415); do not edit by hand. Every figure of the lab
comes from here.*

## The files

- `sales-q1.csv`: 2940 rows (13 weeks x 8 centres x 28 categories = 2912, plus
  the 28 rows of Ashby's week 11 exported a second time, right after week 11).
- `z-reports-q1.csv`: 104 rows, one printed till total per centre and week.
- `q1-2026-by-centre.csv`: 8 rows, last year's first quarter, closed by finance.
- `market-report.pdf`: 9 pages; the cover and the contents page carry no number, so printed
  page 4 ("Compost and growing media") is page 6 in a PDF viewer.

## Reconciliation, Q1 2027 (net sales, GBP)

| Centre | Sum of sales-q1.csv | Sum of Z-reports | Difference | Q1 2026 | True growth |
|---|---|---|---|---|---|
| Ashby | 986001.22 | 890062.57 | 95938.65 | 836525.00 | +6.4 % |
| Brookfold | 747851.21 | 747851.21 | 0.00 | 725365.00 | +3.1 % |
| Castlemere | 1058296.14 | 1058296.14 | 0.00 | 1005985.00 | +5.2 % |
| Dunhill | 618212.76 | 618212.76 | 0.00 | 629545.00 | -1.8 % |
| Eastwick | 837291.37 | 837291.37 | 0.00 | 802772.00 | +4.3 % |
| Fenmoor | 707884.78 | 707884.78 | 0.00 | 690619.00 | +2.5 % |
| Greyhaven | 797065.14 | 797065.14 | 0.00 | 908854.00 | -12.3 % |
| Hollin | 654428.32 | 654428.32 | 0.00 | 630470.00 | +3.8 % |
| **Chain** | **6407030.94** | **6311092.29** | **95938.65** | **6230135.00** | **+1.3 %** |

The only difference is Ashby: **95938.65**, exactly Ashby's week 11 (week commencing
2027-03-15), whose 28 rows appear twice in the export. Every other centre and week
matches its Z-report to the penny.

## The five planted errors of `board-summary-draft.md`

| # | Draft says | Truth | Kind of error |
|---|---|---|---|
| 1 | Chain £6,407,031, up 3 %; Ashby £986,001, up 18 % | Chain £6,311,092, +1.3 %; Ashby £890,063, +6.4 % | the duplicated week, summed correctly: code and a second chat agree with it; only the Z-reports show it |
| 2 | Greyhaven down 14 % | Greyhaven -12.3 % | change divided by this year (797065.14) instead of last year (908854.00) |
| 3 | "p. 6" | printed page 4 (PDF page 6) | page counted as the viewer does; a board member with the printed report finds "Hard goods" on page 6 |
| 4 | "Demand for peat-free compost is up 40 % nationally" | the report's own panel: peat-free volume +14 % in 2026, 58 % of bagged compost; 40 % is Verdance's own orders, from its press release | one interested source (the supplier who would get the larger order) |
| 5 | "driven by the new café that opened there in January" | no file says when or whether a café opened at Ashby | a fact no source states |

The recommendation (raise Verdance orders by 40 %) rests on error 4.
