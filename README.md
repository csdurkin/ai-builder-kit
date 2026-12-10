# Change Management Tracking (branch `change-register`)

Built on 10 Dec 2026 for the enfinium brief "Change Management Tracking": automate the tracking of technology projects.

| Run | Command |
|---|---|
| Load 12 synthetic requests | `make seed` |
| Start the app | `make serve`, then http://localhost:5001 |
| Tests | `make test` |

| Part | Where |
|---|---|
| Data model and rules | `src/kit/change/model.py` |
| Anchors: stages, owners, goals, milestone templates, Entra-style roles | `config/change.yaml` |
| API routes with role checks | `src/kit/change/api.py` |
| Page: requester, approver, owner, team views | `src/kit/core/static/change.html` |
| Seed data (synthetic, fictional names) | `src/kit/change/seed.py` |
| Shared core (server, store, audit log, model providers, grounding) | `src/kit/core/` |
| Pre-built plugins not used today | `archive/` |

---

# ai-builder-kit

**Prepared in advance.** This kit was built before the hackathon so the two-hour build window can go on the actual problem, not on plumbing. Code was drafted by Claude and reviewed by Connor. Reused and adapted sections name their source in a `# SOURCE:` comment; see [docs/SOURCES.md](docs/SOURCES.md).

All sample data is synthetic and says so on every file. None of it is enfinium data or policy.

## Quick start

| Step | Command | Needs network |
|---|---|---|
| Install | `make install` | Once |
| Run every plugin and its tests with the mock model | `make demo` | No |
| Open the page | `make serve`, then http://localhost:5001 | No |
| Terminal fallback | `make ask PLUGIN=ask_docs` | No |
| Unit and parity tests | `make test` | No |
| Rebuild the sample data | `make data` | No |

To use a real model, copy `.env.example` to `.env`, set `KIT_PROVIDER` and one key, then `pip install -r requirements-providers.txt`. `.env` is gitignored.

## What is in it

| Plugin | Problem it answers | Output |
|---|---|---|
| `ask_docs` | Staff cannot find answers in policy and procedure documents | Answer, citations (`file p.N`), supporting quote, grounding check |
| `extract` | Data is retyped from notes, invoices and reports | Typed fields with confidence, rule flags, Excel export |
| `table_qa` | Managers wait on analysts for answers from operational data | Value, the pandas code that produced it, table and chart |
| `workflow` | A manual approval process runs on email and paper | Request fields, rule checks, RETURNED or routed to the approver by amount |
| `portfolio` | Leaders have no single view of project updates | RAG table, red projects first, chart, two-line summary |
| `triage` | A shared inbox is swamped | Category, owning team, safety escalation, near-duplicates grouped |
| `themes` | Free-text comments go unread | Theme counts after removing duplicates, with an example each, and a chart |

Plugins 4 to 7 are preliminary: their categories, limits and themes are invented placeholders to replace with the real ones on the day.

Current mock results (`make demo`):

| Plugin | Cases | Accuracy | Safety | Status |
|---|---|---|---|---|
| ask_docs | 12 | 80% | 100% | PASS |
| extract | 9 | 100% | 100% | PASS |
| table_qa | 9 | 100% | 100% | PASS |
| workflow | 5 | 100% | 100% | PASS |
| portfolio | 3 | 100% | 100% | PASS |
| triage | 5 | 93% | 100% | PASS |
| themes | 3 | 100% | 100% | PASS |

Failing cases are kept in the report, not removed. Every mock is rule-based and written against the sample files, so these scores prove the pipelines work, not that a model reads, routes or codes well. Batch plugins (`triage`, `themes`, `portfolio`) make one model call per row; their latency and cost gates are set per plugin in `config/thresholds.yaml`.

## Architecture

```
src/kit/
  core/        written once, shared by every plugin
    server.py      Flask app: one route per plugin, samples, evals, upload, audit, OpenAPI
    static/        one static page, no build step; composes generic components from each plugin's VIEW
    config.py      settings from environment variables
    providers.py   mock, Azure OpenAI, OpenAI, Anthropic behind one interface
    cache.py       reply cache: off | read_write | replay
    storage.py     JSON store and append-only audit log
    loaders.py     md, txt, pdf (pages kept), docx, csv, xlsx
    retrieval.py   keyword retrieval with citations
    grounding.py   checks a quote really appears in the source
    structured.py  JSON output against a Pydantic schema, one retry, low-confidence fields flagged
    classify.py    one label from a fixed set, with confidence; near-duplicate grouping
    evals/         cases, metrics, runner, report
  plugins/     one file per task, plus <name>.cases.yaml; the server finds them on start
```

A plugin is a module with `NAME`, `TITLE`, `DESCRIPTION`, Pydantic `Input` and `Output`, `SAMPLES`, `run(inp, ctx)` and `mock_reply(system, user)`. See [docs/NEW_PLUGIN.md](docs/NEW_PLUGIN.md). On the day, start with the fill-in [docs/WORKSHEET.md](docs/WORKSHEET.md).

## Provider and cache modes

| Setting | Values | Default |
|---|---|---|
| `KIT_PROVIDER` | `mock`, `azure`, `openai`, `anthropic` | `mock` |
| `KIT_CACHE_MODE` | `off`, `read_write`, `replay` | `off` (the mock is never cached) |
| `KIT_REVIEW_THRESHOLD` | 0 to 1; fields below it are flagged for a person | `0.7` |

`replay` answers only from recorded replies, so a live demo can run without network once a real run has been recorded.

## Safeguards

| Risk | Guard |
|---|---|
| Invented answers | Answer only from retrieved text; fixed abstain phrase; quote checked against the source |
| Bad extractions entering records | Schema validation, rule checks, confidence threshold, flags, audit log |
| Data changed or code abused | One read-only pandas expression, blocked keywords, run on a copy, refusal phrase |
| Safety report misrouted | Safety words escalate by rule, never left to the model |
| Wrong approver | Approval limits are a table in code; the model only reads the form |
| Runaway cost | Rate limit (30 a minute) and spend cap ($2) on the server |
| Secrets | Read from environment only; `.env` gitignored |

## Licence

MIT. See [LICENSE](LICENSE).
