"""Runs the real agent loop with a scripted model, so no API key is needed."""

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from piada.agent import build_agent, stream_reply
from scripted_model import ScriptedModel, call


def run(store, *replies, search=lambda question: []):
    agent = build_agent(store, search, "me", ScriptedModel(replies=list(replies)))
    events = list(stream_reply(agent, [HumanMessage("hi")]))
    kind, messages = events[-1]
    assert kind == "done"
    text = "".join(value for kind, value in events if kind == "text")
    return text, messages, [m.content for m in messages if isinstance(m, ToolMessage)]


def test_adds_to_the_cart_and_streams_the_reply(store):
    text, messages, _ = run(
        store, call("add_to_cart", dish_name="Ricotta Cheese", quantity=2), AIMessage("Added two!")
    )
    assert text.strip() == "Added two!" == messages[-1].text.strip()
    assert [(l.product.name, l.quantity, l.total) for l in store.cart("me")] == [
        ("Ricotta Cheese", 2, 15.5)
    ]


def test_tool_errors_reach_the_model_as_text(store):
    _, _, results = run(store, call("add_to_cart", dish_name="Pizza"), AIMessage("Sorry"))
    assert results == ["'Pizza' is not on the menu."]


def test_destructive_sql_is_refused(store):
    _, _, results = run(store, call("query_menu_sql", sql="DROP TABLE menu"), AIMessage("No"))
    assert results[0].startswith("Query rejected")


def test_document_answers_carry_their_source(store):
    hit = {"source": "Hygiene Report", "page": 2, "text": "HACCP certified"}
    _, _, results = run(
        store,
        call("search_documents", question="hygiene"),
        AIMessage("Yes"),
        search=lambda q: [hit],
    )
    assert results == ["[Hygiene Report, page 2]\nHACCP certified"]


def test_endless_tool_loops_are_stopped(store):
    _, messages, _ = run(store, *[call("view_cart") for _ in range(20)])
    assert sum(isinstance(m, ToolMessage) for m in messages) <= 8
