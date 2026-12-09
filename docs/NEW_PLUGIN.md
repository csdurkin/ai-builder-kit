# Adding a plugin

A new brief needs one Python file and one YAML file in `src/kit/plugins/`. The server, page, CLI and eval runner find the plugin on start. Target: a working plugin with a mock in 20 minutes.

## 1. The module

```python
# MY_TASK.PY  (one line: the problem in the brief's words)
# AUTHORSHIP: drafted by Claude; reviewed by Connor.
# SOURCE: NEW (kit)   or   # SOURCE: ADAPTED FROM <owner/repo>@<sha> <path>, <function>, lines  + # CHANGES: ...
from pydantic import BaseModel, Field
from kit.core.structured import generate

NAME = "my_task"                     # route: POST /api/my_task
TITLE = "Short page title"
DESCRIPTION = "One sentence a manager understands."
RANK = 8                             # optional; orders the tabs
VIEW = {"input": "form", "output": ["answer", "fields", "flags"]}   # optional; "chat" for a chat box

class Input(BaseModel):
    text: str = Field(..., title="Text")

class Output(BaseModel):
    answer: str
    fields: dict = {}
    flags: list[str] = []

SAMPLES = [{"text": "an example the page offers as a button"}]

def run(inp: Input, ctx) -> Output:
    reply, _ = generate(ctx, "System prompt.", inp.text, Output)   # JSON against the schema, one retry
    return reply

def mock_reply(system: str, user: str) -> str:
    return '{"answer": "mock", "fields": {}, "flags": []}'          # offline reply so make demo runs

def on_decision(row, decision, ctx):  # optional: react when a person approves or rejects your queue item
    ...
```

## 2. What the context gives you

| Member | Use |
|---|---|
| `ctx.complete(system, user, max_tokens)` | One model call; cost and latency recorded |
| `ctx.judge(question, answer)` | Judge-model relevance score, or `None` if the reply cannot be read |
| `ctx.corpus` | Every chunk under `data/docs` (cached) |
| `ctx.queue(item, reason)` | Add to the review queue; returns `review_id` |
| `ctx.settings` | Provider, models, thresholds, folders |
| `ctx.audit` | Append-only log |

Core helpers: `loaders.load_file`, `load_table`, `read_csv_rows`; `retrieval.retrieve`, `cite`, `format_context`; `grounding.is_grounded`; `structured.generate`, `flag_fields`; `classify.classify`, `group_near_duplicates`, `keyword_label` (for mocks).

Closest existing plugin to copy: one answer from documents, `ask_docs`; fields from a document, `extract`; numbers from a table, `table_qa`; a form with approval, `workflow`; many files into one table, `portfolio`; sort or route items, `triage`; count themes in free text, `themes`.

## 3. Output fields the page and scorers understand

| Field | Shown as | Scored by |
|---|---|---|
| `answer` | Text | facts, abstain, refuse |
| `citations` | Chips | source |
| `fields`, `confidence` | Field table, low scores highlighted | `field_match` |
| `flags` | Warnings | `flags_match` |
| `label` | Badge | `label_match` |
| `value` | Large number | `value_match` |
| `rows` | Table | |
| `chart` `{type, x, y, title}` | Inline SVG chart | `chart` |
| `code` | Code block | |
| `review_id` | Link to queue | |

The full output is always available under "Raw JSON".

## 4. The cases file: `my_task.cases.yaml`

```yaml
plugin: my_task
cases:
  - id: my-first-case
    category: core
    behaviour: answer          # answer | abstain | refuse
    input: {text: "..."}
    expect: {facts: ["..."]}   # or fields, flags, label, value, chart
```

Then `make eval PLUGIN=my_task`. Keep failing cases in the file; the report shows them.

## 5. Remodel the page

Change `VIEW`, or add a renderer to `RENDER` in `src/kit/core/static/index.html`. No build step.
