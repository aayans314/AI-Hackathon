"""Offline checks for surge_eta: observed points exact, monotonic, shifting, silence alarm."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import _testenv  # noqa: F401  (temp output folder)
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import surge_eta as s
rows = {r["place"]: r for r in s.eta_table("Rasuwagadhi (border)", "08:40")}
assert rows["Betrawati"]["eta"] == "09:20" and rows["Devghat"]["eta"] == "15:20" and rows["Syaphrubesi"]["eta"] == "08:50"
w = [r["warning_min"] for r in s.eta_table("Rasuwagadhi (border)", "08:40")]
assert w == sorted(w), w                                         # further downstream = more warning
later = {r["place"]: r for r in s.eta_table("Betrawati", "09:20")}
assert "Syaphrubesi" not in later and later["Devghat"]["warning_min"] == 360    # 09:20 -> 15:20
sat = {r["place"]: r for r in s.eta_table("Rasuwagadhi (border)", "08:40", 18)}
assert sat["Betrawati"]["warning_if_satellite_min"] == 40 + 18 * 60
assert s.silent_station_check(["08:40"], now="09:15")["alarm"] and not s.silent_station_check(["08:40"], now="08:50")["alarm"]
print("SURGE TESTS PASSED")
