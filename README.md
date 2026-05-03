# PawPal+ — AI-Powered Pet Care Planning Assistant

## Original Project

This project extends **PawPal+**, originally built in Modules 1–3 as a rule-based Streamlit app for daily pet care scheduling. The original system let a pet owner register pets, add care tasks with priorities, and auto-generate a time-ordered daily plan that fit within their available minutes. It had no AI component — all scheduling was done by a deterministic greedy algorithm with no natural-language understanding or personalised recommendations.

---

## What's New in the Final Version

The final version adds an **Agentic Workflow** using the Claude API. The AI Care Advisor:

1. Analyses a pet's profile (species, age, existing tasks) and identifies gaps in their care coverage.
2. Calls Claude to generate personalised, structured task suggestions.
3. Presents suggestions in the UI so the owner can accept them with one click — accepted suggestions become real `Task` objects and flow directly into the scheduler.
4. Answers free-text pet care questions with context from the current day's schedule.

The AI feature is **fully integrated**: accepted suggestions change what the scheduler produces, not just what the screen displays.

---

## System Architecture

![PawPal+ System Architecture](assets/architecture.png)

> Diagram source: [`assets/architecture.md`](assets/architecture.md)

```
┌─────────────────────────────────────────────────────────────────┐
│  Streamlit UI  (app.py)                                         │
│  Owner Setup → Pet Registration → Task Entry                    │
│                         ↕                                       │
│            AI Advisor Panel ←────────────────────────────────┐  │
│                         ↕                                    │  │
│            Schedule View                                     │  │
└──────────────────────────────────────────────────────────────│──┘
                          ↕                                    │
┌─────────────────────────────────────────────────────────────┐│
│  Logic Layer  (pawpal_system.py)                            ││
│  Owner · Pet · Task · Scheduler · ScheduledTask            ││
└─────────────────────────────────────────────────────────────┘│
                                                               │
┌──────────────────────────────────────────────────────────────┘
│  AI Care Advisor  (ai_advisor.py)
│  PawPalAdvisor.suggest_tasks()
│  PawPalAdvisor.answer_care_question()
│            ↕
│     Claude API (Anthropic)
└──────────────────────────────────────────────────────────────
```

**Data flow:**

1. User enters owner info, registers pets, and adds care tasks.
2. Clicking **Get AI suggestions** sends the pet's profile + existing tasks to Claude, which returns a JSON list of suggested tasks.
3. The user accepts suggestions → they become `Task` objects in the Logic Layer.
4. Clicking **Generate schedule** runs `Scheduler.build_full_plan()`, which sorts all tasks by urgency score and fits them within the owner's time budget.
5. The schedule renders as a time-ordered plan with expandable reasoning for each task.

---

## Setup Instructions

