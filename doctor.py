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

from config import CLAUDE_MODEL, OUT_DIR, ROOT, STATIONS

PROJECT_FILES = ["app.py", "config.py", "doctor.py", "draft_alert.py", "features.py", "fetch_data.py",
                 "ndwi_lakes.py", "predict_now.py", "social_parser.py", "surge_eta.py", "train_forecast.py",
                 "requirements.txt", "README.md", "JOURNAL.md", ".gitignore",
                 "docs/ARCHITECTURE.md", "docs/DEMO_SCRIPT.md", "docs/RESPONSIBLE_AI.md", "docs/SOURCES.md",
                 "data/sample_posts_SYNTHETIC.json", "data/mock_responses_SYNTHETIC.json",
                 "tests/_testenv.py", "tests/run_all.py", "tests/make_synthetic_series.py", "tests/test_offline.py",
                 "tests/test_parser.py", "tests/test_ndwi.py", "tests/test_surge.py", "tests/test_alert.py",
                 "tests/test_app.py", "tests/test_doctor.py"]

PACKAGES = [("requests", "requests"), ("pandas", "pandas"), ("numpy", "numpy"), ("sklearn", "scikit-learn"),
            ("joblib", "joblib"), ("matplotlib", "matplotlib"), ("scipy", "scipy"), ("tifffile", "tifffile"),
            ("PIL", "Pillow"), ("anthropic", "anthropic"), ("streamlit", "streamlit")]


def check_project():
    missing = [f for f in PROJECT_FILES if not os.path.exists(os.path.join(ROOT, f))]
    for f in missing:
        print(f"  MISSING  {f}")
    if not missing:
        print(f"  ok       all {len(PROJECT_FILES)} project files present")
    return missing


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
        return False, ("ANTHROPIC_API_KEY is not set. PowerShell: $env:ANTHROPIC_API_KEY=\"sk-ant-...\" "
                       "(Mac/Linux: export ANTHROPIC_API_KEY=sk-ant-...), in the same window you run Python from.")
    try:
        import anthropic
    except ImportError:
        return False, "anthropic package missing: pip install anthropic"
    try:
        r = anthropic.Anthropic().messages.create(model=CLAUDE_MODEL, max_tokens=512,  # room for adaptive thinking
                                                  messages=[{"role": "user", "content": "Reply with the word OK."}])
        text = "".join(getattr(b, "text", "") for b in r.content).strip()
        u = getattr(r, "usage", None)
        said = f"Claude answered '{text[:40]}'" if text else "Call succeeded (reply used its token budget thinking)"
        return True, f"{said} using {CLAUDE_MODEL}" + (
            f" ({u.input_tokens} in / {u.output_tokens} out tokens)" if u else "")
    except Exception as e:  # map the common failures to a fix
        name, msg = type(e).__name__, str(e)
        low = msg.lower()
        if "authentication" in name.lower() or "401" in msg:
            fix = "The key was rejected. Copy it again from platform.claude.com -> Settings -> API keys."
        elif "credit" in low or "billing" in low or "balance" in low:
            fix = "No API credits. Buy credits in the Console: Settings -> Billing -> Buy credits."
        elif "notfound" in name.lower() or "404" in msg or ("model" in low and "not" in low):
            fix = f"Model '{CLAUDE_MODEL}' not available to this key. Check config.py CLAUDE_MODEL."
        elif "ratelimit" in name.lower() or "429" in msg:
            fix = "Rate limited. Wait a minute and retry."
        elif "connection" in name.lower() or "timeout" in name.lower():
            fix = "Could not reach the API. Check the Wi-Fi."
        else:
            fix = "Unexpected error; paste this message."
        return False, f"{name}: {msg[:300]}\n  -> {fix}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--claude", action="store_true", help="make one tiny real API call")
    a = ap.parse_args()
    print(f"Python {sys.version.split()[0]} {'ok' if sys.version_info >= (3, 10) else '(need 3.10+ for anthropic)'}")
    print(f"Outputs folder: {OUT_DIR}")
    print("\nProject files:")
    missing_files = check_project()
    print("\nPackages:")
    missing = check_packages()
    print(f"\nAPI key: {'set' if os.environ.get('ANTHROPIC_API_KEY') else 'NOT set (Claude steps will use template / saved answers)'}")
    print("\nData and outputs:")
    todo = check_files()
    if a.claude:
        ok, msg = claude_ping()
        print(f"\nLive Claude check: {'OK' if ok else 'FAILED'}\n  {msg}")
    print("\nNext steps:")
    if missing_files:
        print("  Extract the latest sajag_sync.zip into the project root (allow overwrite).")
    if missing:
        print(f"  python -m pip install {' '.join(missing)}")
    for t in dict.fromkeys(todo):
        print(f"  {t}")
    if not missing and not todo and not missing_files:
        print("  All set. Run: python -m streamlit run app.py")


if __name__ == "__main__":
    main()
