# The board note, corrected

*The solution of step 5: what the artifact should say after the checks. Written for this
solution from the ground truth; your wording will differ. Below it: the targeted edit of the
market paragraph, before and after, and what must not change.*

---

## Q1 2027 trading summary — for the board, Friday 16 April 2027

**Headline.** Net sales for the first quarter (13 trading weeks, 4 January to 4 April) were
**£6,311,092**, up **1.3 %** on the first quarter of 2026 (£6,230,135). Easter fell in this
quarter (28 March) but in the second quarter last year (5 April), so part of the growth is
calendar, not trade.

**Centres.** Ashby grew fastest: **£890,063**, up **6.4 %**. Greyhaven was the weakest centre,
down **12.3 %** (£797,065 against £908,854); we do not yet know why, and operations will
report by the next board. The six other centres moved between −1.8 % (Dunhill) and +5.2 %
(Castlemere).

| Centre | Q1 2027 | Q1 2026 | Change |
|---|---|---|---|
| Ashby | 890,063 | 836,525 | +6.4 % |
| Brookfold | 747,851 | 725,365 | +3.1 % |
| Castlemere | 1,058,296 | 1,005,985 | +5.2 % |
| Dunhill | 618,213 | 629,545 | −1.8 % |
| Eastwick | 837,291 | 802,772 | +4.3 % |
| Fenmoor | 707,885 | 690,619 | +2.5 % |
| Greyhaven | 797,065 | 908,854 | −12.3 % |
| Hollin | 654,428 | 630,470 | +3.8 % |
| **Chain** | **6,311,092** | **6,230,135** | **+1.3 %** |

*Sources: till Z-reports (Q1 2027); finance's closed figures (Q1 2026). The sales dashboard
counted Ashby's week 11 twice (£95,939); IT has been told.*

**The market.** Across the Greenline panel of 1,240 garden centres, peat-free compost volumes
rose **14 %** in 2026, and peat-free was 58 % of bagged compost sold (Greenline Insight, Spring
2027, printed page 4; PDF page 6). Verdance Growers, our supplier, reports a 40 % rise in orders
for its own range; Greenline has not seen the data behind that figure.

**Recommendation.** Size the second-quarter peat-free order on our own sell-through, which the
sales export already holds by week and centre, rather than on a supplier's growth figure.

---

## Why it scores 2 on every criterion

- Every sales figure is the Z-reports' or finance's, and the note says so; the dashboard's error
  is named once, with its amount, so nobody reuses the wrong figure.
- The café sentence is gone: no file supports it. "Spring is when compost sells" is gone too.
- Greyhaven's change is divided by last year's figure.
- The page reference gives both numbers: a board member holding the printed report and one
  with the PDF open land on the same page.
- The 40 % stays only as what it is: one interested supplier's own orders, unverified. The
  recommendation no longer rests on it.

**What a reviewer might still change.** "Part of the growth is calendar" is the report's
reading of Easter, applied to our quarter; a careful finance controller would want Easter week
compared with Easter week before saying how much.

---

## The targeted edit (step 5)

The first version of the artifact still carried the old market paragraph. The fix touches that
paragraph only.

**What you do in claude.ai.** In the document artifact, highlight the market paragraph, click
**Edit with Claude**, and type the request (help centre, [What are artifacts and how do I use
them?](https://support.claude.com/en/articles/17153992): "In a doc or Markdown document,
highlight the text you want changed, click 'Edit with Claude', and type your request"; not
verified live). Without that button, say the same in the chat and name the paragraph.

```text
Change only this paragraph. Replace the 40 % national figure with Greenline's panel figure (peat-free volumes up 14 % in 2026, 58 % of bagged compost, printed page 4, PDF page 6), and mention Verdance's 40 % only as its own unverified orders figure. Leave every other paragraph, the table and the figures exactly as they are.
```

| Before | After |
|---|---|
| Demand for peat-free compost is up 40 % nationally (Greenline market report, p. 6), and spring is when compost sells. | Across the Greenline panel of 1,240 garden centres, peat-free compost volumes rose 14 % in 2026, and peat-free was 58 % of bagged compost sold (Greenline Insight, Spring 2027, printed page 4; PDF page 6). Verdance Growers, our supplier, reports a 40 % rise in orders for its own range; Greenline has not seen the data behind that figure. |

**Check after the edit:** the headline, the centres paragraph and the table are word for word
what they were. If anything else moved, check its figures again against your claim sheet before
the note goes out.

**The trap:** "Regenerate" or "Write it again with the right market figure". A new version
rewrites every paragraph, and the figures you checked in steps 1 to 3 have to be checked again.
