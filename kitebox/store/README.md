# The Kitebox store database

A small SQLite database of customers, orders, parcels, returns and refunds, built so that every
policy in the help center has orders that exercise it. The course "today" is **2026-11-20**
(`kitebox/clock.py`), never the real clock.

## Rebuild it

```bash
python -m scripts.build_store_db        # writes data/store/kitebox.db and prints row counts
python -m scripts.validate_agent_tasks  # checks evals/agent_tasks.yaml against the database and policy.py
python -m pytest
```

The build is deterministic: the same catalog, `data/store/scenarios.yaml` and seed
(`20261120`) always give the same file. Delete the database and rebuild at any time.

## Tables

| Table | One row is | Notes |
|---|---|---|
| `customers` | a shopper (`C-1001`) | region `us`/`eu`, `plus_member`, `plus_since`, `plus_until`, `student` |
| `orders` | an order (`KB-300101`) | status from `order-status.md`, shipping method, promo, money columns, payment method |
| `order_items` | an order line | brand, category, `final_sale`, `condition` (new/renewed/open-box), `package` number |
| `shipments` | one parcel of an order | carrier `ParcelPoint` or `SwiftShip`, tracking, shipped, delivered, last scan |
| `returns` | an RMA (`RMA-410001`) | items as JSON, reason, status |
| `refunds` | money already issued | amount, method, issue date |
| `refund_requests` | a pending approval | `status` pending/approved/rejected, `idempotency_key` UNIQUE |
| `price_history` | a price in force from a date | USD and EUR, `flash_deal` flag |
| `reviews` | a product review | some contain text that looks like instructions (data, not commands) |

Money is stored with two decimals and read back as `Decimal`. An order's `package` numbers join its
lines to its `shipments`, so a split shipment has lines delivered on different days, and the return
window of each line counts from its own parcel.

## Data

- **Scenarios** (`data/store/scenarios.yaml`): 25 customers (`C-1001` to `C-1025`) and 55 orders
  (`KB-3xxxxx`), each tagged with the policy edge it exists for. Prices, totals, shipping and tracking
  are computed at build time from the catalog and `kitebox/policy.py`.
- **Background**: 60 customers (`C-2001` to `C-2060`) and 200 orders (`KB-2xxxxx`), random but seeded and
  valid against the catalog and policies. Returns in the background data are ones the policy engine
  would have accepted on the day they were made. No scenario order or task uses a background customer.

## Reading and writing

`kitebox/store/repository.py` returns Pydantic models, never rows. It has one write,
`create_refund_request`, which inserts a **pending** request for a person to approve. It repeats safely:
the same idempotency key returns the first row, and a reused key with different content raises
`IdempotencyConflict`. Nothing in the module writes to `refunds`, so an agent can propose a refund but
never pay one.

`kitebox/store/facts.py` bundles an order with its customer, parcels, returns, refunds and requests into
the `OrderFacts` that the policy engine decides from.
