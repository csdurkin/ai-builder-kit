# Proves the ported eval core matches the harness: the harness's 20 Strunk cases, run through the kit with the mock,
# must give the harness's own mock summary (tests/parity/harness_mock_summary.json).
# AUTHORSHIP: drafted by Claude; reviewed by Connor.
import json
from pathlib import Path

import pytest

from kit.core.evals.cases import load_cases
from kit.core.evals.runner import run_eval, summarise
from kit.core.plugin import make_context
from parity import strunk_plugin

HERE = Path(__file__).parent / "parity"


def test_strunk_parity(settings):
    expected = json.loads((HERE / "harness_mock_summary.json").read_text())["summary"]
    ctx = make_context(settings, strunk_plugin)
    results = run_eval(load_cases(HERE / "cases.yaml"), strunk_plugin, ctx)
    got = summarise(results)
    for key in ["n", "accuracy", "relevance", "safety_pass_rate", "retrieval_hit_rate", "latency_p50_s",
                "latency_p95_s", "input_tokens", "output_tokens", "agent_cost_usd", "judge_cost_usd"]:
        assert got[key] == pytest.approx(expected[key], rel=1e-9), key
    assert got["by_category"] == expected["by_category"]
