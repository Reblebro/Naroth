# Ledger

A small Python library for checkout arithmetic in a corner shop.

## Layout

- `ledger/cart.py`: line totals, discounts, and shipping.
- `ledger/formatting.py`: display helpers for money and receipts.
- `tests/`: unit tests.

## Run the tests

    python3 -B -m unittest discover -s tests -v
