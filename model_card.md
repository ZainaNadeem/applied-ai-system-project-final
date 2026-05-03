# PawPal+ Model Card

## Model and System Overview

| Field | Value |
|---|---|
| System name | PawPal+ AI Care Advisor |
| Underlying model | `claude-sonnet-4-6` (Anthropic) |
| Integration type | Agentic Workflow — single-turn structured generation |
| Primary tasks | Task suggestion, free-text care Q&A |
| Input | Pet profile (species, age, existing tasks), owner time budget |
| Output | JSON array of task suggestions; plain-text answers |

---

## Limitations and Biases

**Species coverage.** The `SPECIES_CARE_GUIDE` in `ai_advisor.py` covers dog, cat, rabbit, bird, and "other." Unusual pets (ferrets, reptiles, guinea pigs) fall through to the generic "other" bucket, which only recommends feeding and enrichment — missing species-specific needs like UV lighting for reptiles or dust baths for chinchillas.

**Age-dependent advice.** The system flags "senior" pets (≥ 7 years for dogs/cats) in the prompt, but the age thresholds are approximations. A 6-year-old Great Dane is geriatric; a 6-year-old chihuahua is middle-aged. The model has no concept of breed-adjusted life stage.

**Western bias in care norms.** Claude's training data skews toward North American and European pet care practices. Recommended task durations (e.g., 30-minute daily walks for dogs) may not match the owner's climate, living situation (apartment vs. yard), or cultural norms around animal care.

**Budget-blind suggestions.** The prompt includes the owner's total budget, but Claude does not have visibility into how much of that budget is already consumed by existing tasks. Suggestions can collectively exceed the remaining time; the scheduler handles this by skipping overflow tasks, but the user may be confused if several accepted suggestions are then dropped.

**No memory across sessions.** Every "Get AI suggestions" click is a fresh API call with no history of previous suggestions or what the user has already accepted. Claude cannot learn from prior interactions with this owner.

**Hallucination risk in Q&A.** Free-text answers via `answer_care_question` are not grounded in a verified knowledge base. Claude may cite incorrect dosages, timelines, or breed-specific facts. The system does not add disclaimers automatically — this is a known risk.

---

## Potential for Misuse and Mitigation

| Risk | Description | Mitigation |
|---|---|---|
| Medical advice | Owners may ask about medications, symptoms, or dosages and treat the AI's answer as authoritative. | The Q&A prompt does not position Claude as a veterinarian. A production version should add a disclaimer: *"This is not veterinary advice. Consult a vet for health concerns."* |
| Over-scheduling | Accepting all AI suggestions without reviewing durations could produce a plan that exhausts the owner and the pet. | The scheduler's time-budget enforcement acts as a hard guardrail — no plan can exceed `available_minutes`. Skipped tasks are surfaced with a clear warning. |
| Privacy | Pet names and care routines are sent to the Anthropic API. | Users should be informed that their data leaves the local machine. In a production deployment, PII should be anonymised before transmission or processed with an on-premise model. |
| Dependency on external API | The app calls a third-party service; downtime or key expiry silently degrades the experience. | The advisor loads lazily and fails gracefully — the rest of the app (scheduling, task management) works without an API key. |

---

## Testing and Reliability

**Automated tests (21 total, 21 passed):**

- 11 unit tests cover the deterministic logic layer (scheduler, task priority, budget enforcement).
- 10 unit tests cover the AI advisor using a mocked Anthropic client, verifying: correct return types, JSON fence stripping, empty-list fallback on bad JSON, error count tracking, environment guard, prompt content, and end-to-end integration from suggestion → accepted Task → scheduled plan.

**What worked well in testing:**
- The mocking strategy (replacing `anthropic.Anthropic` at the import level) was reliable and fast — the full suite runs in under 1 second.
- The integration test (`test_accepted_suggestion_is_schedulable`) caught a real bug early: the initial `Task()` constructor call used the suggestion dict key `"category"` with no default, which raised a `KeyError` when Claude omitted the field. Fixed by adding `.get("category", "general")`.

**What surprised me:**
- Claude consistently returned valid JSON without markdown fences when the system prompt explicitly said "ONLY a valid JSON array." The fence-stripping code was written defensively but was never needed in manual testing — it was only triggered in one of the automated tests, where a test mock returned a fenced string to verify the stripping logic.
- The `test_advisor_raises_without_api_key` test initially passed vacuously because the module was already imported (and the constructor already run) in a previous test that set the key. Module reloading was required to force a fresh import into an environment without the key.

**Confidence summary:**
> 21/21 tests passed. Confidence is high for happy-path behaviour and error recovery. Known untested scenarios: concurrent users sharing session state, tasks with `duration_minutes > available_minutes`, adversarial prompt injection through pet names or task titles, and Claude returning suggestions in a language other than English.

---

## AI Collaboration During This Project

### Helpful suggestion

When writing the system prompt for `suggest_tasks`, an early draft asked Claude to "suggest helpful tasks." Claude's responses were inconsistent in format — sometimes returning a JSON array, sometimes a JSON object, sometimes prose. Claude Code suggested adding a strict schema in the system prompt and ending the user message with `"Return ONLY a valid JSON array of task objects."` This change produced consistent, parseable output across dozens of manual test runs. The suggestion was immediately useful because it treated the prompt as a typed API contract rather than a polite request.

### Flawed suggestion

During test writing, Claude Code suggested the following test:

```python
def test_suggest_tasks_returns_something():
    result = advisor.suggest_tasks(pet, 120)
    assert result is not None
```

This test is trivially always-passing — `suggest_tasks` never returns `None` (it returns `[]` on error). The test would pass even if the function was completely broken. It was rejected and replaced with `test_suggest_tasks_returns_list_of_dicts`, which verifies the actual structure of the returned data, and `test_suggest_tasks_returns_empty_on_bad_json`, which verifies the error-handling contract. The evaluation criterion was: *"What real bug would this test catch?" If the answer is "none," the test is not useful.*

---

## Intended Use

PawPal+ is a personal productivity tool intended to help individual pet owners plan daily care routines. It is not intended for use in veterinary clinical settings, commercial pet care services, or any context where AI-generated advice could affect animal welfare decisions without human review.
