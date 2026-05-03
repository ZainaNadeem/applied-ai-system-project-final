"""
ai_advisor.py — PawPal+ AI Care Advisor.

Uses an agentic workflow with the Claude API to:
  1. Analyze a pet's profile and existing care tasks.
  2. Identify gaps in care coverage by category.
  3. Return structured task suggestions that can be added directly to the app.
  4. Answer owner care questions with schedule context.

Environment variable required:
  ANTHROPIC_API_KEY — your Anthropic API key.
"""

from __future__ import annotations

import json
import logging
import os
from typing import TYPE_CHECKING

import anthropic

if TYPE_CHECKING:
    from pawpal_system import Pet, ScheduledTask

logger = logging.getLogger(__name__)

# Care categories recommended per species.
SPECIES_CARE_GUIDE: dict[str, list[str]] = {
    "dog":    ["walk", "feeding", "meds", "grooming", "enrichment"],
    "cat":    ["feeding", "meds", "grooming", "enrichment"],
    "rabbit": ["feeding", "grooming", "enrichment"],
    "bird":   ["feeding", "enrichment"],
    "other":  ["feeding", "enrichment"],
}

_SYSTEM_SUGGEST = """\
You are PawPal+, an expert pet care advisor with deep knowledge of dog, cat, rabbit,
bird, and small-animal care. Your job is to identify gaps in a pet's daily routine and
suggest specific, realistic care tasks that the owner can add.

Rules:
- Respond ONLY with a valid JSON array — no prose, no markdown fences.
- Each element must have exactly these keys:
    title           (string)
    duration_minutes (integer, realistic for the task)
    priority        ("high" | "medium" | "low")
    category        ("walk" | "feeding" | "meds" | "grooming" | "enrichment" | "general")
    reasoning       (string, 1–2 sentences explaining why this task matters for this pet)
- Suggest 2–4 tasks maximum.
- Fit suggestions within the owner's remaining time budget where possible.
- For senior pets (dogs/cats ≥ 7 years, rabbits ≥ 5 years), prioritise health checks.
"""

_SYSTEM_QA = """\
You are PawPal+, a friendly pet care assistant. Answer the owner's question helpfully
and concisely (2–4 sentences). Use the provided pet profile and today's schedule as
context when relevant. Do not repeat information the owner already knows from the schedule.
"""


class PawPalAdvisor:
    """AI-powered care advisor that wraps the Claude API."""

    def __init__(self, model: str = "claude-sonnet-4-6") -> None:
        api_key = os.environ.get("ANTHROPIC_API_KEY")
        if not api_key:
            raise EnvironmentError(
                "ANTHROPIC_API_KEY is not set. "
                "Export it before running PawPal+ with AI features."
            )
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = model
        self._call_count = 0
        self._error_count = 0
        logger.info("PawPalAdvisor initialised (model=%s)", model)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def suggest_tasks(self, pet: "Pet", owner_budget_minutes: int) -> list[dict]:
        """
        Ask Claude to suggest missing care tasks for a pet.

        Returns a list of dicts with keys:
          title, duration_minutes, priority, category, reasoning

        Returns an empty list on API error or parse failure.
        """
        existing = [
            {
                "title": t.title,
                "category": t.category,
                "priority": t.priority,
                "duration_minutes": t.duration_minutes,
            }
            for t in pet.tasks
        ]
        covered = {t.category for t in pet.tasks}
        recommended = SPECIES_CARE_GUIDE.get(pet.species, SPECIES_CARE_GUIDE["other"])
        missing = [c for c in recommended if c not in covered]

        user_msg = (
            f"Pet: {pet.name} ({pet.species}, {pet.age_years} years old)\n"
            f"Owner's total daily budget: {owner_budget_minutes} minutes\n"
            f"Existing tasks: {json.dumps(existing, indent=2)}\n"
            f"Care categories not yet covered: {missing}\n\n"
            "Suggest 2–4 tasks that fill the gaps in this pet's daily care routine."
        )

        logger.debug(
            "Requesting suggestions for %s (%s, %d yr)",
            pet.name, pet.species, pet.age_years,
        )
        return self._call_claude(
            system=_SYSTEM_SUGGEST,
            user=user_msg,
            label=f"suggest_tasks({pet.name})",
            parse_json=True,
        )

    def answer_care_question(
        self,
        question: str,
        pet: "Pet",
        scheduled_plan: list["ScheduledTask"],
    ) -> str:
        """
        Answer a care question with context from the pet profile and today's schedule.

        Returns the AI's answer as a plain string, or an error message on failure.
        """
        plan_lines = (
            [f"{s.time_label()}: {s.task.title} ({s.task.priority})" for s in scheduled_plan]
            if scheduled_plan
            else ["No schedule generated yet."]
        )
        context = (
            f"Pet: {pet.name}, {pet.age_years}-year-old {pet.species}.\n"
            f"Today's schedule: {'; '.join(plan_lines)}"
        )
        system = _SYSTEM_QA + f"\n\nContext:\n{context}"

        result = self._call_claude(
            system=system,
            user=question,
            label=f"answer_care_question({pet.name})",
            parse_json=False,
        )
        return result if isinstance(result, str) else "No answer returned."

    def stats(self) -> dict[str, int]:
        """Return a summary of API call statistics."""
        return {"calls": self._call_count, "errors": self._error_count}

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _call_claude(
        self,
        system: str,
        user: str,
        label: str,
        parse_json: bool,
    ) -> list | str:
        """
        Send a single-turn message to Claude and return the response.

        If parse_json=True, parses the response as JSON and returns a list.
        Otherwise returns the raw text string.
        On any failure, logs the error and returns [] or an error string.
        """
        self._call_count += 1
        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=1024,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
            text = response.content[0].text.strip()
            logger.info("[%s] Claude responded (%d chars)", label, len(text))

            if not parse_json:
                return text

            # Strip markdown code fences if Claude wraps the JSON
            if text.startswith("```"):
                lines = text.splitlines()
                text = "\n".join(lines[1:-1])

            data = json.loads(text)
            if not isinstance(data, list):
                raise ValueError(f"Expected JSON array, got {type(data).__name__}")
            logger.info("[%s] Parsed %d suggestions", label, len(data))
            return data

        except json.JSONDecodeError as exc:
            self._error_count += 1
            logger.error("[%s] JSON parse error: %s", label, exc)
            return [] if parse_json else "Could not parse the AI response."

        except anthropic.APIError as exc:
            self._error_count += 1
            logger.error("[%s] Anthropic API error: %s", label, exc)
            return [] if parse_json else (
                "The AI advisor is unavailable right now. "
                "Check your ANTHROPIC_API_KEY and network connection."
            )

        except Exception as exc:  # noqa: BLE001
            self._error_count += 1
            logger.error("[%s] Unexpected error: %s", label, exc)
            return [] if parse_json else "An unexpected error occurred."
