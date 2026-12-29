import pytest

from piada.config import CATALOGUE_DB
from piada.store import Store


@pytest.fixture
def store(tmp_path):
    return Store(CATALOGUE_DB, tmp_path / "orders.db")
