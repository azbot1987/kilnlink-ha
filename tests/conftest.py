import copy
import json
from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parent / "fixtures" / "kilns_view.json"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture
def kilns_view():
    """Real /kilns/view response, with serial, MAC and ids replaced by fake values."""
    return copy.deepcopy(json.loads(DATA.read_text()))


@pytest.fixture
def login_response():
    return {
        "message": "User logged in successfully",
        "token": "test-token",
        "kiln_info": [{"id": "123456789", "role": "viewer", "name": "Serena"}],
    }
