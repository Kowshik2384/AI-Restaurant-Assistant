"""Drives the real Streamlit pages without a browser."""

from contextlib import closing

import pytest
import streamlit as st
from langchain_core.exceptions import (
    ModelAPIError,
    ModelAuthenticationError,
    ModelRateLimitError,
)
from langchain_core.messages import AIMessage
from streamlit.testing.v1 import AppTest

import restaurant.agent
import restaurant.session
from restaurant.config import ROOT
from scripted_model import ScriptedModel, call


@pytest.fixture
def app(store, monkeypatch):
    st.cache_resource.clear()
    monkeypatch.setattr(restaurant.session, "get_store", lambda: store)
    return AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()


def test_every_page_loads(app):
    assert not app.exception
    for page in ("menu", "assistant", "cart"):
        assert not app.switch_page(f"views/{page}.py").run().exception


def test_order_from_the_menu(app, store):
    app.switch_page("views/menu.py").run()
    app.button(key="add-D11").click().run()
    app.switch_page("views/cart.py").run()
    app.number_input[0].set_value(2).run()
    assert "₹540" in app.subheader[0].value
    app.text_input[0].input("Ada")
    app.button[-1].click().run()
    assert not app.exception
    assert "confirmed" in app.success[0].value
    assert store.find("Palak Paneer").stock == 20


def test_menu_filters(app):
    app.switch_page("views/menu.py").run()
    app.text_input[0].input("dosa").run()
    assert app.caption[0].value.startswith("1 of 30")


def test_assistant_without_a_key_explains_what_to_do(app, monkeypatch):
    monkeypatch.setattr("restaurant.config.missing_api_key", lambda: "GOOGLE_API_KEY")
    app.switch_page("views/assistant.py").run()
    assert "GOOGLE_API_KEY" in app.info[0].value
    assert not app.chat_input


def test_chat_fills_the_cart_and_can_be_reset(app, store, monkeypatch):
    model = ScriptedModel(
        replies=[call("add_to_cart", dish_name="Masala Dosa"), AIMessage("Done!")]
    )
    monkeypatch.setattr("restaurant.config.missing_api_key", lambda: None)
    monkeypatch.setattr(restaurant.agent, "init_chat_model", lambda *args, **kwargs: model)
    app.switch_page("views/assistant.py").run()
    app.chat_input[0].set_value("One masala dosa please").run()
    assert not app.exception and not app.error
    assert [line.product.name for line in store.cart(app.session_state.session_id)] == [
        "Masala Dosa"
    ]
    app.run()
    assert [m.markdown[0].value.strip() for m in app.chat_message[1:]] == [
        "One masala dosa please",
        "Done!",
    ]
    next(b for b in app.button if b.label == "New chat").click().run()
    assert len(app.chat_message) == 1


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (RuntimeError, "Sorry"),
        (ModelRateLimitError, "usage limit"),
        (ModelAPIError, "very busy"),
        (ModelAuthenticationError, "check its AI key"),
    ],
)
def test_model_failures_show_a_friendly_message(app, monkeypatch, error, message):
    def fail(*args, **kwargs):
        raise error("secret detail")

    monkeypatch.setattr("restaurant.config.missing_api_key", lambda: None)
    monkeypatch.setattr(restaurant.agent, "init_chat_model", fail)
    app.switch_page("views/assistant.py").run()
    app.chat_input[0].set_value("hello").run()
    assert not app.exception
    assert message in app.error[0].value
    assert "secret detail" not in app.error[0].value


def test_chat_can_search_documents(app, monkeypatch):
    model = ScriptedModel(
        replies=[call("search_documents", question="Is the food safe?"), AIMessage("Certified!")]
    )
    monkeypatch.setattr("restaurant.config.missing_api_key", lambda: None)
    monkeypatch.setattr(restaurant.agent, "init_chat_model", lambda *args, **kwargs: model)
    app.switch_page("views/assistant.py").run()
    app.chat_input[0].set_value("Is the food safe?").run()
    assert not app.error
    assert "Hygiene and Food Safety Report" in app.session_state.messages[2].text


def test_suggestions_disappear_once_used(app, monkeypatch):
    model = ScriptedModel(replies=[AIMessage("The butter chicken.")])
    monkeypatch.setattr("restaurant.config.missing_api_key", lambda: None)
    monkeypatch.setattr(restaurant.agent, "init_chat_model", lambda *args, **kwargs: model)
    app.switch_page("views/assistant.py").run()
    next(
        b for b in app.button if b.label == "I have a nut allergy. What should I avoid?"
    ).click().run()
    assert app.chat_message[-1].markdown[0].value.strip() == "The butter chicken."
    assert [b.label for b in app.button] == ["New chat"]


def test_replies_are_logged_without_their_content(app, store, monkeypatch):
    model = ScriptedModel(replies=[call("view_cart"), AIMessage("It's empty.")])
    monkeypatch.setattr("restaurant.config.missing_api_key", lambda: None)
    monkeypatch.setattr(restaurant.agent, "init_chat_model", lambda *args, **kwargs: model)
    app.switch_page("views/assistant.py").run()
    app.chat_input[0].set_value("my private question").run()
    app.chat_input[0].set_value("this one fails, the script is over").run()
    with closing(store.connect()) as conn:
        rows = conn.execute("SELECT * FROM agent_runs").fetchall()
    assert [(row[3], row[4]) for row in rows] == [(1, "view_cart"), (0, "")]
    assert "private" not in str(rows)


def test_owner_page_is_absent_without_a_password(app):
    with pytest.raises(ValueError, match="Could not find a navigation page"):
        app.switch_page("views/owner.py")


def test_owner_dashboard_needs_the_password(store, monkeypatch):
    monkeypatch.setattr(restaurant.session, "get_store", lambda: store)
    monkeypatch.setattr("restaurant.config.OWNER_PASSWORD", "mirchī")
    store.add_to_cart("me", "Goan Prawn Curry", 10)
    store.place_order("me", "Ada")
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
    app.switch_page("views/owner.py").run()
    app.text_input[0].input("wrong")
    app.button[0].click().run()
    assert app.error[0].value == "Wrong password." and not app.metric
    app.text_input[0].input("mirchī")
    app.button[0].click().run()
    assert not app.exception
    assert [m.value for m in app.metric[:4]] == ["₹4,100", "1", "₹4,100", "10"]
    assert any("Goan Prawn Curry" in m.value and "sold out" in m.value for m in app.markdown)
