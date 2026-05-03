"""Tests for PawPal+ AI Care Advisor (ai_advisor.py).

All tests mock the Anthropic client so they run without a real API key.
"""

import json
from unittest.mock import MagicMock, patch

import pytest

from pawpal_system import Owner, Pet, Task, Scheduler


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_pet(species="dog", age=3, tasks=None):
    pet = Pet(name="Buddy", species=species, age_years=age)
    for t in (tasks or []):
        pet.add_task(t)
    return pet


def _mock_client(response_text: str):
    """Return a mocked anthropic.Anthropic whose messages.create returns response_text."""
    content_block = MagicMock()
    content_block.text = response_text

    message = MagicMock()
    message.content = [content_block]

    client = MagicMock()
    client.messages.create.return_value = message
    return client


# ---------------------------------------------------------------------------
# PawPalAdvisor — suggest_tasks
# ---------------------------------------------------------------------------

@patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test-key"})
@patch("anthropic.Anthropic")
def test_suggest_tasks_returns_list_of_dicts(mock_anthropic):
    """suggest_tasks should return a list of dicts when Claude responds correctly."""
    suggestions = [
        {"title": "Evening walk", "duration_minutes": 20, "priority": "high",
         "category": "walk", "reasoning": "Dogs need daily walks."},
    ]
    mock_anthropic.return_value = _mock_client(json.dumps(suggestions))

    from ai_advisor import PawPalAdvisor
    advisor = PawPalAdvisor()
    pet = _make_pet()

    result = advisor.suggest_tasks(pet, owner_budget_minutes=120)

    assert isinstance(result, list)
    assert len(result) == 1
    assert result[0]["title"] == "Evening walk"
    assert result[0]["priority"] == "high"


@patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test-key"})
@patch("anthropic.Anthropic")
def test_suggest_tasks_strips_markdown_fences(mock_anthropic):
    """suggest_tasks should parse JSON even when Claude wraps it in code fences."""
    suggestions = [{"title": "Grooming", "duration_minutes": 15, "priority": "medium",
                    "category": "grooming", "reasoning": "Regular brushing prevents mats."}]
    wrapped = f"```json\n{json.dumps(suggestions)}\n```"
    mock_anthropic.return_value = _mock_client(wrapped)

    from ai_advisor import PawPalAdvisor
    advisor = PawPalAdvisor()
    result = advisor.suggest_tasks(_make_pet(), owner_budget_minutes=60)

    assert len(result) == 1
    assert result[0]["category"] == "grooming"


@patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test-key"})
@patch("anthropic.Anthropic")
def test_suggest_tasks_returns_empty_on_bad_json(mock_anthropic):
    """suggest_tasks should return [] if Claude sends malformed JSON."""
    mock_anthropic.return_value = _mock_client("Sorry, I can't help with that.")

    from ai_advisor import PawPalAdvisor
    advisor = PawPalAdvisor()
    result = advisor.suggest_tasks(_make_pet(), owner_budget_minutes=60)

    assert result == []
    assert advisor.stats()["errors"] == 1


@patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test-key"})
@patch("anthropic.Anthropic")
def test_suggest_tasks_returns_empty_on_api_error(mock_anthropic):
    """suggest_tasks should return [] and increment error count on API failure."""
    import anthropic as anthropic_module
    client_mock = MagicMock()
    client_mock.messages.create.side_effect = anthropic_module.APIConnectionError(request=MagicMock())
    mock_anthropic.return_value = client_mock

    from ai_advisor import PawPalAdvisor
    advisor = PawPalAdvisor()
    result = advisor.suggest_tasks(_make_pet(), owner_budget_minutes=60)

    assert result == []
    assert advisor.stats()["errors"] == 1


@patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test-key"})
@patch("anthropic.Anthropic")
def test_suggest_tasks_increments_call_count(mock_anthropic):
    """Each call to suggest_tasks should increment the call counter."""
    mock_anthropic.return_value = _mock_client("[]")

    from ai_advisor import PawPalAdvisor
    advisor = PawPalAdvisor()
    advisor.suggest_tasks(_make_pet(), 120)
    advisor.suggest_tasks(_make_pet(species="cat"), 60)

    assert advisor.stats()["calls"] == 2


# ---------------------------------------------------------------------------
# PawPalAdvisor — answer_care_question
# ---------------------------------------------------------------------------

@patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test-key"})
@patch("anthropic.Anthropic")
def test_answer_care_question_returns_string(mock_anthropic):
    """answer_care_question should return a non-empty string answer."""
    mock_anthropic.return_value = _mock_client("Dogs generally need a bath every 4–6 weeks.")

    from ai_advisor import PawPalAdvisor
    advisor = PawPalAdvisor()
    pet = _make_pet()

    answer = advisor.answer_care_question("How often should I bathe my dog?", pet, [])

    assert isinstance(answer, str)
    assert len(answer) > 0
    assert "bath" in answer.lower()


@patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test-key"})
@patch("anthropic.Anthropic")
def test_answer_care_question_returns_error_string_on_api_failure(mock_anthropic):
    """answer_care_question should return an error message string, not raise, on API failure."""
    import anthropic as anthropic_module
    client_mock = MagicMock()
    client_mock.messages.create.side_effect = anthropic_module.APIConnectionError(request=MagicMock())
    mock_anthropic.return_value = client_mock

    from ai_advisor import PawPalAdvisor
    advisor = PawPalAdvisor()
    result = advisor.answer_care_question("Is my schedule ok?", _make_pet(), [])

    assert isinstance(result, str)
    assert len(result) > 0


# ---------------------------------------------------------------------------
# PawPalAdvisor — environment guard
# ---------------------------------------------------------------------------

def test_advisor_raises_without_api_key():
    """PawPalAdvisor.__init__ should raise EnvironmentError when key is not set."""
    import os
    env_backup = os.environ.pop("ANTHROPIC_API_KEY", None)
    try:
        from importlib import reload
        import ai_advisor
        reload(ai_advisor)
        from ai_advisor import PawPalAdvisor
        with pytest.raises(EnvironmentError, match="ANTHROPIC_API_KEY"):
            PawPalAdvisor()
    finally:
        if env_backup is not None:
            os.environ["ANTHROPIC_API_KEY"] = env_backup


# ---------------------------------------------------------------------------
# SPECIES_CARE_GUIDE coverage — missing category detection
# ---------------------------------------------------------------------------

@patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test-key"})
@patch("anthropic.Anthropic")
def test_suggest_tasks_passes_missing_categories_in_prompt(mock_anthropic):
    """
    When a dog has only feeding tasks, the prompt sent to Claude should mention
    'walk' and other uncovered categories as missing.
    """
    suggestions = [{"title": "Morning walk", "duration_minutes": 30, "priority": "high",
                    "category": "walk", "reasoning": "Dogs need exercise."}]
    client_mock = _mock_client(json.dumps(suggestions))
    mock_anthropic.return_value = client_mock

    from ai_advisor import PawPalAdvisor
    advisor = PawPalAdvisor()
    pet = _make_pet(tasks=[Task("Breakfast", 10, "high", "feeding")])
    advisor.suggest_tasks(pet, 120)

    call_kwargs = client_mock.messages.create.call_args
    user_content = call_kwargs[1]["messages"][0]["content"]
    assert "walk" in user_content


# ---------------------------------------------------------------------------
# Integration: accepted AI suggestion flows into Scheduler
# ---------------------------------------------------------------------------

@patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test-key"})
@patch("anthropic.Anthropic")
def test_accepted_suggestion_is_schedulable(mock_anthropic):
    """
    A task built from an AI suggestion dict should be schedulable by Scheduler.
    This verifies the full integration: AI output → Task → Scheduler.
    """
    suggestion = {"title": "AI Walk", "duration_minutes": 25, "priority": "high",
                  "category": "walk", "reasoning": "Essential exercise."}
    mock_anthropic.return_value = _mock_client(json.dumps([suggestion]))

    from ai_advisor import PawPalAdvisor
    advisor = PawPalAdvisor()
    owner = Owner("Sam", available_minutes=60)
    pet = _make_pet()
    owner.add_pet(pet)

    suggestions = advisor.suggest_tasks(pet, owner.available_minutes)
    assert suggestions, "Advisor must return at least one suggestion"

    s = suggestions[0]
    new_task = Task(
        title=s["title"],
        duration_minutes=int(s["duration_minutes"]),
        priority=s["priority"],
        category=s.get("category", "general"),
    )
    pet.add_task(new_task)

    scheduler = Scheduler(owner)
    plan = scheduler.build_full_plan()

    titles = [st.task.title for st in plan]
    assert "AI Walk" in titles
