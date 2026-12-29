from contextlib import closing
from datetime import UTC, datetime, timedelta

import pytest

from piada import analytics
from piada.store import StoreError
from scripts.seed_demo_orders import remove, seed

TODAY = datetime.now(UTC).date()


def test_figures_match_the_orders(store):
    store.add_to_cart("me", "Speck", 2)
    store.add_to_cart("me", "Fig Jam", 1)
    first = store.place_order("me", "Ada")
    store.add_to_cart("me", "Speck", 1)
    old = store.place_order("me", "Ada")
    with closing(store.connect()) as conn:
        conn.execute("UPDATE orders SET created_at = '2020-01-01 10:00:00' WHERE id = ?", (old.id,))

    since = TODAY - timedelta(6)
    lines = analytics.orders(store, since)
    assert lines["revenue"].sum() == first.total == 25.0
    daily = analytics.daily_revenue(lines, since, TODAY)
    assert len(daily) == 7 and list(daily["revenue"]) == [0] * 6 + [25.0]
    assert list(analytics.best_sellers(lines)["dish"]) == ["Speck", "Fig Jam"]
    assert "Ada" not in lines.to_string()


def test_sample_orders_can_be_added_and_removed(store):
    store.add_to_cart("me", "Speck")
    store.place_order("me", "Ada")
    assert seed(store) == 60
    lines = analytics.orders(store, TODAY - timedelta(30))
    assert lines["order_id"].nunique() == 61
    assert all(p.stock >= 0 for p in store.products())
    with pytest.raises(StoreError):
        seed(store)
    assert remove(store) == 60
    assert analytics.orders(store, TODAY)["order_id"].nunique() == 1
