"""Check that everything is ready, and say exactly what to run next.

Usage:
  python doctor.py            # offline checks
  python doctor.py --claude   # also makes ONE tiny real Claude call to prove the API key works (~0.001 USD)
"""
import argparse
import glob
import importlib
import os
import sys

from config import BUILD, CLAUDE_MODEL, OUT_DIR, ROOT, STATIONS

PROJECT_FILES = ["server.py", "sim.py", "simulate.py", "add_rivers.py", "tests/test_rivers.py", "get_map.py",
                 "tests/test_map.py", "web/index.html", "web/app.js", "web/style.css", "config.py", "doctor.py", "draft_alert.py", "features.py", "fetch_data.py",
                 "ndwi_lakes.py", "predict_now.py", "social_parser.py", "surge_eta.py", "train_forecast.py",
                 "requirements.txt", "README.md", "JOURNAL.md", ".gitignore",
                 "docs/ARCHITECTURE.md", "docs/DEMO_SCRIPT.md", "docs/RESPONSIBLE_AI.md", "docs/SOURCES.md",
                 "data/sample_posts_SYNTHETIC.json", "data/mock_responses_SYNTHETIC.json",
                 "data/sim_posts_SYNTHETIC.json", "data/sim_mock_SYNTHETIC.json",
                 "tests/_testenv.py", "tests/run_all.py", "tests/make_synthetic_series.py", "tests/test_offline.py",
                 "tests/test_parser.py", "tests/test_ndwi.py", "tests/test_surge.py", "tests/test_alert.py",
                 "tests/test_server.py", "tests/test_sim.py", "tests/test_doctor.py",
                 "claude_client.py", "tests/test_claude_client.py", "tests/test_keys.py"]

# Text each file must contain. Catches a file pasted into the wrong place (e.g. doctor.py saved as app.py).
# Stored in two halves and joined at runtime, so this file never contains another file's signature.
_SIG = {"server.py": ("def make", "_server("), "sim.py": ("class S", "im:"), "simulate.py": ("def find", "_server("),
        "tests/test_sim.py": ("SIM TESTS", " PASSED"), "add_rivers.py": ("def probe", "_best("),
        "tests/test_rivers.py": ("RIVERS TESTS", " PASSED"), "get_map.py": ("def simpl", "ify(pts, tol)"),
        "tests/test_map.py": ("MAP TESTS", " PASSED"), "web/app.js": ("function renderAdmin", "Shell()"),
        "web/index.html": ('<div id="a', 'pp"></div>'), "web/style.css": (".band", "-row"), "config.py": ("BUILD", " = "), "doctor.py": ("def check", "_project"),
        "draft_alert.py": ("def nepali", "_warnings"), "features.py": ("def build", "_features"),
        "fetch_data.py": ("def fetch", "_discharge"), "ndwi_lakes.py": ("def lake", "_mask"),
        "predict_now.py": ("def ass", "ess("), "social_parser.py": ("def build", "_queues"),
        "surge_eta.py": ("CHECKPOINTS", " = ["), "train_forecast.py": ("def event", "_eval"),
        "claude_client.py": ("class Budget", "Exceeded"), "tests/run_all.py": ("ALL TESTS", " PASSED"),
        "tests/test_server.py": ("SERVER TESTS", " PASSED"), "tests/test_alert.py": ("ALERT TESTS", " PASSED"),
        "tests/test_parser.py": ("ALL PARSER", " TESTS PASSED"), "tests/test_ndwi.py": ("NDWI TESTS", " PASSED"),
        "tests/test_surge.py": ("SURGE TESTS", " PASSED"), "tests/test_offline.py": ("assess tests", " OK"),
        "tests/test_doctor.py": ("DOCTOR TESTS", " PASSED"),
        "tests/test_claude_client.py": ("CLAUDE CLIENT", " TESTS PASSED"),
        "tests/test_keys.py": ("KEY TESTS", " PASSED"), "tests/_testenv.py": ("outputs to a temp", " folder"),
        "tests/make_synthetic_series.py": ("TEST FIXTURE", " ONLY")}
