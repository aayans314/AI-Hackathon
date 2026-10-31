"""Run every offline test. Usage: python tests/run_all.py"""
import subprocess, sys, os
here = os.path.dirname(os.path.abspath(__file__)); root = os.path.join(here, "..")
steps = [[sys.executable, os.path.join(here, "make_synthetic_series.py")],
         [sys.executable, os.path.join(root, "train_forecast.py"), "--station", "_synthetic_test"],
         [sys.executable, os.path.join(here, "test_offline.py")],
         [sys.executable, os.path.join(here, "test_parser.py")],
         [sys.executable, os.path.join(root, "social_parser.py"), "--input",
          os.path.join(root, "data", "sample_posts_SYNTHETIC.json"), "--mock"]]
for s in steps:
    r = subprocess.run(s, cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace")
    name = os.path.basename(s[1])
    if r.returncode != 0:
        print(f"FAIL {name}\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}"); sys.exit(1)
    print(f"ok   {name}")
print("ALL TESTS PASSED")