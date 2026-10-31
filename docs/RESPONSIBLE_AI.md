# Responsible design: the hackathon's three questions

## 1. Who is this for, and why do they need it?

- **Ward and district disaster officials and forecasters** along the Bhotekoshi–Trishuli and in the
  Kathmandu Valley. On 26 Aug 2026 the upstream gauges were destroyed before crossing their thresholds and
  the warning arrived by telephone. They need signals that don't depend on a gauge surviving or a person
  being at their post, and a fast way to turn a signal into a clear message.
- **Dispatchers and volunteers** during a flood, when thousands of posts arrive in English, Nepali and
  romanized Nepali. No team can read them all; missing one person on a roof matters.
- **Glacial-lake monitoring teams**, who must decide which of dozens of lakes gets sensors first.
- **People living along the river**, who receive the alerts. They are the reason every alert is in Nepali
  and every number is checked.

## 2. What could go wrong, and what do we do about it?

| Risk | Why it matters | What Sajag does |
|---|---|---|
| False alarms | People stop listening | A person approves every alert; the model's false-alarm rate (≈12 days/yr) is shown next to its hit rate |
| Missed floods | Deaths | We say plainly what the model cannot see (avalanche/GLOF floods) and add other signals: lake growth, silent gauges, surge replay |
| AI invents a number in an alert | Wrong time or place sends people the wrong way | Every number/time in the draft is checked against the source data and flagged; facts given to the AI are shown |
| Over-trust in a polished draft | Automation bias | Drafts are labelled as drafts; the reviewer edits in place; the log keeps AI draft and final text side by side |
| Rumors ("the dam burst!") | Panic, wasted rescue trips | Unconfirmed second-hand claims go to "verify first", never to the action queue |
| Prompt injection in posts | Someone games the queue | Posts are untrusted data; embedded instructions are ignored and flagged as manipulation |
| A post silently dropped | Someone never gets help | Skipped posts become "manual review" records; nothing disappears |
| Online-only bias | Poor and remote communities post less; ranking could favour the connected | Ranking is a suggestion; dispatcher sees all queues; field reports and calls must stay a parallel channel |
| Missing-person privacy | Names and locations of vulnerable people; trafficking risk after disasters | Separate queue for volunteers only; Claude answers cached locally, `claude_cache.json` kept out of git |
| Wrong lake outline | A false trend sends sensors to the wrong lake | QA flags + a named person accepts/rejects each outline; sensitivity range reported |
| Nepali quality | A confusing alert is a failed alert | A Nepali speaker reviews every alert before approval |
| Simulated data mistaken for real | Overclaiming | Every output says simulated vs gauged, observed vs estimated; synthetic files are named `_SYNTHETIC` |
| Energy use of AI | AI's footprint is real and growing | Forecast and satellite steps run on a laptop; Claude is used only for language, with the smallest model |

## 3. How does it help people rather than decide for them?

The AI never sends, dispatches, or concludes. It:
- **watches** (river flow, lake growth, silent gauges),
- **reads** (posts no team could read in time),
- **drafts** (English and Nepali alerts),
- **explains** (why a post ranks high, what each number is based on, what it cannot see).

People decide, by name, and the decision is logged:
- which lake outlines are right (`review.json`),
- whether an alert goes out, and in what words (`alert_log.jsonl`),
- which rescue goes first (the dispatcher works from a suggested order),
- whether a family moves (Rebuild vision: information, never an instruction).

## What must remain human (our answer)

Decisions where being wrong costs lives or homes, and where accountability has to sit with a person:
warning a town, choosing who is rescued first, and leaving ancestral land. AI should make those decisions
faster and better informed, and it should be honest about what it cannot see.
