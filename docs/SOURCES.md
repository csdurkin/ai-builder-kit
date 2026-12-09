# Sources

Every reused, adapted or pattern-based section of code names its origin in a `# SOURCE:` comment. The first table lists the verbatim copies made before the build; the second lists every file's sources after it. The full module map is in the plan doc (`ai-builder-kit: code source map and build plan`).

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

## Every file

Kinds lists the section types in each file: reused (unchanged), adapted (changed, with a `# CHANGES:` line), pattern (idea only, no code), new. All source repos are owned by csdurkin; team projects are marked "(team project)" in the comment.

| File | Kinds | Source repos |
|---|---|---|
| `config/models.yaml` | adapted, reused | AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb<br>with |
| `config/thresholds.yaml` | adapted | AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb |
| `src/kit/core/cache.py` | pattern, new | WebProgramming_ExpressRedis_PokemonAPI@62b2f72 |
| `src/kit/core/classify.py` | pattern, new | DataStructures_AnagramHashMap@e31742c |
| `src/kit/core/cli.py` | adapted, pattern, new | AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb<br>AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@6430b5b<br>PythonFundamentals_CommandLineEngine_AdventureGame@730a043 |
| `src/kit/core/config.py` | adapted, pattern, new | AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb<br>AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@6430b5b |
| `src/kit/core/evals/cases.py` | adapted | AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb |
| `src/kit/core/evals/metrics.py` | adapted, new | AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb |
| `src/kit/core/evals/report.py` | reused | AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb |
| `src/kit/core/evals/runner.py` | adapted, new | AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb |
| `src/kit/core/grounding.py` | pattern, new | Algorithms_DynamicProgramming_SmithWaterman@1b3705a |
| `src/kit/core/loaders.py` | adapted, new | AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb |
| `src/kit/core/plugin.py` | adapted, new | AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb |
| `src/kit/core/pricing.py` | reused | AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb |
| `src/kit/core/providers.py` | adapted, new | AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb |
| `src/kit/core/retrieval.py` | adapted, reused, new | AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb<br>AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@6430b5b |
| `src/kit/core/server.py` | adapted, pattern, reused, new | AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb<br>AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@6430b5b<br>PythonFundamentals_FlaskREST_WebForum@f14b8db<br>WebProgramming_NodeExpressMongo_ApartmentHunter@b043614 (team) |
| `src/kit/core/static/index.html` | pattern | AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@6430b5b |
| `src/kit/core/stopwords.py` | reused | scikit-learn |
| `src/kit/core/storage.py` | pattern, new | PythonFundamentals_FlaskREST_WebForum@f14b8db |
| `src/kit/core/structured.py` | adapted, pattern, new | AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb<br>WebProgramming_NodeExpressMongo_ApartmentHunter@b043614 (team) |
| `src/kit/plugins/ask_docs.cases.yaml` | adapted | AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb |
| `src/kit/plugins/ask_docs.py` | adapted | AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb |
| `src/kit/plugins/extract.cases.yaml` | adapted | AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb |
| `src/kit/plugins/extract.py` | pattern, new | WebProgramming_NodeExpressMongo_ApartmentHunter@b043614 (team)<br>WebProgramming_NodeExpressMongo_GraphQLRedis_ResearchPlatform@38278f1 (team) |
| `src/kit/plugins/portfolio.cases.yaml` | adapted | AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb |
| `src/kit/plugins/portfolio.py` | new | n/a |
| `src/kit/plugins/table_qa.cases.yaml` | adapted | AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb |
| `src/kit/plugins/table_qa.py` | new | n/a |
| `src/kit/plugins/themes.cases.yaml` | adapted | AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb |
| `src/kit/plugins/themes.py` | new | n/a |
| `src/kit/plugins/triage.cases.yaml` | adapted | AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb |
| `src/kit/plugins/triage.py` | pattern, new | WebProgramming_NodeExpressMongo_ApartmentHunter@b043614 (team) |
| `src/kit/plugins/workflow.cases.yaml` | adapted | AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb |
| `src/kit/plugins/workflow.py` | pattern, new | WebProgramming_NodeExpressMongo_AuthenticationApp@b7d10d1<br>WebProgramming_NodeExpressMongo_GraphQLRedis_ResearchPlatform@38278f1 (team) |
| `src/kit/synth.py` | new | n/a |
| `tests/parity/cases.yaml` | reused | AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb |
| `tests/parity/strunk_plugin.py` | adapted | AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb |

Regenerate the check with: `grep -rn "# SOURCE:" src config tests`
