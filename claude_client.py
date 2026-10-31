"""Every Claude call goes through here: model and effort per job (config.TASKS), a spending cap,
and a ledger of what each call cost (data/claude_usage.json)."""
import json
import os
from datetime import datetime

from config import CLAUDE_BUDGET_USD, CLAUDE_MODEL, PRICES_PER_MTOK, TASKS, USAGE_FILE


def settings_for(task):
    """API extras for a job: effort always set; thinking off only when the job says so."""
    t = TASKS.get(task, TASKS["triage"])
    extra = {"output_config": {"effort": t["effort"]}}
    if t["thinking"] == "disabled":
        extra["thinking"] = {"type": "disabled"}
    return t["model"], extra


def price(model):
    # unknown model: charge the most expensive known price so the cap stays safe
    return PRICES_PER_MTOK.get(model, max(PRICES_PER_MTOK.values()))


class BudgetExceeded(RuntimeError):
    pass


NO_KEY = ("No API key. Put a line ANTHROPIC_API_KEY=sk-ant-... in a file named .env in the project folder, "
          "or run $env:ANTHROPIC_API_KEY=\"sk-ant-...\" in this window.")


def has_key():
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def explain(e):
    """Turn an API failure into one line that says what to do."""
    name, msg = type(e).__name__, str(e)
    low = msg.lower()
    if isinstance(e, BudgetExceeded):
        return msg
    if "could not resolve authentication" in low:
        return NO_KEY
    if "authentication" in name.lower() or "401" in msg:
        return "The key was rejected. Copy it again from platform.claude.com -> Settings -> API keys."
    if "credit" in low or "billing" in low or "balance" in low:
        return "No API credits left. Console: Settings -> Billing -> Buy credits (turn auto-reload off)."
    if "notfound" in name.lower() or "404" in msg or ("model" in low and "not" in low):
        return f"Model '{CLAUDE_MODEL}' isn't available to this key. Check CLAUDE_MODEL in config.py."
    if "ratelimit" in name.lower() or "429" in msg:
        return "Too many requests. Wait a minute and try again."
    if "connection" in name.lower() or "timeout" in name.lower():
        return "Couldn't reach Claude. Check the Wi-Fi."
    return f"{name}: {msg[:200]}"


def ledger():
    if os.path.exists(USAGE_FILE):
        try:
            return json.load(open(USAGE_FILE, encoding="utf-8"))
        except (ValueError, OSError):
            pass
    return {"total_usd": 0.0, "calls": []}


def spent():
    return float(ledger().get("total_usd", 0.0))


def _record(usage, purpose, model):
    led = ledger()
    tin = int(getattr(usage, "input_tokens", 0) or 0)
    tout = int(getattr(usage, "output_tokens", 0) or 0)
    pin, pout = price(model)
    cost = tin / 1e6 * pin + tout / 1e6 * pout
    led["calls"].append({"time": datetime.now().isoformat(timespec="seconds"), "purpose": purpose,
                         "model": model, "input_tokens": tin, "output_tokens": tout, "usd": round(cost, 6)})
    led["total_usd"] = round(led.get("total_usd", 0.0) + cost, 6)
    os.makedirs(os.path.dirname(USAGE_FILE), exist_ok=True)
    json.dump(led, open(USAGE_FILE, "w", encoding="utf-8"), indent=1)
    print(f"  [claude {model.replace('claude-', '')}] {purpose}: {tin} in + {tout} out tokens = ${cost:.4f} "
          f"(total ${led['total_usd']:.4f} of ${CLAUDE_BUDGET_USD:.2f} cap)")
    return cost


def create(client, purpose, task="triage", **kw):
    """client.messages.create with the job's model and effort. Refuses to run past the cap."""
    if spent() >= CLAUDE_BUDGET_USD:
        raise BudgetExceeded(f"Spending cap reached (${spent():.4f} of ${CLAUDE_BUDGET_USD:.2f}). "
                             f"Raise CLAUDE_BUDGET_USD in config.py, or run without Claude.")
    model, extra = settings_for(task)
    kw.setdefault("model", model)
    try:
        resp = client.messages.create(**kw, **extra)
    except Exception as e:  # if a model ever rejects these settings, retry once with defaults
        msg = str(e).lower()
        if "400" in msg and any(k in msg for k in ("thinking", "effort", "output_config")):
            print("  [claude] effort/thinking settings rejected; retrying with defaults")
            resp = client.messages.create(**kw)
        else:
            raise
    _record(getattr(resp, "usage", None), purpose, kw["model"])
    return resp
