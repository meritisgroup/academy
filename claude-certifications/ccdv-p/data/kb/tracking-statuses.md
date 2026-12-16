# Tracking statuses and estimated arrival

## What each status means

- `booked`: the shipment is registered but not yet collected.
- `in_transit`: collected and moving; the estimated arrival (ETA) is shown.
- `delayed`: the ETA moved by more than 24 hours; the note on the shipment record gives the reason.
- `delivered`: signed for at the delivery address.

## Giving a date to a customer

- The only date support may give is the ETA in the shipment record. Do not round it to "tomorrow"
  or "this week".
- If the record has no ETA, say that the date is not known yet and that the customer will be
  notified when the carrier sets one.
- Carriers update ETAs at most twice a day.
