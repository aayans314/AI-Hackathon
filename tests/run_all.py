"""Run every offline test. Usage: python tests/run_all.py"""
import subprocess, sys, os, shutil, tempfile
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # print Nepali in failure output safely
except (AttributeError, ValueError):
    pass
tmp_out = tempfile.mkdtemp(prefix="sajag_test_out_")   # tests never touch ./outputs
env = dict(os.environ, PYTHONIOENCODING="utf-8", SAJAG_OUT=tmp_out,
           SAJAG_USAGE=os.path.join(tmp_out, "claude_usage.json"), SAJAG_NO_DOTENV="1")
env.pop("ANTHROPIC_API_KEY", None)   # tests are offline: no real Claude calls, no cost
here = os.path.dirname(os.path.abspath(__file__)); root = os.path.join(here, "..")
steps = [[sys.executable, os.path.join(here, "make_synthetic_series.py")],
         [sys.executable, os.path.join(root, "train_forecast.py"), "--station", "_synthetic_test"],
         [sys.executable, os.path.join(here, "test_offline.py")],
         [sys.executable, os.path.join(here, "test_parser.py")],
         [sys.executable, os.path.join(here, "test_ndwi.py")],
         [sys.executable, os.path.join(here, "test_surge.py")],
         [sys.executable, os.path.join(here, "test_alert.py")],
         [sys.executable, os.path.join(here, "test_server.py")],
         [sys.executable, os.path.join(here, "test_sim.py")],
         [sys.executable, os.path.join(here, "test_rivers.py")],
         [sys.executable, os.path.join(here, "test_map.py")],
         [sys.executable, os.path.join(here, "test_doctor.py")],
         [sys.executable, os.path.join(here, "test_claude_client.py")],
         [sys.executable, os.path.join(here, "test_keys.py")],
         [sys.executable, os.path.join(root, "social_parser.py"), "--input",
          os.path.join(root, "data", "sample_posts_SYNTHETIC.json"), "--mock"]]
missing = [s[1] for s in steps if not os.path.exists(s[1])]
if missing:
    for m in missing:
        print(f"MISSING {os.path.relpath(m, root)}")
    print("Your copy is behind. Extract the latest sajag_sync.zip into the project root (allow overwrite).")
    sys.exit(1)
for s in steps:
    r = subprocess.run(s, cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    name = os.path.basename(s[1])
    if r.returncode != 0:
        print(f"FAIL {name}\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}"); sys.exit(1)
    print(f"ok   {name}")
shutil.rmtree(tmp_out, ignore_errors=True)
print("ALL TESTS PASSED")