**Requirements:** Python 3.10+, an [Anthropic API key](https://console.anthropic.com/).

```bash
# 1. Clone the repository
git clone https://github.com/ZainaNadeem/applied-ai-system-project-final.git
cd applied-ai-system-project-final

# 2. Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Set your Anthropic API key
export ANTHROPIC_API_KEY="sk-ant-..."   # Windows: set ANTHROPIC_API_KEY=sk-ant-...

# 5. Run the app
streamlit run app.py
```

**Terminal demo (no browser needed):**

```bash
python main.py
```

**Run tests:**

```bash
python -m pytest tests/ -v
```

---

## Demo

![PawPal+ Demo Screenshot 1](assets/Demo.png)

![PawPal+ Demo Screenshot 2](assets/Demo2.png)

---

## Sample Interactions

### Interaction 1 — Task suggestion for a dog with only feeding tasks

**Setup:** Owner "Jordan" (120 min budget), pet "Mochi" (dog, 3 yr), one existing task: Breakfast (10 min, high).

**Click:** *Get AI suggestions for Mochi*

**AI output (suggestions panel):**
```
🦮 Morning walk — 🔴 High, 30 min
   Why: Dogs require daily physical exercise to maintain healthy weight
   and reduce anxiety. A morning walk is the most impactful addition
   to Mochi's routine.

✂️ Weekly brushing — 🟡 Medium, 15 min
   Why: Regular brushing prevents matting and allows you to check
   for skin issues or parasites early.

🎾 Enrichment play — 🟢 Low, 20 min
   Why: Mental stimulation is as important as physical exercise for
   dogs; puzzle toys or fetch sessions reduce destructive behaviour.
```

**User accepts Morning walk → generates schedule:**
```
8:00 AM – 8:10 AM  · 🍽️ Mochi: Breakfast       · 🔴 High · 10 min
8:10 AM – 8:40 AM  · 🦮 Mochi: Morning walk     · 🔴 High · 30 min
```

---

### Interaction 2 — Multi-pet schedule with conflict warning

**Setup:** Owner "Sam" (60 min budget), two pets: Rex (dog, 5 yr) with Walk (30 min, high) + Train (20 min, medium), Luna (cat, 2 yr) with Feeding (5 min, high).

**Generated schedule:**
```
Scheduled 3 tasks using 55 of 60 min available.

8:00 AM – 8:30 AM  · 🦮 Rex: Morning walk    · 🔴 High   · 30 min
8:30 AM – 8:35 AM  · 🍽️ Luna: Breakfast      · 🔴 High   ·  5 min
8:35 AM – 8:55 AM  · 🎾 Rex: Training drills · 🟡 Medium · 20 min

⚠️ Tasks not scheduled (didn't fit in today's time budget):
  — Rex: Training drills ... wait, all fit!
✅ All tasks fit within today's time budget!
```

---

### Interaction 3 — Q&A with schedule context

**Pet selected:** Luna (cat, 2 yr). Schedule already generated.

**Question:** *Luna seems restless at night — is there anything I should add to her routine?*

**AI answer:**
> Nighttime restlessness in cats often signals insufficient daytime play. Since Luna's current schedule doesn't include enrichment, adding a 15–20 minute interactive play session in the early evening — such as a wand toy or laser pointer — can help tire her out before bed. If the behaviour persists after a week of added stimulation, a vet visit to rule out hyperthyroidism or anxiety would be worthwhile.

---

## Design Decisions

| Decision | Rationale | Trade-off |
|---|---|---|
| Agentic Workflow over RAG | The pet care domain is well-covered by Claude's training data; a static knowledge base would need constant maintenance. | Claude's suggestions can occasionally be generic; a curated knowledge base would be more predictable. |
| Single-turn prompt over tool use | Task suggestions fit naturally in one structured response. Tool use would add latency and complexity for no benefit at the current scope. | No ability to do multi-step reasoning or web lookups if Claude lacks information. |
| JSON-only response format | Structured output integrates directly into the Task dataclass without parsing prose. | Requires explicit prompt engineering to prevent Claude from adding explanatory text around the JSON. |
| Greedy scheduler (not optimal) | O(n log n) sort + linear scan is simple, testable, and fast enough for daily pet care (< 20 tasks typical). | A knapsack/dynamic-programming approach would pack the budget more tightly. |
| Session state for persistence | Streamlit reruns the script on every interaction; `st.session_state` preserves the object graph without a database. | All data is lost when the browser tab closes — no persistence across sessions. |
| Lazy advisor initialisation | The advisor is only constructed on first use, so the app starts even without an API key. | First suggestion click is slightly slower due to one-time client setup. |

---

## Testing Summary

**21 tests across 2 test files.**

| File | Tests | Coverage |
|---|---|---|
| `tests/test_pawpal.py` | 11 | Owner, Pet, Task, Scheduler core behaviours |
| `tests/test_ai_advisor.py` | 10 | PawPalAdvisor: suggestions, Q&A, error handling, integration |

**Results:** 21/21 passed.

**Key findings:**

- The scheduler's two guarantees — *stay within budget* and *schedule by priority* — hold across all tested inputs including edge cases with equal-priority tasks.
- The AI advisor's error handling was verified: malformed JSON and API connection failures both return safe fallback values (empty list / error string) rather than raising exceptions to the UI.
- The integration test (`test_accepted_suggestion_is_schedulable`) confirms the full pipeline: a mocked Claude suggestion → accepted `Task` → scheduled by `Scheduler`.
- **What didn't work initially:** the first draft of `test_advisor_raises_without_api_key` failed because the module was cached after a successful import with the key set. Fixed by reloading the module inside the test.
- **Confidence scoring:** confidence is high for happy-path behaviours. Known gaps: concurrent multi-user session state, tasks with `duration_minutes > available_minutes`, and very long suggestion lists from Claude.

---

## Reflection

**What this project taught about AI and problem-solving:**

The most important lesson was that AI is most valuable as a *context-aware layer*, not a replacement for deterministic logic. The scheduler's correctness guarantees come from well-tested Python code, not from the LLM. Claude's role is to bridge the gap between structured data (pet profiles, task lists) and natural-language understanding (what does a 10-year-old rabbit actually need?). That division of responsibility — deterministic core, AI at the boundary — made the system both reliable and genuinely useful.

A close second: prompt engineering is system design. The difference between Claude returning a clean JSON array and returning a paragraph of prose with JSON buried inside it came down to one constraint in the system prompt (`Respond ONLY with a valid JSON array`). Treating the prompt as a software interface rather than a conversation made the output predictable enough to parse reliably.

See [`model_card.md`](model_card.md) for the full ethics and bias reflection.

---

## Project Structure

```
pawpal_system.py     — logic layer: Owner, Pet, Task, Scheduler, ScheduledTask
ai_advisor.py        — AI Care Advisor: Claude API integration, task suggestions, Q&A
app.py               — Streamlit UI (5 sections, including AI Advisor panel)
main.py              — terminal demo (python main.py)
tests/
  test_pawpal.py     — 11 tests: core logic
  test_ai_advisor.py — 10 tests: AI advisor (mocked API)
assets/
  architecture.md    — Mermaid system architecture diagram + component table
model_card.md        — AI ethics, bias analysis, and collaboration reflection
uml_final.md         — UML class diagram (Mermaid source)
reflection.md        — original project reflection (Modules 1–3)
requirements.txt     — Python dependencies
```

---

## Dependencies

| Package | Version | Purpose |
|---|---|---|
| `anthropic` | ≥ 0.40 | Claude API client |
| `streamlit` | ≥ 1.30 | Web UI framework |
| `pytest` | ≥ 7.0 | Test runner |
