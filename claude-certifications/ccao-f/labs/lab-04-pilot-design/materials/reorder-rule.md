# RR-3 — weekly reorder rule for the garden centres

*Version 3, February 2027. Owner: Tomasz, operations analyst. Applies to every product line a
centre orders from a supplier each week.*

## Inputs, per product line and centre

| Input | Meaning |
|---|---|
| Weekly sales | Average units sold per week over the last 4 weeks (from the sales dashboard). |
| Lead time | Weeks between placing the order and the delivery, from the supplier's terms. |
| Product type | **Plant** (living stock) or **hard goods** (everything else). |
| Stock on hand | Units the till system shows in the centre today. |
| On order | Units already ordered and not yet delivered. |
| Pack size | The supplier sells in packs of this many units only. |

## The rule

1. **Safety weeks:** 1 for plants (they do not keep), 2 for hard goods.
2. **Target stock** = weekly sales × (lead time + safety weeks).
3. **Available** = stock on hand + on order. If the till shows a **negative** stock on hand
   (a delivery sold before it was booked in), count it as **0**.
4. **Shortfall** = target stock − available.
5. If the shortfall is **0 or less, order nothing** (0 units).
6. Otherwise order the shortfall **rounded up to a whole number of packs**: never round down,
   and never order part of a pack.

## Example

Peat-free compost 50 L at Ashby: weekly sales 40, lead time 2 weeks, hard goods, 70 on hand,
none on order, packs of 10. Target 40 × (2 + 2) = 160; available 70; shortfall 90; order **90**
(9 packs).
