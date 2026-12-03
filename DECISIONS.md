# Decisions

## Q1 — What happens if the settled amount is higher than the available balance?

**Chosen: always accept the settlement, even if it takes the balance (and
available balance) below what the available balance showed a moment
before.**

My reasoning: by the time a `card_pending` hold exists, the money was
already reserved at authorization time. Settlement is just confirming what
was already promised, not a brand new payment request — real card
networks work the same way (a restaurant adding a tip after the card was
authorized is the classic example: the final charge can be a bit higher
than the hold, and it still goes through).

**Rejected: refuse the settlement if it would go negative.**

I considered blocking it and putting the transaction into some kind of
`failed` / `disputed` state instead. I rejected this because it doesn't
match how card payments actually behave once a hold exists, and it would
need a new transaction state and extra handling I don't have time to build
well in this round — it felt like solving a problem the PRD doesn't
actually ask for.

So in short: `card_settled` always posts (see `service.py`,
`add_transaction`); only a *fresh* payment out (a transfer, or a brand new
`card_pending` hold) is checked against the available balance.
