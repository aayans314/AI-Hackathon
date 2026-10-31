"""Import first in every test: sends all outputs to a temp folder, never to ./outputs."""
import os
import tempfile

os.environ["SAJAG_NO_DOTENV"] = "1"   # never load a real .env (and never call real Claude) in tests

if not os.environ.get("SAJAG_OUT"):
    os.environ["SAJAG_OUT"] = tempfile.mkdtemp(prefix="sajag_test_out_")
OUT = os.environ["SAJAG_OUT"]
os.environ.setdefault("SAJAG_USAGE", os.path.join(OUT, "claude_usage.json"))   # never the real ledger
os.makedirs(OUT, exist_ok=True)
