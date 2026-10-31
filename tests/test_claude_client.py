"""Per-job model/effort, per-model cost, fallback if settings are rejected, spending cap."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import _testenv  # noqa: F401
import os, sys, json
from types import SimpleNamespace as NS
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import claude_client as cc
from config import USAGE_FILE, CLAUDE_BUDGET_USD, TASKS, PRICES_PER_MTOK
assert "sajag_test_out" in USAGE_FILE, USAGE_FILE          # tests never touch the real ledger
if os.path.exists(USAGE_FILE): os.remove(USAGE_FILE)

seen = []
class Msgs:
    def __init__(self, reject=False): self.reject = reject
    def create(self, **kw):
        seen.append(kw)
        if self.reject and "output_config" in kw:
            raise Exception("Error code: 400 - output_config.effort: not supported")
        return NS(content=[], usage=NS(input_tokens=2000, output_tokens=1000))

total = 0.0
for task in ("triage", "alert", "ping"):
    cc.create(NS(messages=Msgs()), task, task=task, max_tokens=10, messages=[])
    k, t = seen[-1], TASKS[task]
    assert k["model"] == t["model"] and k["output_config"] == {"effort": t["effort"]}, (task, k)
    assert ("thinking" in k) == (t["thinking"] == "disabled"), (task, k)
    pin, pout = PRICES_PER_MTOK[t["model"]]
    total += (2000 * pin + 1000 * pout) / 1e6
assert abs(cc.spent() - total) < 1e-9, (cc.spent(), total)
calls = json.load(open(USAGE_FILE))["calls"]
assert [c["model"] for c in calls] == [TASKS[x]["model"] for x in ("triage", "alert", "ping")]
print(f"per-job model/effort and per-model cost OK (sonnet call = ${(2000*2+1000*10)/1e6:.4f})")

cc.create(NS(messages=Msgs(reject=True)), "retry", task="triage", max_tokens=10, messages=[])
assert "output_config" not in seen[-1] and len(json.load(open(USAGE_FILE))["calls"]) == 4
print("fallback when settings rejected OK")

assert cc.price("claude-unknown-9") == max(PRICES_PER_MTOK.values())   # unknown model priced safely high
json.dump({"total_usd": CLAUDE_BUDGET_USD, "calls": []}, open(USAGE_FILE, "w"))
try:
    cc.create(NS(messages=Msgs()), "over", max_tokens=10, messages=[]); raise AssertionError("cap not enforced")
except cc.BudgetExceeded as e:
    assert "cap" in str(e)
print("spending cap OK")
os.remove(USAGE_FILE)
print("CLAUDE CLIENT TESTS PASSED")
