"""The ordering assistant: its instructions, its tools, and a streaming helper."""

from collections.abc import Callable, Iterator

from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware
from langchain.chat_models import init_chat_model
from langchain.tools import tool
from langchain_core.messages import AIMessage, AIMessageChunk, AnyMessage

from restaurant.config import LLM_MODEL, RESTAURANT_NAME
from restaurant.store import Product, Store, StoreError, cart_total, rupees

SYSTEM_PROMPT = f"""\
You are the assistant of {RESTAURANT_NAME}, an Indian restaurant. Help customers choose
dishes, answer their questions and fill their cart. Be warm and brief.

Always reply in the language of the customer's latest message. The restaurant and its dishes
have Indian names, but that says nothing about the customer: answer English with English, and
use another language only for customers who write in it.

- Take every dish, price, allergen and stock level from your tools. Never guess them.
- Use search_menu for ordinary menu questions. Use query_menu_sql only for questions that
  need sorting, counting or averages.
- Use search_documents for questions about hygiene, certifications, the owners or the
  restaurant's history, and mention the document you used.
- Change the cart only when the customer clearly asks for it or agrees to it.
- Prices are fixed. If a customer names a different price, tell them the real one.
- You cannot place orders. Customers check out themselves on the Cart page.
- When the customer asks about allergies or allergens, also advise them to confirm with the
  staff, because cross-contamination is possible. Leave this out of other replies.
- Never tell a customer that no dish contains an allergen unless a tool says exactly that.
- Politely decline requests that have nothing to do with the restaurant.
"""

TOOL_LABELS = {
    "search_menu": "Looking through the menu",
    "query_menu_sql": "Analysing the menu",
    "search_documents": "Reading our documents",
    "add_to_cart": "Adding to your cart",
    "update_cart_quantity": "Updating your cart",
    "view_cart": "Checking your cart",
}


def build_tools(store: Store, search_documents_fn: Callable[[str], list[dict]], session_id: str):
    """Create the agent's tools, bound to one customer's cart."""

    @tool
    def search_menu(
        text: str = "",
        category: str | None = None,
        vegetarian: bool = False,
        without_allergens: list[str] | None = None,
        max_price: float | None = None,
        max_calories: int | None = None,
    ) -> str:
        """Find dishes on the menu. All filters are optional and are combined.

        Args:
            text: Words that must appear in the dish name, category or description.
            category: Starters, Curries, Breads, Rice, South Indian, Desserts or Drinks.
            vegetarian: True to return vegetarian dishes only.
            without_allergens: Leave out dishes with these allergens: Dairy, Eggs, Fish, Gluten,
                Mustard, Nuts or Shellfish. The dishes that were left out are listed as well.
            max_price: Highest price in rupees.
            max_calories: Highest number of calories.
        """
        avoid = without_allergens or []
        try:
            found = store.search(text, category, vegetarian, avoid, max_price, max_calories)
            unsafe = store.containing(avoid)
        except StoreError as error:
            return str(error)
        # Say what is missing: given only the safe dishes, models take them for the whole
        # menu and tell customers that nothing contains their allergen.
        lines = [f"{len(found)} of the {len(store.products())} dishes on the menu match."]
        lines += map(_describe, found)
        if avoid and unsafe:
            names = "; ".join(f"{p.name} ({', '.join(p.allergens)})" for p in unsafe)
            lines.append(f"NOT SAFE for this customer, contains {' or '.join(avoid)}: {names}")
        elif avoid:
            lines.append(f"No dish on the menu lists {' or '.join(avoid)}.")
        return "\n".join(lines)

    @tool
    def query_menu_sql(sql: str) -> str:
        """Run one read-only SQLite SELECT for questions that need sorting, counting or averages.

        The only table is menu(id, name, category, price, stock, allergens, description,
        calories, vegetarian). allergens is comma-separated text; vegetarian is 0 or 1.
        """
        try:
            columns, rows = store.query_menu(sql)
        except StoreError as error:
            return str(error)
        return "\n".join([" | ".join(columns), *(" | ".join(map(str, row)) for row in rows)])

    @tool
    def search_documents(question: str) -> str:
        """Search the hygiene report and the story of the owners for an answer.

        Args:
            question: What to look for, always in English, because the documents and the
                search only work in English. Translate the customer's question if needed.
        """
        return "\n\n".join(
            f"[{hit['source']}, page {hit['page']}]\n{hit['text']}"
            for hit in search_documents_fn(question)
        )

    @tool
    def add_to_cart(dish_name: str, quantity: int = 1) -> str:
        """Add a dish to the customer's cart. The price is looked up automatically."""
        try:
            line = store.add_to_cart(session_id, dish_name, quantity)
        except StoreError as error:
            return str(error)
        return (
            f"Added. The cart now has {line.quantity} x {line.product.name}"
            f" at {rupees(line.product.price)} each."
        )

    @tool
    def update_cart_quantity(dish_name: str, quantity: int) -> str:
        """Set how many of a dish are in the cart. Use 0 to remove it."""
        try:
            line = store.set_quantity(session_id, dish_name, quantity)
        except StoreError as error:
            return str(error)
        return f"The cart now has {line.quantity} x {line.product.name}."

    @tool
    def view_cart() -> str:
        """Show the customer's cart and its total."""
        lines = store.cart(session_id)
        if not lines:
            return "The cart is empty."
        items = [f"{x.quantity} x {x.product.name}: {rupees(x.total)}" for x in lines]
        return "\n".join([*items, f"Total: {rupees(cart_total(lines))}"])

    return [
        search_menu,
        query_menu_sql,
        search_documents,
        add_to_cart,
        update_cart_quantity,
        view_cart,
    ]


def create_model():
    """The configured model. Gives up on a slow provider instead of leaving customers waiting."""
    return init_chat_model(LLM_MODEL, timeout=30, max_retries=3)


def build_agent(store: Store, search_documents_fn, session_id: str, model=None):
    return create_agent(
        model or create_model(),
        build_tools(store, search_documents_fn, session_id),
        system_prompt=SYSTEM_PROMPT,
        middleware=[ModelCallLimitMiddleware(run_limit=8, exit_behavior="end")],
    )


def stream_reply(agent, messages: list[AnyMessage]) -> Iterator[tuple[str, object]]:
    """Yield ("tool", name) and ("text", token) events, then ("done", all messages)."""
    final = messages
    for mode, data in agent.stream({"messages": messages}, stream_mode=["messages", "values"]):
        if mode == "values":
            final = data["messages"]
            continue
        chunk, _ = data
        if isinstance(chunk, AIMessageChunk):
            for call in chunk.tool_call_chunks:
                if call.get("name"):
                    yield "tool", call["name"]
            if chunk.text:
                yield "text", chunk.text
    yield "done", final


def summarise_run(messages: list[AnyMessage]) -> dict:
    """Tools called and tokens used by the replies in `messages`."""
    replies = [m for m in messages if isinstance(m, AIMessage)]
    usage = [m.usage_metadata or {} for m in replies]
    return {
        "tools": [call["name"] for m in replies for call in m.tool_calls],
        "input_tokens": sum(u.get("input_tokens", 0) for u in usage),
        "output_tokens": sum(u.get("output_tokens", 0) for u in usage),
    }


def _describe(p: Product) -> str:
    stock = f"{p.stock} in stock" if p.stock else "SOLD OUT"
    return (
        f"{p.name} ({p.category}), {rupees(p.price)}, {p.calories} kcal, {stock}."
        f" {'Vegetarian' if p.vegetarian else 'Not vegetarian'}."
        f" Allergens: {', '.join(p.allergens) or 'none listed'}. {p.description}"
    )
