# PawPal+ System Architecture Diagram

> **How to export as PNG:**
> 1. Go to [https://mermaid.live](https://mermaid.live)
> 2. Clear the editor and paste **only the lines starting from `flowchart TD`** — do NOT include the word `mermaid` at the top (that is the markdown fence tag, not part of the diagram).
> 3. Click **Export → PNG** and save as `assets/architecture.png`.

```mermaid
flowchart TD
    User(["👤 Pet Owner\n(Browser)"])

    subgraph UI ["Streamlit UI — app.py"]
        OwnerForm["Owner Setup\nname · time budget"]
        PetForm["Pet Registration\nname · species · age"]
        TaskForm["Task Entry\ntitle · duration · priority"]
        AdvisorPanel["AI Advisor Panel\nsuggestions · Q&A"]
        ScheduleView["Schedule View\ntimeline · conflict warnings"]
    end

    subgraph Logic ["Logic Layer — pawpal_system.py"]
        Owner["Owner\navailable_minutes"]
        Pet["Pet\nspecies · age"]
        Task["Task\npriority · duration"]
        Scheduler["Scheduler\nbuild_full_plan()"]
        ScheduledTask["ScheduledTask\ntime_label() · reason"]
    end

    subgraph AI ["AI Care Advisor — ai_advisor.py"]
        Advisor["PawPalAdvisor\nsuggest_tasks()\nanswer_care_question()"]
        Logger["Python Logger\nlogging module"]
    end

    Claude(["☁️ Claude API\nAnthropic\nclaude-sonnet-4-6"])

    subgraph Tests ["Test Suite — tests/"]
        UnitTests["pytest\n21 unit tests"]
    end

    User -->|"fills forms"| OwnerForm
    User -->|"fills forms"| PetForm
    User -->|"fills forms"| TaskForm
    User -->|"asks questions / clicks Suggest"| AdvisorPanel

    OwnerForm -->|"Owner()"| Owner
    PetForm -->|"Pet()"| Pet
    TaskForm -->|"Task()"| Task

    Owner -->|"owns"| Pet
    Pet -->|"has"| Task
    Owner -->|"passed to"| Scheduler
    Scheduler -->|"creates"| ScheduledTask
    ScheduledTask -->|"rendered in"| ScheduleView
    ScheduleView -->|"displayed to"| User

    AdvisorPanel -->|"pet + budget context"| Advisor
    Advisor -->|"prompt + pet profile"| Claude
    Claude -->|"JSON task suggestions"| Advisor
    Advisor -->|"suggested tasks"| AdvisorPanel
    AdvisorPanel -->|"user accepts → Task()"| Task

    Advisor --> Logger
    Scheduler --> Logger

    UnitTests -.->|"validates"| Logic
    UnitTests -.->|"validates (mocked)"| AI
```

## Component Descriptions

| Component | File | Role |
|---|---|---|
| Streamlit UI | `app.py` | User-facing interface; session state persistence |
| Logic Layer | `pawpal_system.py` | Owner, Pet, Task, Scheduler, ScheduledTask classes |
| AI Care Advisor | `ai_advisor.py` | Claude API integration; task suggestions; Q&A |
| Claude API | Anthropic cloud | LLM reasoning for pet care advice |
| Python Logger | built-in | Records all API calls, errors, scheduling events |
| Test Suite | `tests/` | 16 pytest tests covering logic and AI advisor |

## Data Flow

1. **Input**: User enters owner info, registers pets, and adds care tasks via Streamlit forms.
2. **AI Augmentation**: The AI Advisor receives the pet profile + existing tasks, calls Claude, and returns structured task suggestions. The user can accept or dismiss each suggestion — accepted suggestions become real `Task` objects fed back into the Logic Layer.
3. **Scheduling**: `Scheduler.build_full_plan()` sorts all tasks globally by priority and fits them within the owner's time budget.
4. **Output**: A time-ordered daily plan with human-readable time slots, priority badges, conflict warnings, and reasoning for each scheduled task.
5. **Logging**: Every API call, suggestion, and scheduling event is logged for debugging and auditing.
