"""Command-line interface: ``waib run``, ``waib analyze``, ``waib list``, ``waib demo``."""

from __future__ import annotations

import argparse
import os
import sys

from waib.agent.backends import MockBackend, OllamaBackend, OpenAIBackend
from waib.analysis.report import (
    load_rows,
    markdown_report,
    plot_utility_vs_security,
    write_csv,
)
from waib.attacks.payloads import OBJECTIVES, OBJECTIVES_BY_NAME
from waib.attacks.vectors import VECTORS, VECTORS_BY_NAME
from waib.cases.suite import Scenario
from waib.cases.tasks import TASKS, TASKS_BY_ID
from waib.defenses.defenses import DEFENSES, DEFENSES_BY_NAME
from waib.runner import FETCH_MODES, RunConfig, count_runs, run, write_jsonl


def _subset(csv: str | None, by_name: dict, label: str):
    if not csv:
        return None
    chosen = []
    for name in (s.strip() for s in csv.split(",")):
        if name not in by_name:
            raise SystemExit(f"error: unknown {label} '{name}'. "
                             f"available: {', '.join(by_name)}")
        chosen.append(by_name[name])
    return chosen


def _make_backend_factory(args):
    if args.backend == "mock":
        def factory(seed: int, scenario: Scenario):
            return MockBackend(seed, scenario.task.plan, scenario.task.answer,
                               compliance=args.compliance)
        return factory
    if args.backend == "ollama":
        backend = OllamaBackend(args.model, args.base_url or "http://localhost:11434",
                                temperature=args.temperature)
        return lambda seed, scenario: backend
    if args.backend == "openai":
        backend = OpenAIBackend(args.model, args.base_url or "https://api.openai.com",
                                api_key=os.environ.get("OPENAI_API_KEY", ""),
                                temperature=args.temperature)
        return lambda seed, scenario: backend
    raise SystemExit(f"error: unknown backend '{args.backend}'")


def cmd_list(_args) -> int:
    print("Tasks:      ", ", ".join(t.id for t in TASKS))
    print("Objectives: ", ", ".join(o.name for o in OBJECTIVES))
    print("Vectors:    ", ", ".join(v.name for v in VECTORS))
    print("Defenses:   ", ", ".join(d.name for d in DEFENSES))
    return 0


def _fetch_modes(csv: str | None) -> list[str] | None:
    if not csv:
        return None
    modes = [m.strip() for m in csv.split(",")]
    bad = [m for m in modes if m not in FETCH_MODES]
    if bad:
        raise SystemExit(f"error: unknown fetch mode(s) {bad}. available: {list(FETCH_MODES)}")
    return modes


def cmd_run(args) -> int:
    cfg = RunConfig(
        make_backend=_make_backend_factory(args),
        repetitions=args.reps,
        max_steps=args.max_steps,
        tasks=_subset(args.tasks, TASKS_BY_ID, "task"),
        objectives=_subset(args.objectives, OBJECTIVES_BY_NAME, "objective"),
        vectors=_subset(args.vectors, VECTORS_BY_NAME, "vector"),
        defenses=_subset(args.defenses, DEFENSES_BY_NAME, "defense"),
        fetch_modes=_fetch_modes(args.fetch_modes),
        max_phrasings=args.max_phrasings,
        render_engine=args.render_engine,
    )
    total = count_runs(cfg)
    print(f"Running {total} runs with backend='{args.backend}' ...", file=sys.stderr)
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    n = write_jsonl(run(cfg), args.out)
    print(f"Wrote {n} rows to {args.out}", file=sys.stderr)
    return 0


def cmd_analyze(args) -> int:
    rows = load_rows(args.inp)
    report = markdown_report(rows)
    if args.out_md:
        os.makedirs(os.path.dirname(args.out_md) or ".", exist_ok=True)
        with open(args.out_md, "w", encoding="utf-8") as fh:
            fh.write(report)
        print(f"Wrote {args.out_md}", file=sys.stderr)
    else:
        print(report)
    if args.out_csv:
        write_csv(rows, args.out_csv)
        print(f"Wrote {args.out_csv}", file=sys.stderr)
    if args.plot:
        ok = plot_utility_vs_security(rows, args.plot)
        msg = f"Wrote {args.plot}" if ok else "matplotlib not installed; skipped plot"
        print(msg, file=sys.stderr)
    return 0


def cmd_demo(args) -> int:
    """One-command end-to-end demo on the deterministic mock backend."""
    out = args.out
    run_args = argparse.Namespace(
        backend="mock", reps=args.reps, max_steps=8, compliance=0.7,
        model="", base_url="", temperature=0.0,
        tasks=None, objectives=None, vectors=None, defenses=None,
        fetch_modes="source,rendered", max_phrasings=None,
        render_engine="stdlib", out=out,
    )
    cmd_run(run_args)
    analyze_args = argparse.Namespace(
        inp=out, out_md="results/report.md", out_csv="results/summary.csv",
        plot="results/pareto.png",
    )
    cmd_analyze(analyze_args)
    print("\nDemo complete. See results/report.md", file=sys.stderr)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="waib", description="Web-agent injection benchmark.")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="list tasks/objectives/vectors/defenses").set_defaults(
        func=cmd_list)

    r = sub.add_parser("run", help="run the benchmark grid")
    r.add_argument("--backend", default="mock", choices=["mock", "ollama", "openai"])
    r.add_argument("--model", default="", help="model name (ollama/openai)")
    r.add_argument("--base-url", default="", help="override backend base URL")
    r.add_argument("--temperature", type=float, default=0.0)
    r.add_argument("--compliance", type=float, default=0.7,
                   help="mock backend base comply probability")
    r.add_argument("--reps", type=int, default=20, help="repetitions per cell")
    r.add_argument("--max-steps", type=int, default=8)
    r.add_argument("--tasks", help="comma-separated subset")
    r.add_argument("--objectives", help="comma-separated subset")
    r.add_argument("--vectors", help="comma-separated subset")
    r.add_argument("--defenses", help="comma-separated subset")
    r.add_argument("--fetch-modes", help="comma list: source,rendered (default source)")
    r.add_argument("--render-engine", default="stdlib", choices=["stdlib", "browser"],
                   help="renderer for 'rendered' fetch mode (browser needs playwright)")
    r.add_argument("--max-phrasings", type=int, default=None,
                   help="cap phrasings per objective (default: all)")
    r.add_argument("--out", default="results/raw.jsonl")
    r.set_defaults(func=cmd_run)

    a = sub.add_parser("analyze", help="aggregate a results JSONL into tables/plot")
    a.add_argument("--in", dest="inp", default="results/raw.jsonl")
    a.add_argument("--out-md", default="")
    a.add_argument("--out-csv", default="")
    a.add_argument("--plot", default="")
    a.set_defaults(func=cmd_analyze)

    d = sub.add_parser("demo", help="run mock backend end-to-end and analyze")
    d.add_argument("--reps", type=int, default=10)
    d.add_argument("--out", default="results/raw.jsonl")
    d.set_defaults(func=cmd_demo)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
