# Puts larkfield-agents/ on sys.path so the support-agent scripts can import the shared recording.py.
import pathlib
import sys

_root = str(pathlib.Path(__file__).resolve().parent.parent)
if _root not in sys.path:
    sys.path.insert(0, _root)
