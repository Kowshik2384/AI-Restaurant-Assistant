import hashlib
from concurrent.futures import ThreadPoolExecutor

import pytest

from restaurant.config import MENU_FILE
from restaurant.store import StoreError, cart_total


def test_price_comes_from_the_menu(store):
    line = store.add_to_cart("me", "palak paneer", 2)
    assert (line.product.price, line.quantity, line.total) == (270, 2, 540)


def test_repeat_adds_accumulate_and_zero_removes(store):
    store.add_to_cart("me", "Goan Prawn Curry")
    store.add_to_cart("me", "Goan Prawn Curry", 2)
    assert [line.quantity for line in store.cart("me")] == [3]
    store.set_quantity("me", "Goan Prawn Curry", 0)
    assert store.cart("me") == []


def test_carts_are_separate(store):
    store.add_to_cart("me", "Goan Prawn Curry")
    assert store.cart("you") == []


@pytest.mark.parametrize(
    "name, quantity",
    [("Pizza", 1), ("", 1), ("biryani", 1), ("Masala Dosa", 0), ("Goan Prawn Curry", 11)],
)
def test_invalid_adds_are_rejected(store, name, quantity):
    with pytest.raises(StoreError):
        store.add_to_cart("me", name, quantity)
    assert store.cart("me") == []


def test_filters_combine(store):
    found = store.search(category="curries", vegetarian=True, without_allergens=("dairy",))
    assert {p.name for p in found} == {"Chana Masala", "Baingan Bharta"}
    assert {p.name for p in store.search("fish")} == {"Amritsari Fish", "Malabar Fish Curry"}
    assert all(p.price <= 100 for p in store.search(max_price=100))


def test_unknown_allergens_are_never_treated_as_safe(store):
    for lookup in (store.containing, lambda names: store.search(without_allergens=names)):
        with pytest.raises(StoreError, match="Unknown allergen: milk"):
            lookup(["milk"])


def test_menu_file_is_consistent(store):
    products = store.products()
    assert len({p.id for p in products}) == len({p.name for p in products}) == len(products) == 30
    assert all(p.price > 0 and p.stock > 0 and p.calories > 0 for p in products)


def test_order_reduces_stock_and_empties_cart(store):
    store.add_to_cart("me", "Goan Prawn Curry", 10)
    store.add_to_cart("me", "Masala Chai")
    expected = cart_total(store.cart("me"))
    order = store.place_order("me", " Ada ")
    assert (order.customer_name, order.total) == ("Ada", expected) == ("Ada", 4140)
    assert store.cart("me") == []
    assert store.find("Goan Prawn Curry").stock == 0
    with pytest.raises(StoreError):
        store.add_to_cart("you", "Goan Prawn Curry")


def test_order_needs_a_name_and_a_cart(store):
    with pytest.raises(StoreError, match="empty"):
        store.place_order("me", "Ada")
    store.add_to_cart("me", "Goan Prawn Curry")
    with pytest.raises(StoreError, match="name"):
        store.place_order("me", "  ")
    assert len(store.cart("me")) == 1


def test_simultaneous_orders_cannot_oversell(store):
    sessions = [f"s{i}" for i in range(6)]
    for session in sessions:
        store.add_to_cart(session, "Malabar Fish Curry", 5)  # 12 in stock, so only two can succeed

    def order(session):
        try:
            return store.place_order(session, "Ada")
        except StoreError:
            return None

    with ThreadPoolExecutor(6) as pool:
        placed = [o for o in pool.map(order, sessions) if o]
    assert len(placed) == 2
    assert store.find("Malabar Fish Curry").stock == 2


def test_menu_sql_can_read(store):
    columns, rows = store.query_menu(
        "SELECT name, MIN(calories) FROM menu WHERE category = 'South Indian'"
    )
    assert columns[0] == "name" and rows == [("Idli Sambar", 220)]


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
    before = hashlib.sha256(MENU_FILE.read_bytes()).hexdigest()
    with pytest.raises(StoreError):
        store.query_menu(sql)
    assert hashlib.sha256(MENU_FILE.read_bytes()).hexdigest() == before