SIGNATURES = {f: a + b for f, (a, b) in _SIG.items()}

PACKAGES = [("requests", "requests"), ("pandas", "pandas"), ("numpy", "numpy"), ("sklearn", "scikit-learn"),
            ("joblib", "joblib"), ("matplotlib", "matplotlib"), ("scipy", "scipy"), ("tifffile", "tifffile"),
            ("PIL", "Pillow"), ("anthropic", "anthropic")]
LEFTOVERS = ["app.py", "tests/test_app.py"]   # old Streamlit dashboard, replaced by server.py + web/


def check_project():
    missing = [f for f in PROJECT_FILES if not os.path.exists(os.path.join(ROOT, f))]
    for f in missing:
        print(f"  MISSING  {f}")
    wrong = []
    for f, sig in SIGNATURES.items():
        p = os.path.join(ROOT, f)
        if f in missing or not os.path.exists(p):
            continue
        text = open(p, encoding="utf-8", errors="replace").read()
        if sig not in text:
            looks = [g for g, s in SIGNATURES.items() if g != f and s in text]
            hint = f" (it contains the code of {looks[0]})" if looks else ""
            print(f"  WRONG    {f}: this isn't the right file{hint}. Paste {f} again.")
            wrong.append(f)
    for f in LEFTOVERS:
        if os.path.exists(os.path.join(ROOT, f)):
            print(f"  OLD      {f}: not used any more (the dashboard is now server.py + web/). Delete it.")
    if not missing and not wrong:
        print(f"  ok       all {len(PROJECT_FILES)} project files present, contents look right")
    return missing + wrong


def check_packages():
    missing = []
    for mod, pipname in PACKAGES:
        try:
            m = importlib.import_module(mod)
            print(f"  ok       {pipname:<13} {getattr(m, '__version__', '')}")
        except Exception:
            print(f"  MISSING  {pipname}")
            missing.append(pipname)
    return missing


def check_files():
    todo = []
    data = os.path.join(ROOT, "data")
    for key in STATIONS:
        csv = os.path.join(data, f"{key}.csv")
        model = os.path.join(OUT_DIR, f"model_{key}.joblib")
        if os.path.exists(csv) or os.path.exists(model):
            print(f"  {key:<20} data {'yes' if os.path.exists(csv) else 'no ':<3}  "
                  f"model {'yes' if os.path.exists(model) else 'no'}")
            if not os.path.exists(model):
                todo.append(f"python train_forecast.py --station {key}")
    if not any(os.path.exists(os.path.join(OUT_DIR, f"model_{k}.joblib")) for k in STATIONS):
        todo.append("python fetch_data.py --stations trishuli_betrawati  (then train_forecast.py)")
    lakes = os.path.join(data, "lakes")
    for d in sorted(glob.glob(os.path.join(lakes, "*"))):
        if os.path.isdir(d):
            tifs = [f for f in os.listdir(d) if f.lower().endswith((".tif", ".tiff"))]
            rev = os.path.exists(os.path.join(d, "review.json"))
            print(f"  lake {os.path.basename(d):<15} {len(tifs)} TIFFs, human review {'saved' if rev else 'NOT done'}")
            if not rev:
                todo.append(f"review outlines: python ndwi_lakes.py --lake {os.path.basename(d)} --accept <dates> --by \"Name\"")
    outputs = {"surge_eta.json": "python surge_eta.py",
               "lakes_summary.json": "python ndwi_lakes.py",
               "triage.json": "python social_parser.py --input data/sample_posts_SYNTHETIC.json --mock"}
    for k in STATIONS:
        if os.path.exists(os.path.join(OUT_DIR, f"model_{k}.joblib")):
            outputs[f"prediction_{k}.json"] = f"python predict_now.py --station {k}"
    for name, cmd in outputs.items():
        here = os.path.exists(os.path.join(OUT_DIR, name))
        print(f"  {'ok     ' if here else 'missing'}  outputs/{name}")
        if not here:
            todo.append(cmd)
    cache = os.path.exists(os.path.join(data, "claude_cache.json"))
    print(f"  {'ok     ' if cache else 'missing'}  data/claude_cache.json (real Claude triage answers for offline demo)")
    if not cache:
        todo.append("after the API key: python social_parser.py --input data/sample_posts_SYNTHETIC.json --save-cache")
    return todo


