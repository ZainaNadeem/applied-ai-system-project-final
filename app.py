"""
app.py — PawPal+ Streamlit UI.

Connects the Owner / Pet / Task / Scheduler logic layer to an interactive UI,
and integrates the PawPalAdvisor AI feature for task suggestions and Q&A.
st.session_state acts as the persistent "vault" that survives page reruns.
"""

import logging
import os

import streamlit as st

from pawpal_system import Owner, Pet, Task, Scheduler

# ---------------------------------------------------------------------------
# Logging — write INFO+ to stderr so it appears in the Streamlit server log.
# DEBUG-level messages from the scheduler and advisor can be enabled by
# setting LOG_LEVEL=DEBUG before running `streamlit run app.py`.
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Page config (must be first Streamlit call)
# ---------------------------------------------------------------------------

st.set_page_config(page_title="PawPal+", page_icon="🐾", layout="centered")

# ---------------------------------------------------------------------------
# Session state initialisation — runs only the first time
# ---------------------------------------------------------------------------

if "owner" not in st.session_state:
    st.session_state.owner = None
if "last_plan" not in st.session_state:
    st.session_state.last_plan = []
if "advisor" not in st.session_state:
    st.session_state.advisor = None
if "ai_suggestions" not in st.session_state:
    st.session_state.ai_suggestions = {}   # pet_name -> list[dict]
if "advisor_error" not in st.session_state:
    st.session_state.advisor_error = None

# ---------------------------------------------------------------------------
# Lazy-load the AI Advisor (only if ANTHROPIC_API_KEY is available)
# ---------------------------------------------------------------------------

def _get_advisor():
    """Return a cached PawPalAdvisor, or None if the API key is missing."""
    if st.session_state.advisor is not None:
        return st.session_state.advisor
    if st.session_state.advisor_error is not None:
        return None
    try:
        from ai_advisor import PawPalAdvisor
        st.session_state.advisor = PawPalAdvisor()
        logger.info("PawPalAdvisor loaded successfully")
    except EnvironmentError as exc:
        st.session_state.advisor_error = str(exc)
        logger.warning("AI Advisor not available: %s", exc)
    return st.session_state.advisor

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

PRIORITY_BADGE = {"high": "🔴 High", "medium": "🟡 Medium", "low": "🟢 Low"}
CATEGORY_ICON = {
    "walk": "🦮", "feeding": "🍽️", "meds": "💊",
    "grooming": "✂️", "enrichment": "🎾", "general": "📋",
}


def _budget_bar(owner: Owner) -> None:
    """Render a colour-coded progress bar showing time budget usage."""
    total = owner.total_task_minutes()
    budget = owner.available_minutes
    used_pct = min(total / budget, 1.0) if budget else 0

    col_a, col_b, col_c = st.columns(3)
    col_a.metric("Tasks total", f"{total} min")
    col_b.metric("Budget", f"{budget} min")
    delta = budget - total
    col_c.metric("Remaining", f"{delta} min", delta=delta, delta_color="normal")

    st.progress(used_pct)

    if total > budget:
        over = total - budget
        st.warning(
            f"⚠️ **Time conflict:** Your tasks total **{total} min** but you only have "
            f"**{budget} min** available — that's **{over} min over budget**. "
            "The scheduler will skip the lowest-priority tasks that don't fit. "
            "Consider raising your time budget or removing lower-priority tasks."
        )
    elif used_pct >= 0.9:
        st.info("📌 You're using more than 90 % of your time budget today.")


# ---------------------------------------------------------------------------
# Title
# ---------------------------------------------------------------------------

st.title("🐾 PawPal+")
st.caption("Your AI-powered daily pet care planning assistant.")

# ---------------------------------------------------------------------------
# Section 1 — Owner setup
# ---------------------------------------------------------------------------

st.header("1. Owner Info")

