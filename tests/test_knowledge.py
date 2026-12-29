import pytest

from piada.config import DOCUMENTS_DIR
from piada.knowledge import KnowledgeBase


@pytest.fixture(scope="module")
def knowledge_base():
    return KnowledgeBase(DOCUMENTS_DIR)


@pytest.mark.parametrize(
    "question, expected",
    [
        ("Do you have a food safety certificate?", "HACCP"),
        ("Who founded the restaurant?", "Martelli"),
        ("What awards have you won?", "Gambero Rosso"),
    ],
)
def test_finds_the_right_page(knowledge_base, question, expected):
    assert any(expected in hit["text"] for hit in knowledge_base.search(question))
