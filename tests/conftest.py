import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "src"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _no_network_model_calls(monkeypatch):
    """No test may reach the model API: the key is removed and the .env loader is disabled for every test."""
    import r2c.config

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(r2c.config, "load_dotenv", lambda path=None: None)