with st.form("owner_form"):
    col1, col2 = st.columns(2)
    with col1:
        owner_name = st.text_input("Your name", value="Jordan")
    with col2:
        available_minutes = st.number_input(
            "Available minutes today", min_value=10, max_value=480, value=120, step=10
        )
    submitted_owner = st.form_submit_button("Save owner")

if submitted_owner:
    existing_pets = st.session_state.owner.pets if st.session_state.owner else []
    st.session_state.owner = Owner(name=owner_name, available_minutes=available_minutes)
    for pet in existing_pets:
        st.session_state.owner.add_pet(pet)
    st.session_state.last_plan = []
    st.session_state.ai_suggestions = {}
    logger.info("Owner saved: %s (%d min budget)", owner_name, available_minutes)
    st.success(f"Owner saved: **{owner_name}** — {available_minutes} min available today.")

if st.session_state.owner:
    o = st.session_state.owner
    st.info(f"**{o.name}** · {o.available_minutes} min budget · {len(o.pets)} pet(s) registered")
else:
    st.warning("Fill in your name above and click **Save owner** to get started.")
    st.stop()

owner: Owner = st.session_state.owner

# ---------------------------------------------------------------------------
# Section 2 — Add a pet
# ---------------------------------------------------------------------------

st.divider()
st.header("2. Add a Pet")

with st.form("pet_form"):
    col1, col2, col3 = st.columns(3)
    with col1:
        pet_name = st.text_input("Pet name", value="Mochi")
    with col2:
        species = st.selectbox("Species", ["dog", "cat", "rabbit", "bird", "other"])
    with col3:
        age_years = st.number_input("Age (years)", min_value=0, max_value=30, value=2)
    submitted_pet = st.form_submit_button("Add pet")

if submitted_pet:
    new_pet = Pet(name=pet_name, species=species, age_years=int(age_years))
    owner.add_pet(new_pet)
    st.session_state.last_plan = []
    st.success(f"Added **{pet_name}** the {species}!")

if owner.pets:
    st.subheader("Registered pets")
    for pet in owner.pets:
        high = len(pet.get_tasks_by_priority("high"))
        med  = len(pet.get_tasks_by_priority("medium"))
        low  = len(pet.get_tasks_by_priority("low"))
        st.markdown(
            f"- **{pet.name}** ({pet.species}, {pet.age_years} yr) — "
            f"{len(pet.tasks)} task(s): "
            f"{PRIORITY_BADGE['high']} ×{high}  {PRIORITY_BADGE['medium']} ×{med}  {PRIORITY_BADGE['low']} ×{low}"
        )
else:
    st.info("No pets yet. Add one above.")

# ---------------------------------------------------------------------------
# Section 3 — Add a care task
# ---------------------------------------------------------------------------

st.divider()
st.header("3. Add a Care Task")

if not owner.pets:
    st.info("Add a pet first before adding tasks.")
else:
    with st.form("task_form"):
        col1, col2 = st.columns(2)
        with col1:
            target_pet_name = st.selectbox("For which pet?", [p.name for p in owner.pets])
        with col2:
            task_category = st.selectbox(
                "Category", ["walk", "feeding", "meds", "grooming", "enrichment", "general"]
            )
        col3, col4, col5 = st.columns(3)
        with col3:
            task_title = st.text_input("Task title", value="Morning walk")
        with col4:
            duration = st.number_input("Duration (min)", min_value=1, max_value=240, value=20)
        with col5:
            priority = st.selectbox("Priority", ["low", "medium", "high"], index=2)
        submitted_task = st.form_submit_button("Add task")

    if submitted_task:
        target_pet = next(p for p in owner.pets if p.name == target_pet_name)
        new_task = Task(
            title=task_title,
            duration_minutes=int(duration),
            priority=priority,
            category=task_category,
        )
        target_pet.add_task(new_task)
        st.session_state.last_plan = []
        st.session_state.ai_suggestions.pop(target_pet_name, None)  # invalidate cached suggestions
        st.success(
            f"Added **{task_title}** ({PRIORITY_BADGE[priority]}, {duration} min) "
            f"to {target_pet_name}."
        )

    for pet in owner.pets:
        if not pet.tasks:
            continue
        st.subheader(f"{CATEGORY_ICON.get('general', '📋')} {pet.name}'s tasks (sorted by priority)")
        sorted_tasks = sorted(pet.tasks, key=lambda t: t.urgency_score(), reverse=True)
        rows = [
            {
                "Icon": CATEGORY_ICON.get(t.category, "📋"),
                "Title": t.title,
                "Category": t.category,
                "Duration (min)": t.duration_minutes,
                "Priority": PRIORITY_BADGE[t.priority],
                "Done": "✓" if t.completed else "",
            }
            for t in sorted_tasks
        ]
        st.table(rows)

    if owner.total_task_minutes() > 0:
        st.subheader("Time budget overview")
        _budget_bar(owner)

