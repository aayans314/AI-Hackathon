""".env loading (UTF-8, BOM, UTF-16), no override, tests never load it; clear no-key messages, no tracebacks."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import _testenv  # noqa: F401
import os, sys, tempfile, subprocess
here = os.path.dirname(os.path.abspath(__file__)); root = os.path.join(here, ".."); sys.path.insert(0, root)
import config, claude_client

tmp = tempfile.mkdtemp()
cases = {"utf8": ("# my key\nANTHROPIC_API_KEY=sk-ant-aaa\n", "utf-8"),
         "bom": ('ANTHROPIC_API_KEY="sk-ant-bbb"\r\n', "utf-8-sig"),
         "utf16": ("ANTHROPIC_API_KEY='sk-ant-ccc'\r\n", "utf-16")}       # PowerShell 5 Out-File default
for name, (text, enc) in cases.items():
    p = os.path.join(tmp, f"{name}.env"); open(p, "w", encoding=enc, newline="").write(text)
    os.environ.pop("ANTHROPIC_API_KEY", None); os.environ.pop("SAJAG_NO_DOTENV", None)
    config._load_dotenv(p)
    assert os.environ.get("ANTHROPIC_API_KEY") == "sk-ant-" + {"utf8": "aaa", "bom": "bbb", "utf16": "ccc"}[name], name
print(".env in UTF-8 / BOM / UTF-16 OK")
for line in ('$env:ANTHROPIC_API_KEY="sk-ant-ps"', "export ANTHROPIC_API_KEY=sk-ant-ps", "ANTHROPIC_API_KEY = sk-ant-ps"):
    p = os.path.join(tmp, "shell.env"); open(p, "w").write(line + "\n")
    os.environ.pop("ANTHROPIC_API_KEY", None); config._load_dotenv(p)
    assert os.environ.get("ANTHROPIC_API_KEY") == "sk-ant-ps", line
print(".env lines pasted from PowerShell / bash OK")

os.environ["ANTHROPIC_API_KEY"] = "from-window"; config._load_dotenv(os.path.join(tmp, "utf8.env"))
assert os.environ["ANTHROPIC_API_KEY"] == "from-window"; print("window key wins over .env OK")
os.environ.pop("ANTHROPIC_API_KEY"); os.environ["SAJAG_NO_DOTENV"] = "1"; config._load_dotenv(os.path.join(tmp, "utf8.env"))
assert "ANTHROPIC_API_KEY" not in os.environ; print("tests never load .env OK")

assert ".env" in claude_client.explain(TypeError("Could not resolve authentication method. Expected one of api_key"))
env = dict(os.environ); env.pop("ANTHROPIC_API_KEY", None); env["SAJAG_NO_DOTENV"] = "1"
r = subprocess.run([sys.executable, os.path.join(root, "social_parser.py"), "--input",
                    os.path.join(root, "data", "sample_posts_SYNTHETIC.json"), "--save-cache",
                    os.path.join(_testenv.OUT, "cache.json")], cwd=root, env=env, capture_output=True, text=True, encoding="utf-8")
assert r.returncode != 0 and ".env" in r.stderr + r.stdout and "Traceback" not in r.stderr, r.stderr
print("parser without key: one clear line, no traceback OK")
subprocess.run([sys.executable, os.path.join(root, "surge_eta.py")], cwd=root, env=env, capture_output=True, check=True)
r = subprocess.run([sys.executable, os.path.join(root, "draft_alert.py"), "--source", "surge", "--decision", "approve",
                    "--reviewer", "t"], cwd=root, env=env, capture_output=True, text=True, encoding="utf-8")
assert r.returncode == 0 and "No API key, so using the standard wording" in r.stdout, r.stdout + r.stderr
print("alert without key: standard wording, clear note OK")
print("KEY TESTS PASSED")
