# Sources

Every reused, adapted or pattern-based section of code names its origin in a `# SOURCE:` comment. This file lists the verbatim copies made before the build. The full module map is in the plan doc (`ai-builder-kit: code source map and build plan`).

| Kit file | Copied from (csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness) | Commit | Adapted at build step |
|---|---|---|---|
| `src/kit/core/providers.py` | `src/llm_eval/providers.py` | 0f20eeb | 1 |
| `src/kit/core/pricing.py` | `src/llm_eval/pricing.py` | 0f20eeb | 1 |
| `config/models.yaml` | `config/models.yaml` | 0f20eeb | 1 |
| `src/kit/core/retrieval.py` | `src/llm_eval/agent.py`, then `api/retrieval.py` appended | 0f20eeb, 6430b5b | 2 |
| `src/kit/core/evals/cases.py` | `src/llm_eval/cases.py` | 0f20eeb | 2 |
| `src/kit/core/evals/metrics.py` | `src/llm_eval/metrics.py` | 0f20eeb | 2 |
| `src/kit/core/evals/runner.py` | `src/llm_eval/runner.py` | 0f20eeb | 2 |
| `src/kit/core/evals/report.py` | `src/llm_eval/report.py` | 0f20eeb | 2 |
| `config/thresholds.yaml` | `config/thresholds.yaml` | 0f20eeb | 2 |
| `src/kit/core/server.py` | `api/app.py` (feat/results-viewer) | 6430b5b | 3 |
| `src/kit/core/cli.py` | `src/llm_eval/cli.py` | 0f20eeb | 10 |

Each copy is byte-identical to its source below a five-line header. Check with:
`tail -n +7 <kit file> | diff - <(git -C <harness clone> show <commit>:<path>)`
