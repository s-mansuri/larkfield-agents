# Offline guard: no test may reach the API. A dummy key and an unroutable base URL make any
# accidental live call fail fast instead of spending money.
import os
import sys
from pathlib import Path

os.environ["ANTHROPIC_API_KEY"] = "test-key-not-real"
os.environ["ANTHROPIC_BASE_URL"] = "http://127.0.0.1:9"
os.environ.pop("RESEARCH_FAIL", None)
os.environ.pop("RESEARCH_BACKEND", None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