# ---------------------------------------------------------------------------
# Section 4 — AI Care Advisor
# ---------------------------------------------------------------------------

st.divider()
st.header("4. 🤖 AI Care Advisor")
st.caption(
    "Powered by Claude. The advisor analyses your pet's profile and suggests "
    "care tasks you may have missed, then lets you ask follow-up questions."
)

advisor = _get_advisor()

if advisor is None:
    if st.session_state.advisor_error:
        st.warning(
            "⚠️ AI Advisor is not available. "
            f"**{st.session_state.advisor_error}**\n\n"
            "Set the `ANTHROPIC_API_KEY` environment variable and restart the app to enable this feature."
        )
    else:
        st.info("Initialising AI advisor…")
elif not owner.pets:
    st.info("Add a pet first to use the AI Advisor.")
else:
    selected_pet_name = st.selectbox(
        "Select a pet to advise",
        [p.name for p in owner.pets],
        key="advisor_pet",
    )
    selected_pet = next(p for p in owner.pets if p.name == selected_pet_name)

    col_btn1, col_btn2 = st.columns([1, 3])
    with col_btn1:
        suggest_clicked = st.button("✨ Get AI suggestions", type="primary")

    if suggest_clicked:
        with st.spinner(f"Asking Claude about {selected_pet.name}…"):
            try:
                suggestions = advisor.suggest_tasks(selected_pet, owner.available_minutes)
                st.session_state.ai_suggestions[selected_pet_name] = suggestions
                if suggestions:
                    logger.info(
                        "Advisor returned %d suggestions for %s",
                        len(suggestions), selected_pet_name,
                    )
                else:
                    logger.warning("Advisor returned no suggestions for %s", selected_pet_name)
            except Exception as exc:  # noqa: BLE001
                logger.error("Advisor error: %s", exc)
                st.error(f"Advisor error: {exc}")

    # Show suggestions for the selected pet
    suggestions = st.session_state.ai_suggestions.get(selected_pet_name, [])
    if suggestions:
        st.subheader(f"Suggested tasks for {selected_pet_name}")
        for idx, s in enumerate(suggestions):
            cat_icon = CATEGORY_ICON.get(s.get("category", "general"), "📋")
            with st.expander(
                f"{cat_icon} **{s['title']}** — {PRIORITY_BADGE.get(s['priority'], s['priority'])}, "
                f"{s['duration_minutes']} min",
                expanded=True,
            ):
                st.write(f"**Why:** {s.get('reasoning', 'No reasoning provided.')}")
                if st.button(f"➕ Add this task to {selected_pet_name}", key=f"add_sug_{idx}"):
                    new_task = Task(
                        title=s["title"],
                        duration_minutes=int(s["duration_minutes"]),
                        priority=s["priority"],
                        category=s.get("category", "general"),
                    )
                    selected_pet.add_task(new_task)
                    st.session_state.last_plan = []
                    logger.info(
                        "User accepted AI suggestion: %r for %s",
                        s["title"], selected_pet_name,
                    )
                    st.success(f"Added **{s['title']}** to {selected_pet_name}!")
                    st.rerun()

    # Q&A panel
    st.subheader("Ask a care question")
    care_question = st.text_input(
        "e.g. How often should I bathe my dog? Is this schedule too packed?",
        key="care_question",
    )
    if st.button("Ask", key="ask_btn") and care_question.strip():
        with st.spinner("Thinking…"):
            try:
                answer = advisor.answer_care_question(
                    care_question, selected_pet, st.session_state.last_plan
                )
                st.info(f"**PawPal+ AI:** {answer}")
                logger.info("Q&A answered for %s", selected_pet_name)
            except Exception as exc:  # noqa: BLE001
                logger.error("Q&A error: %s", exc)
                st.error(f"Could not get an answer: {exc}")

    # Advisor call stats
    with st.expander("📊 AI Advisor stats"):
        stats = advisor.stats()
        st.json(stats)

