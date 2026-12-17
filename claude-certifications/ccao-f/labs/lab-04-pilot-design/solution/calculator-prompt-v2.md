# The reorder calculator — prompt v2

*The solution of step 3. Attach `reorder-rule.md` and `reorder-test-cases.csv` to a new chat,
then paste the prompt.*

```text
Build a reorder calculator for our 8 garden-centre managers, as an artifact. The rule is RR-3, in the attached reorder-rule.md: follow it exactly, including the safety weeks by product type, stock on order, negative stock counted as 0, no order when the shortfall is 0 or less, and rounding up to whole packs.

Inputs: weekly sales, lead time in weeks, product type (plant or hard goods), stock on hand, stock on order, pack size. Show the order quantity in units and in packs, and the target stock and shortfall that led to it, so a manager can see why.

Below the calculator, add a "Test cases" panel that runs the 8 cases of the attached reorder-test-cases.csv and shows, for each, the expected order, the calculator's order, and PASS or FAIL.

The managers are not spreadsheet people: plain labels, one screen, no jargon.
```

## What changed, and why

| v1 (Tomasz, from memory) | v2 | Why |
|---|---|---|
| "order = weekly sales × (lead time + 2) − stock on hand" | "The rule is RR-3, in the attached file: follow it exactly" | Tomasz's memory of the rule drops four of its six parts. The rule's owner wrote a document: give Claude the document, not a summary. |
| Three inputs | Six inputs, including product type, on order and pack size | A calculator can only apply the parts of the rule it has inputs for. |
| A single number | The target and shortfall shown | A manager who sees how the figure was reached can spot a wrong input. |
| Tried on one case (compost at Ashby: 90) | 8 known answers, 3 of them edge cases, run inside the artifact | Tomasz's one case is the rule's own example: the one input that every version gets right. |

## The 8 cases: expected answers

Computed by `tools/check_lab04.py` from RR-3 (not by Claude), and the answer of Tomasz's v1
formula next to them:

| Case | What it tests | RR-3 | v1 formula |
|---|---|---|---|
| T1 | the worked example | **90** | 90 |
| T2 | one safety week for plants, packs of 6 | **36** | 57 |
| T3 | stock already on order | **8** | 11 |
| T4 | on order and packs together | **48** | 150 |
| T5 | stock above target | **0** | −15 |
| T6 | negative stock on the till | **24** | 37 |
| T7 | a shortfall of 1, packs of 25 | **25** | 1 |
| T8 | a usual week | **30** | 68 |

The v1 formula is right on **1 case of 8**: the one Tomasz tried.

What the live API built from each prompt: [`live-runs.md`](live-runs.md).

## Sharing it

On the Team plan, the calculator is shared with the organisation from the artifact's **Share**
button ("Anyone at Bramblewick"); each manager opens it with their own account, and any part of
an artifact that calls Claude counts against the viewer's own usage, with no API key ([help
centre: What are artifacts](https://support.claude.com/en/articles/17153992), [Share
artifacts](https://support.claude.com/en/articles/9547008), checked 17 December 2026). On Free,
link sharing is for docs, slides and sheets only: you build and test the calculator, and decide
the sharing on paper. Not verified live: artifact sharing.
