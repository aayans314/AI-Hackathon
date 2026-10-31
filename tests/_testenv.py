"""Import first in every test: sends all outputs to a temp folder, never to ./outputs."""
import os
import tempfile

if not os.environ.get("SAJAG_OUT"):
    os.environ["SAJAG_OUT"] = tempfile.mkdtemp(prefix="sajag_test_out_")
OUT = os.environ["SAJAG_OUT"]
os.makedirs(OUT, exist_ok=True)
