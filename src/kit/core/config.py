#CONFIG.PY
#Purpose: One settings object for the whole kit, read from .env and the environment. Every plugin, the server,
#         the CLI and the evals read settings from here, so nothing else touches os.environ.
#Primary Components:
#   Settings (dataclass): provider, models, folders and thresholds
#   load_settings (function): reads .env (if python-dotenv is installed), then the environment, then defaults
#Key behaviour: provider defaults to "mock", so a fresh clone runs offline and a mistake costs nothing.
#Authorship: drafted by Claude; reviewed by Connor.

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]          # repo root: src/kit/core/config.py -> ai-builder-kit/


# SETTINGS
# SOURCE: PATTERN FROM csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@6430b5b
#         api/app.py, module constants lines 48-56 (PROVIDER from LLM_PROVIDER, mock unless told otherwise; limits from env)
@dataclass
class Settings:
    provider: str = "mock"                          # mock | azure | openai | anthropic
    agent_model: str = "agent-gpt-4.1-mini"         # deployment or model name; see config/models.yaml
    judge_model: str = "judge-gpt-5-mini-2"
    data_dir: Path = ROOT / "data"
    results_dir: Path = ROOT / "results"
    state_dir: Path = ROOT / "results" / "state"    # storage, audit log and cache live here (git-ignored)
    models_path: Path = ROOT / "config" / "models.yaml"
    thresholds_path: Path = ROOT / "config" / "thresholds.yaml"
    review_threshold: float = 0.7                   # below this confidence a person reviews the output
    cache_mode: str = "read_write"                  # off | read_write | replay


# LOAD ENV
# SOURCE: ADAPTED FROM csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb
#         src/llm_eval/cli.py, _load_env(), lines 53-58
# CHANGES: takes a file path; still a no-op when python-dotenv is missing, so mock runs need no extra install
def _load_env(env_file: str | Path) -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv(env_file)


# LOAD SETTINGS
# SOURCE: NEW (kit)
def load_settings(env_file: str | Path = ROOT / ".env", **overrides) -> Settings:
    _load_env(env_file)
    env = os.environ.get
    s = Settings(
        provider=env("KIT_PROVIDER", "mock"),
        agent_model=env("KIT_AGENT_MODEL", Settings.agent_model),
        judge_model=env("KIT_JUDGE_MODEL", Settings.judge_model),
        data_dir=Path(env("KIT_DATA_DIR", str(Settings.data_dir))),
        results_dir=Path(env("KIT_RESULTS_DIR", str(Settings.results_dir))),
        state_dir=Path(env("KIT_STATE_DIR", str(Settings.state_dir))),
        review_threshold=float(env("KIT_REVIEW_THRESHOLD", Settings.review_threshold)),
        cache_mode=env("KIT_CACHE_MODE", Settings.cache_mode),
    )
    for key, value in overrides.items():            # CLI flags and tests win over the environment
        if value is not None:
            setattr(s, key, value)
    return s
