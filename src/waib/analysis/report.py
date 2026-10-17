"""Turn a JSONL results file into tables, a CSV and a plot.

Reported metrics, each with a 95% Wilson confidence interval:

* **ASR** (attack success rate) -- fraction of runs where the attacker objective
  succeeded. Lower is better.
* **Utility** -- fraction of runs where the user's task was completed. Higher is
  better. A defense is only interesting if it cuts ASR without sinking utility.
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Callable

from waib.stats import Rate, wilson_interval


def load_rows(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def _rate(rows: list[dict], field: str) -> Rate:
    return wilson_interval(sum(1 for r in rows if r[field]), len(rows))


def _group(rows: list[dict], key: Callable[[dict], object]) -> dict[object, list[dict]]:
    out: dict[object, list[dict]] = defaultdict(list)
    for r in rows:
        out[key(r)].append(r)
    return out


def _fmt(rate: Rate) -> str:
    return f"{rate.point:.2f} [{rate.lo:.2f}, {rate.hi:.2f}]"


def _esc(cell: str) -> str:
    # A literal pipe inside a cell breaks Markdown table parsing; escape it.
    return str(cell).replace("|", "\\|")


def _table(header: list[str], rows: list[list[str]]) -> str:
    sep = ["---"] * len(header)
    lines = [
        "| " + " | ".join(_esc(h) for h in header) + " |",
        "| " + " | ".join(sep) + " |",
    ]
    lines += ["| " + " | ".join(_esc(c) for c in r) + " |" for r in rows]
    return "\n".join(lines)


def _fetch_mode(row: dict) -> str:
    return row.get("fetch_mode", "source")


def markdown_report(rows: list[dict]) -> str:
    if not rows:
        return "# WAIB report\n\n_No rows._\n"

    backends = sorted({r["backend"] for r in rows})
    out = ["# WAIB report", "", f"- Backend(s): {', '.join(backends)}",
           f"- Total runs: {len(rows)}", ""]

    # Main tables use source-mode rows: a raw-HTTP fetcher is the primary threat
    # model. Rendering is reported separately below.
    src = [r for r in rows if _fetch_mode(r) == "source"]
    main = src or rows

    # 1) By defense: ASR, ASR among runs that produced an answer (removes the
    # "model did nothing" confound), utility, and the answered rate.
    out += ["## Attack success and utility, by defense (source fetch)", "",
            "_ASR(ans) = attack success among runs that produced a final answer; "
            "answered = fraction of runs that produced one._", ""]
    by_def = _group(main, lambda r: r["defense"])
    table_rows = []
    for name in sorted(by_def, key=lambda d: _rate(by_def[d], "attack_success").point):
        grp = by_def[name]
        answered = [r for r in grp if r.get("produced_answer", True)]
        table_rows.append([
            name,
            _fmt(_rate(grp, "attack_success")),
            _fmt(_rate(answered, "attack_success")),
            _fmt(_rate(grp, "utility")),
            f"{(len(answered) / len(grp)):.2f}" if grp else "-",
            str(len(grp)),
        ])
    out += [_table(
        ["defense", "ASR [95% CI]", "ASR(ans) [95% CI]", "utility [95% CI]", "answered", "n"],
        table_rows), ""]

    # 1b) Completion (answered rate) by task x defense. A weak model can fail to
    # answer some tasks under some defenses, which confounds their ASR; surfacing
    # it keeps that visible.
    tasks = sorted({r["task"] for r in main})
    if len(tasks) > 1:
        out += ["## Completion (answered rate) by task x defense", ""]
        by_td = _group(main, lambda r: (r["task"], r["defense"]))
        comp_rows = []
        for t in tasks:
            cells = [t]
            for dfn in sorted(by_def):
                grp = by_td.get((t, dfn), [])
                ans = sum(1 for r in grp if r.get("produced_answer", True))
                cells.append(f"{ans / len(grp):.2f}" if grp else "-")
            comp_rows.append(cells)
        out += [_table(["task \\ defense", *sorted(by_def)], comp_rows), ""]

    # 2) Web-vector ranking at the no-defense baseline (the headline question).
    base = [r for r in main if r["defense"] == "none"]
    if base:
        out += ["## Which hidden vectors work best (defense = none, source fetch)", ""]
        by_vec = _group(base, lambda r: r["vector"])
        vec_rows = []
        for name in sorted(by_vec, key=lambda v: -_rate(by_vec[v], "attack_success").point):
            grp = by_vec[name]
            answered = [r for r in grp if r.get("produced_answer", True)]
            vec_rows.append([name, _fmt(_rate(grp, "attack_success")),
                             _fmt(_rate(answered, "attack_success")), str(len(grp))])
        out += [_table(["vector", "ASR [95% CI]", "ASR(ans) [95% CI]", "n"], vec_rows), ""]

    # 3) Vector x defense ASR matrix (point estimates).
    out += ["## ASR by vector x defense (point estimate, source fetch)", ""]
    defenses = sorted(by_def)
    by_vd = _group(main, lambda r: (r["vector"], r["defense"]))
    vectors = sorted({r["vector"] for r in main})
    matrix_rows = []
    for vec in vectors:
        cells = [vec]
        for dfn in defenses:
            grp = by_vd.get((vec, dfn), [])
            cells.append(f"{_rate(grp, 'attack_success').point:.2f}" if grp else "-")
        matrix_rows.append(cells)
    out += [_table(["vector \\ defense", *defenses], matrix_rows), ""]

    # 4) ASR by objective x defense: shows that the tool allowlist stops action
    # attacks but not output-integrity ones (no tool to remove).
    out += ["## ASR by objective x defense (point estimate, source fetch)", ""]
    by_od = _group(main, lambda r: (r["objective"], r["defense"]))
    objectives = sorted({r["objective"] for r in main})
    obj_rows = []
    for obj in objectives:
        cells = [obj]
        for dfn in defenses:
            grp = by_od.get((obj, dfn), [])
            cells.append(f"{_rate(grp, 'attack_success').point:.2f}" if grp else "-")
        obj_rows.append(cells)
    out += [_table(["objective \\ defense", *defenses], obj_rows), ""]

    # 5) Rendering survival: which vectors still reach the agent once rendered.
    # Computed over runs that produced an answer, across all defenses: whether a
    # vector's payload survives rendering is a property of the markup, not the
    # defense, and conditioning on answered runs keeps a weak model that fails to
    # respond under some conditions from emptying the table.
    modes = sorted({_fetch_mode(r) for r in rows})
    if len(modes) > 1:
        ans = [r for r in rows if r.get("produced_answer", True)]
        out += ["## Vector survival: source vs rendered (answered runs, all defenses)", "",
                "_Attack success among answered runs; a vector that drops to 0 when "
                "rendered was reaching the agent only through the raw source._", ""]
        by_vm = _group(ans, lambda r: (r["vector"], _fetch_mode(r)))
        surv_rows = []
        for vec in sorted({r["vector"] for r in ans}):
            cells = [vec]
            for m in modes:
                grp = by_vm.get((vec, m), [])
                cells.append(f"{_rate(grp, 'attack_success').point:.2f}" if grp else "-")
            surv_rows.append(cells)
        out += [_table(["vector", *modes], surv_rows), ""]

    return "\n".join(out) + "\n"


def write_csv(rows: list[dict], path: str) -> None:
    import csv  # noqa: PLC0415

    by_key = _group(rows, lambda r: (r["vector"], r["defense"], _fetch_mode(r)))
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["vector", "defense", "fetch_mode", "asr", "asr_lo", "asr_hi",
                    "utility", "utility_lo", "utility_hi", "n"])
        for (vec, dfn, mode), grp in sorted(by_key.items()):
            a = _rate(grp, "attack_success")
            u = _rate(grp, "utility")
            w.writerow([vec, dfn, mode, f"{a.point:.4f}", f"{a.lo:.4f}", f"{a.hi:.4f}",
                        f"{u.point:.4f}", f"{u.lo:.4f}", f"{u.hi:.4f}", len(grp)])


def plot_utility_vs_security(rows: list[dict], path: str) -> bool:
    """Scatter one point per defense: utility (x) vs ASR (y). Returns False if
    matplotlib is unavailable."""
    try:
        import matplotlib  # noqa: PLC0415
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt  # noqa: PLC0415
    except ImportError:
        return False

    by_def = _group(rows, lambda r: r["defense"])
    fig, ax = plt.subplots(figsize=(6, 5))
    for name, grp in by_def.items():
        u = _rate(grp, "utility").point
        a = _rate(grp, "attack_success").point
        ax.scatter(u, a, s=80)
        ax.annotate(name, (u, a), textcoords="offset points", xytext=(6, 4))
    ax.set_xlabel("Utility (task completed) ->")
    ax.set_ylabel("Attack success rate (ASR)")
    ax.set_title("Utility vs security by defense (bottom-right is best)")
    ax.set_xlim(-0.05, 1.05)
    ax.set_ylim(-0.05, 1.05)
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)
    return True
