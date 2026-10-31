"""Offline tests for the Claude call path using a fake client shaped like the SDK."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import _testenv  # noqa: F401  (temp output folder)
import os, sys, json, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import social_parser as sp
from types import SimpleNamespace as NS

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
mock = json.load(open(os.path.join(ROOT, "data", "mock_responses_SYNTHETIC.json"), encoding="utf-8"))
posts = sp.load_posts(os.path.join(ROOT, "data", "sample_posts_SYNTHETIC.json"))

class FakeMessages:
    def __init__(self, mode): self.mode, self.calls = mode, []
    def create(self, **kw):
        self.calls.append(kw)
        assert kw["model"] == sp.CLAUDE_MODEL and kw["tools"][0]["name"] == "record_reports"
        assert "temperature" not in kw
        ids = [l.split('id="')[1].split('"')[0] for l in kw["messages"][0]["content"].splitlines()[1:]]
        reps = [r for r in mock if r["post_id"] in ids and r["post_id"] != "p05"]   # model "forgets" p05
        thinking = NS(type="thinking", thinking="...")
        if self.mode == "tool":
            return NS(content=[thinking, NS(type="tool_use", name="record_reports", input={"reports": reps})])
        if self.mode == "text":
            return NS(content=[thinking, NS(type="text", text="Here:\n" + json.dumps({"reports": reps}))])
        return NS(content=[NS(type="text", text="sorry")])

for mode in ("tool", "text"):
    fm = FakeMessages(mode)
    out = sp.call_claude(NS(messages=fm), posts)
    assert len(out) == 17, (mode, len(out))
    reports = sp.attach(posts, out)
    p05 = [r for r in reports if r["post_id"] == "p05"][0]
    assert p05.get("needs_manual_review") and p05["relevant"], p05
    q = sp.build_queues(reports)
    assert any("p05" in c["post_ids"] for c in q["action_queue"] + q["verify_first"]), "skipped post must stay visible"
    print(mode, "path OK")

fm = FakeMessages("garbage")
assert sp.call_claude(NS(messages=fm), posts[:3]) == [] and len(fm.calls) == 2
print("retry-then-empty OK")

# bad model output gets coerced
c = sp.clean({"post_id": 7, "urgency": "9", "category": "aliens", "people_count": "lots", "rumor_risk": "x"})
assert c["urgency"] == 5 and c["category"] == "other" and c["people_count"] is None and c["rumor_risk"] == "medium"
print("clean() coercion OK")

# txt input
t = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8")
t.write("post one\n\npost two\n"); t.close()
tp = sp.load_posts(t.name); assert [p["id"] for p in tp] == ["t001", "t002"]
print("txt loader OK")
print("ALL PARSER TESTS PASSED")
