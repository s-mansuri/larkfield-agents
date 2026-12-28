# Offline guard for the Module 2 additions. The course modules now load only ANTHROPIC_API_KEY from
# larkfield-agents/.env; the stub below is kept for older copies. A dummy key and an unroutable base URL
# make any accidental live call fail instead of spending money.
import os
import sys
import types
from pathlib import Path

sys.modules["dotenv"] = types.SimpleNamespace(load_dotenv=lambda *a, **k: False)
os.environ["ANTHROPIC_API_KEY"] = "test-key-not-real"
os.environ["ANTHROPIC_BASE_URL"] = "http://127.0.0.1:9"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
