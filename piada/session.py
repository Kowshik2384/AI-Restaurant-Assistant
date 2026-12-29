"""Streamlit helpers shared by the pages."""

import threading
import uuid
from functools import lru_cache

import streamlit as st

from piada.config import CATALOGUE_DB, DOCUMENTS_DIR, ORDERS_DB
from piada.knowledge import KnowledgeBase
from piada.store import Store


@st.cache_resource
def get_store() -> Store:
    return Store(CATALOGUE_DB, ORDERS_DB)


def get_knowledge_base() -> KnowledgeBase:
    """Build the document index once, on first use.

    The agent calls this from worker threads, where Streamlit's own cache can't be used.
    """
    with _index_lock:
        return _build_knowledge_base()


_index_lock = threading.Lock()


@lru_cache(maxsize=1)
def _build_knowledge_base() -> KnowledgeBase:
    return KnowledgeBase(DOCUMENTS_DIR)


def session_id() -> str:
    """Identify this browser session. It owns one cart and one conversation."""
    if "session_id" not in st.session_state:
        st.session_state.session_id = uuid.uuid4().hex
    return st.session_state.session_id


def euros(amount: float) -> str:
    return f"€{amount:.2f}"
