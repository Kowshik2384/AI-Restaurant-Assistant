import pytest

from restaurant.config import MENU_FILE
from restaurant.store import Store


@pytest.fixture
def store(tmp_path):
    return Store(MENU_FILE, tmp_path / "orders.db")
