import sys
from pathlib import Path

import httpx
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True)
def portuguese():
    """The language and the country are globals (jobradar.i18n, jobradar.countries): every test starts and ends
    in Portuguese, in Portugal."""
    from jobradar import countries, i18n

    i18n.language = "pt"
    countries.current = "pt"
    yield
    i18n.language = "pt"
    countries.current = "pt"


@pytest.fixture(autouse=True)
def no_gmail(monkeypatch):
    """A search also reads the Gmail in the keys (jobradar.replies): never the real one in a test."""
    monkeypatch.delenv("GMAIL_ADDRESS", raising=False)
    monkeypatch.delenv("GMAIL_APP_PASSWORD", raising=False)


@pytest.fixture(autouse=True)
def test_host(monkeypatch):
    """FastAPI's TestClient calls itself "testserver": let it through like 127.0.0.1."""
    from jobradar import app

    monkeypatch.setattr(app, "ALLOWED_HOSTS", [*app.ALLOWED_HOSTS, "testserver"])


@pytest.fixture
def cfg():
    return yaml.safe_load((ROOT / "config.example.yaml").read_text(encoding="utf-8"))


def mock_client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture
def make_client():
    return mock_client