def claude_ping():
    """One tiny real call. Returns (ok, message)."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        import claude_client
        if os.environ.get("SAJAG_NO_DOTENV"):   # tests: .env is skipped on purpose (no real calls, no cost)
            return False, "No API key in test mode (.env is skipped on purpose)."
        env_file = os.path.join(ROOT, ".env")
        if os.path.exists(env_file):
            raw = open(env_file, "rb").read()
            text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8-sig", "replace")
            if "ANTHROPIC_API_KEY" not in text:
                return False, (".env exists but has no ANTHROPIC_API_KEY line. It must be exactly: "
                               "ANTHROPIC_API_KEY=sk-ant-...  (no spaces, no quotes needed)")
            return False, ".env has an ANTHROPIC_API_KEY line but its value is empty. Paste the key after the = sign."
        return False, claude_client.NO_KEY
    try:
        import anthropic
    except ImportError:
        return False, "anthropic package missing: pip install anthropic"
    try:
        import claude_client
        r = claude_client.create(anthropic.Anthropic(), "doctor ping", task="ping", max_tokens=512,
                                 messages=[{"role": "user", "content": "Reply with the word OK."}])
        text = "".join(getattr(b, "text", "") for b in r.content).strip()
        u = getattr(r, "usage", None)
        said = f"Claude answered '{text[:40]}'" if text else "Call succeeded (reply used its token budget thinking)"
        return True, f"{said} using {CLAUDE_MODEL}" + (
            f" ({u.input_tokens} in / {u.output_tokens} out tokens)" if u else "")
    except Exception as e:  # map the common failures to a fix
        import claude_client
        return False, f"{type(e).__name__}: {str(e)[:200]}\n  -> {claude_client.explain(e)}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--claude", action="store_true", help="make one tiny real API call")
    a = ap.parse_args()
    print(f"Sajag build {BUILD}")
    print(f"Python {sys.version.split()[0]} {'ok' if sys.version_info >= (3, 10) else '(need 3.10+ for anthropic)'}")
    print(f"Outputs folder: {OUT_DIR}")
    print("\nProject files:")
    missing_files = check_project()
    print("\nPackages:")
    missing = check_packages()
    src = os.environ.get("SAJAG_KEY_SOURCE", "this window")
    print(f"\nAPI key: {('set (from ' + src + ')') if os.environ.get('ANTHROPIC_API_KEY') else 'NOT set (Claude steps will use template / saved answers)'}")
    try:
        import claude_client
        from config import CLAUDE_BUDGET_USD
        from config import TASKS
        print(f"Claude spend so far: ${claude_client.spent():.4f} of ${CLAUDE_BUDGET_USD:.2f} cap")
        print("Claude per job: " + ", ".join(f"{k} = {v['model'].replace('claude-', '')} ({v['effort']})"
                                             for k, v in TASKS.items()))
    except Exception:
        pass
    print("\nData and outputs:")
    todo = check_files()
    if a.claude:
        ok, msg = claude_ping()
        print(f"\nLive Claude check: {'OK' if ok else 'FAILED'}\n  {msg}")
    print("\nNext steps:")
    if missing_files:
        print("  Fix the files marked MISSING / WRONG above first (paste the right file at that path).")
    if missing:
        print(f"  python -m pip install {' '.join(missing)}")
    for t in dict.fromkeys(todo):
        print(f"  {t}")
    if not missing and not todo and not missing_files:
        print("  All set. Run: python server.py")


if __name__ == "__main__":
    main()