# ---------------------------------------------------------------------------
# Section 5 — Generate the daily schedule
# ---------------------------------------------------------------------------

st.divider()
st.header("5. Generate Today's Schedule")

all_tasks_count = sum(len(p.tasks) for p in owner.pets)

if all_tasks_count == 0:
    st.info("Add at least one task before generating a schedule.")
else:
    if st.button("Generate schedule", type="primary"):
        scheduler = Scheduler(owner=owner, day_start_minute=8 * 60)
        plan = scheduler.build_full_plan()
        st.session_state.last_plan = plan
        logger.info(
            "Schedule generated: %d tasks, %d min used",
            len(plan), sum(s.task.duration_minutes for s in plan),
        )

    plan = st.session_state.last_plan

    if plan:
        scheduled_min = sum(s.task.duration_minutes for s in plan)
        st.success(
            f"Scheduled **{len(plan)} task(s)** using **{scheduled_min} of "
            f"{owner.available_minutes} min** available."
        )

        high_ct  = sum(1 for s in plan if s.task.priority == "high")
        med_ct   = sum(1 for s in plan if s.task.priority == "medium")
        low_ct   = sum(1 for s in plan if s.task.priority == "low")
        c1, c2, c3 = st.columns(3)
        c1.metric("🔴 High-priority tasks", high_ct)
        c2.metric("🟡 Medium-priority tasks", med_ct)
        c3.metric("🟢 Low-priority tasks", low_ct)

        st.subheader("Today's Plan")
        for item in plan:
            icon = CATEGORY_ICON.get(item.task.category, "📋")
            badge = PRIORITY_BADGE[item.task.priority]
            done_icon = "✅" if item.task.completed else "🔲"
            st.markdown(
                f"{done_icon} **{item.time_label()}**  ·  {icon} "
                f"*{item.pet_name}*: **{item.task.title}**  "
                f"· {badge} · {item.task.duration_minutes} min"
            )
            with st.expander("Why was this task scheduled?"):
                st.write(item.reason)

        with st.expander("Full plain-text plan"):
            scheduler_obj = Scheduler(owner=owner, day_start_minute=8 * 60)
            st.code(scheduler_obj.explain_plan(plan))

        scheduled_ids = {id(s.task) for s in plan}
        skipped = [
            (p.name, t)
            for p in owner.pets
            for t in p.tasks
            if id(t) not in scheduled_ids
        ]
        if skipped:
            st.warning("⚠️ **Tasks not scheduled** (didn't fit in today's time budget):")
            for pet_name_sk, task in skipped:
                st.markdown(
                    f"- **{pet_name_sk}**: {task.title} "
                    f"({PRIORITY_BADGE[task.priority]}, {task.duration_minutes} min)  \n"
                    f"  *Tip: raise your time budget or remove a lower-priority task to make room.*"
                )
        else:
            st.success("All tasks fit within today's time budget!")
