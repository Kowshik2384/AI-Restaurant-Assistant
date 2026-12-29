"""Menu, carts and orders.

The menu comes from a CSV file that the app never writes to. Carts and orders live
in SQLite, and available stock is the menu stock minus what has been ordered.
"""

import csv
import sqlite3
import time
from collections.abc import Iterable
from contextlib import closing
from dataclasses import dataclass, replace
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS cart_items (
    session_id TEXT NOT NULL,
    product_id TEXT NOT NULL,
    quantity   INTEGER NOT NULL CHECK (quantity > 0),
    PRIMARY KEY (session_id, product_id)
);
CREATE TABLE IF NOT EXISTS orders (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id    TEXT NOT NULL,
    customer_name TEXT NOT NULL,
    total         REAL NOT NULL,
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS order_items (
    order_id     INTEGER NOT NULL REFERENCES orders(id),
    product_id   TEXT NOT NULL,
    product_name TEXT NOT NULL,
    unit_price   REAL NOT NULL,
    quantity     INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS agent_runs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    model         TEXT NOT NULL,
    seconds       REAL NOT NULL,
    succeeded     INTEGER NOT NULL,
    tools         TEXT NOT NULL,
    input_tokens  INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""

SAFE_SQL_FUNCTIONS = {
    "abs", "avg", "coalesce", "count", "group_concat", "ifnull", "instr", "length",
    "like", "lower", "max", "min", "round", "substr", "sum", "total", "trim", "upper",
}  # fmt: skip
MAX_SQL_ROWS = 50
SQL_TIMEOUT_SECONDS = 2


class StoreError(Exception):
    """A problem that can be shown to the customer as it is."""


@dataclass(frozen=True)
class Product:
    id: str
    name: str
    category: str
    price: float
    stock: int
    allergens: tuple[str, ...]
    description: str
    calories: int
    vegetarian: bool


@dataclass(frozen=True)
class CartLine:
    product: Product
    quantity: int

    @property
    def total(self) -> float:
        return round(self.product.price * self.quantity, 2)


@dataclass(frozen=True)
class Order:
    id: int
    customer_name: str
    total: float
    lines: tuple[CartLine, ...]


class Store:
    def __init__(self, menu_path: Path, orders_path: Path):
        self._menu = _load_menu(Path(menu_path))
        self.allergens = sorted({a for p in self._menu for a in p.allergens})
        self._orders_path = Path(orders_path)
        self._orders_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as conn:
            conn.executescript(SCHEMA)

    def connect(self) -> sqlite3.Connection:
        # Autocommit mode: transactions are opened explicitly where they matter.
        return sqlite3.connect(self._orders_path, timeout=10, isolation_level=None)

    # Menu

    def products(self) -> list[Product]:
        with closing(self.connect()) as conn:
            return self._products(conn)

    def _products(self, conn: sqlite3.Connection) -> list[Product]:
        sold = dict(
            conn.execute("SELECT product_id, SUM(quantity) FROM order_items GROUP BY product_id")
        )
        return [replace(p, stock=max(0, p.stock - sold.get(p.id, 0))) for p in self._menu]

    def find(self, name: str) -> Product:
        """Look a dish up by name: an exact match first, then a unique partial match."""
        wanted = name.strip().lower()
        products = self.products()
        matches = [p for p in products if p.name.lower() == wanted]
        if not matches and wanted:
            matches = [p for p in products if wanted in p.name.lower()]
        if len(matches) == 1:
            return matches[0]
        if matches:
            options = ", ".join(p.name for p in matches)
            raise StoreError(f"Several dishes match '{name}': {options}.")
        raise StoreError(f"'{name}' is not on the menu.")

    def search(
        self,
        text: str = "",
        category: str | None = None,
        vegetarian: bool = False,
        without_allergens: tuple[str, ...] = (),
        max_price: float | None = None,
        max_calories: int | None = None,
    ) -> list[Product]:
        """Filter the menu. Every word of `text` has to start a word of the dish."""
        words = text.lower().split()
        avoid = set(self.check_allergens(without_allergens))
        return [
            p
            for p in self.products()
            if all(f" {w}" in _searchable(p) for w in words)
            and (not category or p.category.lower() == category.strip().lower())
            and (not vegetarian or p.vegetarian)
            and not avoid & set(p.allergens)
            and (max_price is None or p.price <= max_price)
            and (max_calories is None or p.calories <= max_calories)
        ]

    def check_allergens(self, names: Iterable[str]) -> list[str]:
        """Normalise allergen names. Unknown ones are an error, so that a name the menu
        doesn't use, such as "milk", can never make every dish look safe."""
        known = {a.lower(): a for a in self.allergens}
        unknown = [name for name in names if name.strip().lower() not in known]
        if unknown:
            raise StoreError(
                f"Unknown allergen: {', '.join(unknown)}. The menu uses: {', '.join(self.allergens)}."
            )
        return [known[name.strip().lower()] for name in names]

    def containing(self, allergens: Iterable[str]) -> list[Product]:
        """Every dish on the menu with at least one of these allergens."""
        avoid = set(self.check_allergens(allergens))
        return [p for p in self.products() if avoid & set(p.allergens)]

    def query_menu(self, sql: str) -> tuple[list[str], list[tuple]]:
        """Run a model-written SELECT against a throwaway copy of the menu.

        The copy lives in memory. The authorizer rejects anything but reads, and slow
        queries are interrupted.
        """
        with closing(sqlite3.connect(":memory:")) as conn:
            conn.execute(
                "CREATE TABLE menu (id TEXT, name TEXT, category TEXT, price REAL, stock INTEGER,"
                " allergens TEXT, description TEXT, calories INTEGER, vegetarian INTEGER)"
            )
            conn.executemany(
                "INSERT INTO menu VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (p.id, p.name, p.category, p.price, p.stock, ", ".join(p.allergens) or "None",
                     p.description, p.calories, int(p.vegetarian))
                    for p in self.products()
                ],
            )  # fmt: skip
            conn.commit()
            conn.set_authorizer(_allow_reads_only)
            deadline = time.monotonic() + SQL_TIMEOUT_SECONDS
            conn.set_progress_handler(lambda: time.monotonic() > deadline, 10_000)
            try:
                cursor = conn.execute(sql)
                rows = cursor.fetchmany(MAX_SQL_ROWS)
            except (sqlite3.Error, sqlite3.Warning) as error:
                raise StoreError(f"Query rejected: {error}") from error
            return [column[0] for column in cursor.description or ()], rows

    # Cart

    def cart(self, session_id: str) -> list[CartLine]:
        with closing(self.connect()) as conn:
            return self._cart(conn, session_id)

    def _cart(self, conn: sqlite3.Connection, session_id: str) -> list[CartLine]:
        by_id = {p.id: p for p in self._products(conn)}
        rows = conn.execute(
            "SELECT product_id, quantity FROM cart_items WHERE session_id = ? ORDER BY rowid",
            (session_id,),
        )
        return [CartLine(by_id[pid], quantity) for pid, quantity in rows if pid in by_id]

    def add_to_cart(self, session_id: str, name: str, quantity: int = 1) -> CartLine:
        """Add a dish. The price always comes from the menu, never the caller."""
        if quantity < 1:
            raise StoreError("Quantity must be at least 1.")
        product = self.find(name)
        in_cart = {line.product.id: line.quantity for line in self.cart(session_id)}
        return self.set_quantity(session_id, product.name, in_cart.get(product.id, 0) + quantity)

    def set_quantity(self, session_id: str, name: str, quantity: int) -> CartLine:
        """Set how many of a dish are in the cart. Zero removes it."""
        product = self.find(name)
        if quantity > product.stock:
            raise StoreError(f"Only {product.stock} of {product.name} left in stock.")
        with closing(self.connect()) as conn:
            if quantity <= 0:
                conn.execute(
                    "DELETE FROM cart_items WHERE session_id = ? AND product_id = ?",
                    (session_id, product.id),
                )
            else:
                conn.execute(
                    "INSERT INTO cart_items VALUES (?, ?, ?)"
                    " ON CONFLICT (session_id, product_id) DO UPDATE SET quantity = excluded.quantity",
                    (session_id, product.id, quantity),
                )
        return CartLine(product, max(0, quantity))

    # Orders

    def place_order(self, session_id: str, customer_name: str) -> Order:
        """Turn the cart into an order, checking stock inside one transaction."""
        customer_name = customer_name.strip()
        if not customer_name:
            raise StoreError("Please enter a name for the order.")
        with closing(self.connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                lines = self._cart(conn, session_id)
                if not lines:
                    raise StoreError("Your cart is empty.")
                for line in lines:
                    if line.quantity > line.product.stock:
                        raise StoreError(
                            f"Only {line.product.stock} of {line.product.name} left in stock."
                        )
                total = cart_total(lines)
                order_id = conn.execute(
                    "INSERT INTO orders (session_id, customer_name, total) VALUES (?, ?, ?)",
                    (session_id, customer_name, total),
                ).lastrowid
                conn.executemany(
                    "INSERT INTO order_items VALUES (?, ?, ?, ?, ?)",
                    [
                        (order_id, x.product.id, x.product.name, x.product.price, x.quantity)
                        for x in lines
                    ],
                )
                conn.execute("DELETE FROM cart_items WHERE session_id = ?", (session_id,))
                conn.execute("COMMIT")
            except BaseException:
                conn.execute("ROLLBACK")
                raise
        return Order(order_id, customer_name, total, tuple(lines))

    # Assistant usage

    def log_agent_run(
        self,
        model: str,
        seconds: float,
        succeeded: bool,
        tools: list[str],
        input_tokens: int,
        output_tokens: int,
    ) -> None:
        """Record how a reply went. What was said is deliberately not stored."""
        with closing(self.connect()) as conn:
            conn.execute(
                "INSERT INTO agent_runs"
                " (model, seconds, succeeded, tools, input_tokens, output_tokens)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (model, seconds, int(succeeded), ",".join(tools), input_tokens, output_tokens),
            )


def cart_total(lines: list[CartLine]) -> float:
    return round(sum(line.total for line in lines), 2)


def rupees(amount: float) -> str:
    return f"₹{amount:,.0f}" if amount == round(amount) else f"₹{amount:,.2f}"


def _searchable(p: Product) -> str:
    return " " + " ".join([p.name, p.category, p.description, *p.allergens]).lower()


def _load_menu(path: Path) -> list[Product]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        return [
            Product(
                id=row["id"],
                name=row["name"],
                category=row["category"],
                price=float(row["price"]),
                stock=int(row["stock"]),
                allergens=tuple(a.strip() for a in row["allergens"].split(";") if a.strip()),
                description=row["description"],
                calories=int(row["calories"]),
                vegetarian=row["vegetarian"].strip().lower() == "yes",
            )
            for row in csv.DictReader(file)
        ]


def _allow_reads_only(action, arg1, arg2, database, trigger) -> int:
    if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ):
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_FUNCTION and (arg2 or "").lower() in SAFE_SQL_FUNCTIONS:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY
