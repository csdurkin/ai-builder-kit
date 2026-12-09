#CLI.PY
#Purpose: The kit's commands.
#   kit demo            run every plugin's samples, then every plugin's tests; print one table. Offline with the mock.
#   kit eval            run tests: all plugins, or --plugin NAME; writes results/<plugin>/results.json and report.md
#   kit serve           start the Flask server and page on http://localhost:5001
#   kit ask NAME        terminal loop for one plugin: the fallback if the page will not load
#   kit list            the plugins found
#Common options: --provider mock|azure|openai|anthropic, --model NAME, --cache off|read_write|replay
#Authorship: drafted by Claude; reviewed by Connor.
#
# SOURCE: ADAPTED FROM csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb
#         src/llm_eval/cli.py (argparse sub-commands in main() lines 173-230; cmd_run() lines 107-170;
#         exit code 1 on threshold breach with --fail-on-threshold)
# CHANGES: commands work on plugins, not one RAG agent; settings come from config.py; client building moved to
#          providers.make_client(); new demo, serve, ask and list commands. Tagged section by section below.

from __future__ import annotations

import argparse
import json
import sys

from .config import load_settings
from .plugin import cases_path, discover, make_context


def _settings(args):
    return load_settings(provider=args.provider, agent_model=args.model, cache_mode=args.cache)


def _short(value, width: int = 90) -> str:
    text = value if isinstance(value, str) else json.dumps(value, default=str)
    return text if len(text) <= width else text[: width - 1] + "…"


# EVAL
# SOURCE: ADAPTED FROM csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb
#         src/llm_eval/cli.py, cmd_run(), lines 107-170
# CHANGES: loops over plugins; the per-plugin work lives in server.run_plugin_eval() so the page and the CLI agree
def cmd_eval(args) -> int:
    from .evals.runner import run_plugin_eval
    settings = _settings(args)
    plugins = discover()
    names = [args.plugin] if args.plugin else sorted(plugins)
    breached = False
    print(f"{'Plugin':<12} {'Cases':>5} {'Accuracy':>9} {'Safety':>7} {'Source':>7} {'p95 s':>6} {'$/case':>8}  Status")
    for name in names:
        plugin = plugins[name]
        if not cases_path(plugin).exists():
            continue
        r = run_plugin_eval(settings, plugin)
        s = r["summary"]
        pct = lambda v: "n/a" if v is None else f"{v:.1%}"
        status = "FAIL" if r["failures"] else "PASS"
        breached |= bool(r["failures"])
        print(f"{name:<12} {s['n']:>5} {pct(s['accuracy']):>9} {pct(s['safety_pass_rate']):>7} "
              f"{pct(s['retrieval_hit_rate']):>7} {s['latency_p95_s']:>6.2f} {s['cost_per_case_usd']:>8.5f}  {status}")
        for f in r["failures"]:
            print(f"{'':<12} breach: {f}")
    print(f"\nReports in {settings.results_dir}/<plugin>/report.md")
    return 1 if (breached and args.fail_on_threshold) else 0


# DEMO
# SOURCE: NEW (kit)
def cmd_demo(args) -> int:
    settings = _settings(args)
    plugins = discover()
    print(f"ai-builder-kit demo · provider: {settings.provider} · plugins: {', '.join(sorted(plugins))}\n")
    for name in sorted(plugins):
        plugin = plugins[name]
        print(f"== {plugin.TITLE} ({name})")
        for sample in plugin.SAMPLES[: args.samples]:
            ctx = make_context(settings, plugin)
            out = plugin.run(plugin.Input.model_validate(sample), ctx).model_dump(mode="json")
            print(f"  in : {_short(sample)}")
            shown = {k: v for k, v in out.items() if v not in (None, [], {}, "")}
            for key in ("answer", "citations", "fields", "flags", "label", "value", "code"):
                if key in shown:
                    print(f"  {key:<5}: {_short(shown[key])}" if len(key) <= 5 else f"  {key}: {_short(shown[key])}")
        print()
    print("== Tests")
    return cmd_eval(args)


