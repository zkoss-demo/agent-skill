# Acceptance: order.zul

## Assumptions
- A1: Changing the payment recalculates the applied amount.

## Checks
| ID | Start | Steps | Expect |
|---|---|---|---|
| C1 | first paint | — | Status shows "Draft" |
| C2 | one line, Quantity 2 | type Quantity = 5 | Amount = 5 × Unit Price |
| C3 | one line | type Quantity = 0 | the field is marked with a message |
