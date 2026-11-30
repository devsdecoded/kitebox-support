"""Rebuild data/store/kitebox.db from the catalog, data/store/scenarios.yaml and the seeded background.

The build is deterministic (fixed seed, fixed course date), so the same inputs always give the same
database. Run: python -m scripts.build_store_db
"""

from __future__ import annotations

from kitebox.store.repository import DEFAULT_DB
from kitebox.store.seeding import build_database


def main() -> None:
    counts = build_database(DEFAULT_DB)
    print(f"built {DEFAULT_DB}")
    for table, count in counts.items():
        print(f"  {table:16} {count}")


if __name__ == "__main__":
    main()