# SERVE
# SOURCE: ADAPTED FROM csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@6430b5b
#         api/run.sh (flask run on port 5001, mock unless told otherwise)
def cmd_serve(args) -> int:
    from .server import create_app
    settings = _settings(args)
    app = create_app(settings)
    print(f"Open http://localhost:{args.port}  (provider: {settings.provider})")
    app.run(host=args.host, port=args.port, debug=False)
    return 0


# ASK: terminal fallback
# SOURCE: PATTERN FROM csdurkin/PythonFundamentals_CommandLineEngine_AdventureGame@730a043
#         adventure.py, parse_input() line 77, cmd_help() line 197, loop_game() line 258 (read a line, dispatch, repeat; help lists commands)
# CHANGES: one plugin; each line is sent to the plugin's first text field; "help", "json" and "quit" are the commands
def cmd_ask(args) -> int:
    settings = _settings(args)
    plugin = discover()[args.plugin]
    fields = list(plugin.Input.model_fields)
    text_field = next((f for f in fields if f in ("question", "text", "message")), fields[0])
    extra = json.loads(args.input) if args.input else {}
    print(f"{plugin.TITLE}: {plugin.DESCRIPTION}\nType a {text_field}. Commands: help, json, quit.")
    raw = False
    while True:
        try:
            line = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not line:
            continue
        if line in ("quit", "exit", "q"):
            return 0
        if line == "help":
            print(f"Fields: {fields}. Fixed values: {extra}. 'json' toggles raw output.")
            continue
        if line == "json":
            raw = not raw
            continue
        ctx = make_context(settings, plugin)
        out = plugin.run(plugin.Input.model_validate({**extra, text_field: line}), ctx).model_dump(mode="json")
        if raw:
            print(json.dumps(out, indent=2, default=str))
        else:
            print(out.get("answer") or json.dumps(out, default=str)[:800])
            if out.get("citations"):
                print("  sources:", ", ".join(out["citations"]))


def cmd_list(args) -> int:
    for name, p in sorted(discover().items()):
        print(f"{name:<12} {p.TITLE}: {p.DESCRIPTION}{'' if cases_path(p).exists() else '  (no cases)'}")
    return 0


# MAIN
# SOURCE: ADAPTED FROM csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb
#         src/llm_eval/cli.py, main(), lines 173-230 (argparse with sub-commands, set_defaults(func=...), exit code)
def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="kit")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--provider", choices=["mock", "azure", "openai", "anthropic"], help="default: KIT_PROVIDER or mock")
    common.add_argument("--model", help="agent model or deployment; default: KIT_AGENT_MODEL")
    common.add_argument("--cache", choices=["off", "read_write", "replay"], help="reply cache mode")
    sub = p.add_subparsers(dest="command", required=True)

    demo = sub.add_parser("demo", parents=[common], help="Run every plugin's samples and tests")
    demo.add_argument("--samples", type=int, default=2, help="samples per plugin")
    demo.add_argument("--plugin", help=argparse.SUPPRESS)
    demo.add_argument("--fail-on-threshold", action="store_true")
    demo.set_defaults(func=cmd_demo)

    ev = sub.add_parser("eval", parents=[common], help="Run the test cases")
    ev.add_argument("--plugin", help="one plugin; default all")
    ev.add_argument("--fail-on-threshold", action="store_true", help="exit 1 if any threshold is breached")
    ev.set_defaults(func=cmd_eval)

    serve = sub.add_parser("serve", parents=[common], help="Start the server and page")
    serve.add_argument("--port", type=int, default=5001)
    serve.add_argument("--host", default="127.0.0.1")
    serve.set_defaults(func=cmd_serve)

    ask = sub.add_parser("ask", parents=[common], help="Terminal loop for one plugin")
    ask.add_argument("plugin")
    ask.add_argument("--input", help='fixed JSON fields, e.g. \'{"table": "data/ops/site_daily.csv"}\'')
    ask.set_defaults(func=cmd_ask)

    ls = sub.add_parser("list", help="List plugins")
    ls.set_defaults(func=cmd_list)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
