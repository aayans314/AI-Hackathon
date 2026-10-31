"""Offline tests for doctor.py: runs, and maps API failures to the right fix."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import _testenv  # noqa: F401
import os, sys, subprocess, types
here = os.path.dirname(os.path.abspath(__file__)); root = os.path.join(here, ".."); sys.path.insert(0, root)
env = dict(os.environ); env.pop("ANTHROPIC_API_KEY", None)
r = subprocess.run([sys.executable, os.path.join(root, "doctor.py"), "--claude"], cwd=root, env=env,
                   capture_output=True, text=True, encoding="utf-8")
assert r.returncode == 0, r.stderr
assert "project files present, contents look right" in r.stdout, r.stdout
assert "Sajag build" in r.stdout
assert "Packages:" in r.stdout and "Next steps:" in r.stdout and "No API key" in r.stdout, r.stdout
print("doctor runs OK")

import shutil, tempfile                                     # doctor.py pasted into app.py (happened for real)
cp = os.path.join(tempfile.mkdtemp(), "proj")   # skip big/private files: TIFFs, outputs, .env, git
shutil.copytree(root, cp, ignore=shutil.ignore_patterns("outputs", "__pycache__", ".git", ".env", "lakes", "*.tif", "*.tiff"))
shutil.copy(os.path.join(cp, "doctor.py"), os.path.join(cp, "server.py"))
open(os.path.join(cp, "app.py"), "w").write("old streamlit app")
r2 = subprocess.run([sys.executable, os.path.join(cp, "doctor.py")], cwd=cp, env=env, capture_output=True, text=True, encoding="utf-8")
assert "WRONG    server.py" in r2.stdout and "contains the code of doctor.py" in r2.stdout, r2.stdout
assert "OLD      app.py" in r2.stdout, r2.stdout
shutil.rmtree(os.path.dirname(cp))
print("wrong file pasted into server.py is caught, old app.py flagged OK")

import doctor
os.environ["ANTHROPIC_API_KEY"] = "sk-ant-test"
def fake_sdk(exc=None, text="OK"):
    class Msgs:
        def create(self, **kw):
            assert kw["model"] == doctor.CLAUDE_MODEL and "temperature" not in kw
            if exc: raise exc
            return types.SimpleNamespace(content=[types.SimpleNamespace(type="text", text=text)],
                                         usage=types.SimpleNamespace(input_tokens=12, output_tokens=3))
    m = types.ModuleType("anthropic"); m.Anthropic = lambda: types.SimpleNamespace(messages=Msgs()); return m
cases = [(None, "Claude answered 'OK'"),
         (type("AuthenticationError", (Exception,), {})("Error code: 401 invalid x-api-key"), "key was rejected"),
         (type("BadRequestError", (Exception,), {})("Your credit balance is too low"), "Buy credits"),
         (TypeError("Could not resolve authentication method. Expected one of api_key"), ".env"),
         (type("NotFoundError", (Exception,), {})("Error code: 404 model not found"), "CLAUDE_MODEL"),
         (type("APIConnectionError", (Exception,), {})("Connection error."), "Wi-Fi")]
for exc, expect in cases:
    sys.modules["anthropic"] = fake_sdk(exc)
    ok, msg = doctor.claude_ping()
    assert expect in msg and ok == (exc is None), (expect, msg)
sys.modules["anthropic"] = fake_sdk(None, text="")
ok, msg = doctor.claude_ping(); assert ok and "Call succeeded" in msg, msg
print("error mapping OK")
print("DOCTOR TESTS PASSED")
