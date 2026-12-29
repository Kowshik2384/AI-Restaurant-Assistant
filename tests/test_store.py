import hashlib
from concurrent.futures import ThreadPoolExecutor

import pytest

from piada.config import CATALOGUE_DB
from piada.store import StoreError, cart_total


def test_price_comes_from_the_catalogue(store):
    line = store.add_to_cart("me", "ricotta cheese", 2)
    assert (line.product.price, line.quantity, line.total) == (7.75, 2, 15.5)


def test_repeat_adds_accumulate_and_zero_removes(store):
    store.add_to_cart("me", "Speck")
    store.add_to_cart("me", "Speck", 2)
    assert [line.quantity for line in store.cart("me")] == [3]
    store.set_quantity("me", "Speck", 0)
    assert store.cart("me") == []


def test_carts_are_separate(store):
    store.add_to_cart("me", "Speck")
    assert store.cart("you") == []


@pytest.mark.parametrize(
    "name, quantity", [("Pizza", 1), ("", 1), ("piadina", 1), ("Speck", 0), ("Speck", 13)]
)
def test_invalid_adds_are_rejected(store, name, quantity):
    with pytest.raises(StoreError):
        store.add_to_cart("me", name, quantity)
    assert store.cart("me") == []


def test_filters_combine(store):
    names = {
        p.name
        for p in store.search(category="piadina", vegetarian=True, without_allergens=("dairy",))
    }
    assert names == {"Vegan Piadina"}
    assert all(p.price <= 5 for p in store.search(max_price=5))


def test_corrected_allergens_are_used_everywhere(store):
    assert "Classic Piadina" not in {p.name for p in store.search(without_allergens=("pork",))}
    _, rows = store.query_menu("SELECT allergens FROM menu WHERE name = 'Classic Piadina'")
    assert rows == [("Gluten, Dairy, Pork",)]


def test_order_reduces_stock_and_empties_cart(store):
    store.add_to_cart("me", "Speck", 12)
    store.add_to_cart("me", "Fig Jam")
    expected = cart_total(store.cart("me"))
    order = store.place_order("me", " Ada ")
    assert (order.customer_name, order.total) == ("Ada", expected) == ("Ada", 117.5)
    assert store.cart("me") == []
    assert store.find("Speck").stock == 0
    with pytest.raises(StoreError):
        store.add_to_cart("you", "Speck")


def test_order_needs_a_name_and_a_cart(store):
    with pytest.raises(StoreError, match="empty"):
        store.place_order("me", "Ada")
    store.add_to_cart("me", "Speck")
    with pytest.raises(StoreError, match="name"):
        store.place_order("me", "  ")
    assert len(store.cart("me")) == 1


def test_simultaneous_orders_cannot_oversell(store):
    sessions = [f"s{i}" for i in range(6)]
    for session in sessions:
        store.add_to_cart(session, "Speck", 5)  # 12 in stock, so only two can succeed

    def order(session):
        try:
            return store.place_order(session, "Ada")
        except StoreError:
            return None

    with ThreadPoolExecutor(6) as pool:
        placed = [o for o in pool.map(order, sessions) if o]
    assert len(placed) == 2
    assert store.find("Speck").stock == 2


def test_menu_sql_can_read(store):
    columns, rows = store.query_menu(
        "SELECT name, MIN(calories) FROM menu WHERE category = 'Piadina'"
    )
    assert columns[0] == "name" and rows == [("Vegetarian Piadina", 300)]


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE menu SET price = 0.01",
        "DROP TABLE menu",
        "SELECT 1; DELETE FROM menu",
        "ATTACH DATABASE 'stolen.db' AS other",
        "PRAGMA writable_schema = 1",
        "SELECT * FROM suppliers",
        "SELECT load_extension('evil')",
        "SELECT hex(randomblob(900000000))",
        "WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n) SELECT MAX(i) FROM n",
        "SELECT COUNT(*) FROM menu a, menu b, menu c, menu d, menu e, menu f, menu g, menu h",
    ],
)
def test_menu_sql_rejects_everything_else(store, sql):
    before = hashlib.sha256(CATALOGUE_DB.read_bytes()).hexdigest()
    with pytest.raises(StoreError):
        store.query_menu(sql)
    assert hashlib.sha256(CATALOGUE_DB.read_bytes()).hexdigest() == before
