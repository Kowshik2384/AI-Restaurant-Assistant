"""Fills the owner dashboard with sample orders.

python -m scripts.seed_demo_orders            add 60 orders over the last 30 days
python -m scripts.seed_demo_orders --remove   delete them again
"""

import argparse
import random
from contextlib import closing
from datetime import UTC, datetime, timedelta

from restaurant.analytics import DEMO_SESSION
from restaurant.config import MENU_FILE, ORDERS_DB
from restaurant.store import Store, StoreError


def seed(store: Store, count: int = 60) -> int:
    if _demo_ids(store):
        raise StoreError("Sample orders already exist. Remove them first with --remove.")
    rng = random.Random(7)
    now = datetime.now(UTC)
    times = sorted(now - timedelta(days=29 * rng.random() ** 1.3) for _ in range(count))
    for moment in times:
        in_stock = [p for p in store.products() if p.stock >= 2]
        weights = [3 if p.category in ("Curries", "Rice") else 1 for p in in_stock]
        for product in set(rng.choices(in_stock, weights, k=rng.randint(1, 3))):
            store.set_quantity(DEMO_SESSION, product.name, rng.choice([1, 1, 2]))
        order = store.place_order(DEMO_SESSION, "Sample customer")
        with closing(store.connect()) as conn:
            conn.execute(
                "UPDATE orders SET created_at = ? WHERE id = ?",
                (moment.strftime("%Y-%m-%d %H:%M:%S"), order.id),
            )
    return count


def remove(store: Store) -> int:
    ids = [(id,) for id in _demo_ids(store)]
    with closing(store.connect()) as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.executemany("DELETE FROM order_items WHERE order_id = ?", ids)
        conn.executemany("DELETE FROM orders WHERE id = ?", ids)
        conn.execute("COMMIT")
    return len(ids)


def _demo_ids(store: Store) -> list[int]:
    with closing(store.connect()) as conn:
        rows = conn.execute("SELECT id FROM orders WHERE session_id = ?", (DEMO_SESSION,))
        return [id for (id,) in rows]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--remove", action="store_true", help="delete the sample orders")
    removing = parser.parse_args().remove
    try:
        changed = (remove if removing else seed)(Store(MENU_FILE, ORDERS_DB))
        print(f"{'Removed' if removing else 'Added'} {changed} sample orders.")
    except StoreError as error:
        raise SystemExit(str(error)) from None
