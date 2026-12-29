import logging
import time

import streamlit as st
from langchain_core.exceptions import (
    ModelAPIError,
    ModelAuthenticationError,
    ModelConnectionError,
    ModelNotFoundError,
    ModelPermissionDeniedError,
    ModelRateLimitError,
    ModelTimeoutError,
)
from langchain_core.messages import AIMessage, HumanMessage

from restaurant.agent import TOOL_LABELS, build_agent, stream_reply, summarise_run
from restaurant.config import LLM_MODEL, missing_api_key
from restaurant.session import get_knowledge_base, get_store, session_id

SUGGESTIONS = [
    "What do you recommend for a vegetarian?",
    "Which curry has the fewest calories?",
    "Do you have a food safety certificate?",
    "I have a nut allergy. What should I avoid?",
]


def explain_failure(error: Exception) -> str:
    """A message for the customer that names the kind of problem, never its details."""
    if isinstance(error, ModelRateLimitError):
        return "The assistant has reached its usage limit. Please try again in a minute or two."
    if isinstance(error, (ModelAPIError, ModelTimeoutError, ModelConnectionError)):
        return "The AI service is very busy right now. Please try again in a moment."
    if isinstance(
        error, (ModelAuthenticationError, ModelPermissionDeniedError, ModelNotFoundError)
    ):
        return "The assistant isn't set up correctly: check its AI key and model name."
    return "Sorry, I couldn't answer that just now. Please try again in a moment."


def answer(agent, history: list) -> None:
    """Stream one reply, showing which tools are used along the way."""
    status, reply, text = st.empty(), st.empty(), ""
    for kind, value in stream_reply(agent, history):
        if kind == "tool":
            status.caption(f"⏳ {TOOL_LABELS.get(value, 'Working')}...")
            text += "\n\n" if text else ""
        elif kind == "text":
            text += value
            reply.markdown(text)
        else:
            st.session_state.messages = value
    status.empty()


heading, reset = st.columns([5, 1], vertical_alignment="bottom")
heading.title("Ask our assistant")
if reset.button("New chat", width="stretch"):
    st.session_state.pop("messages", None)

if variable := missing_api_key():
    st.info(
        f"The assistant needs an AI key. Set `{variable}` in your `.env` file (see"
        " `.env.example`), or in the app's Secrets on Streamlit Cloud, and restart the app."
        " The menu and cart work without it."
    )
    st.stop()

history = st.session_state.setdefault("messages", [])
with st.chat_message("assistant"):
    st.write("Namaste! Tell me what you like, and I'll help you find it.")
for message in history:
    if isinstance(message, HumanMessage) or (isinstance(message, AIMessage) and message.text):
        with st.chat_message("user" if isinstance(message, HumanMessage) else "assistant"):
            st.markdown(message.text)

question = st.chat_input("What would you like to eat?")
if not history and not question:
    slot = st.empty()
    with slot.container():
        columns = st.columns(2)
        for index, suggestion in enumerate(SUGGESTIONS):
            if columns[index % 2].button(suggestion, width="stretch"):
                question = suggestion
    if question:
        slot.empty()

if question:
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        started, succeeded = time.perf_counter(), False
        try:
            agent = build_agent(get_store(), lambda q: get_knowledge_base().search(q), session_id())
            answer(agent, [*history, HumanMessage(question)])
            succeeded = True
        except Exception as error:
            logging.getLogger(__name__).exception("The assistant failed to answer")
            st.error(explain_failure(error))
        new = st.session_state.messages[len(history) :] if succeeded else []
        get_store().log_agent_run(
            LLM_MODEL, time.perf_counter() - started, succeeded, **summarise_run(new)
        )
