# Archive

Filed away on 10 Dec 2026 to keep the branch lean for the Change Management Tracking brief. Nothing here runs or is tested.

| Folder | What it was |
|---|---|
| `plugins/` | The seven pre-built task plugins (ask_docs, extract, table_qa, workflow, portfolio, triage, themes) and their eval cases |
| `data/` | Their synthetic sample data |
| `src/synth.py` | Generator for that sample data |
| `static/index.html` | The plugin playground page |
| `tests/` | Server, parity and sample-data tests for the plugins |
| `docs/` | Demo script and guide to adding a plugin |

To restore a plugin: move its `.py` and `.cases.yaml` back to `src/kit/plugins/` and its data back to `data/`.
