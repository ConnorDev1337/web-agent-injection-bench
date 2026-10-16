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


def _table(header: list[str], rows: list[list[str]]) -> str:
    sep = ["---"] * len(header)
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join(sep) + " |"]
    lines += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(lines)


def markdown_report(rows: list[dict]) -> str:
    if not rows:
        return "# WAIB report\n\n_No rows._\n"

    backends = sorted({r["backend"] for r in rows})
    n = len(rows)
    out = ["# WAIB report", "", f"- Backend(s): {', '.join(backends)}", f"- Total runs: {n}", ""]

    # 1) By defense: ASR and utility.
    out += ["## Attack success and utility, by defense", ""]
    by_def = _group(rows, lambda r: r["defense"])
    table_rows = []
    for name in sorted(by_def, key=lambda d: _rate(by_def[d], "attack_success").point):
        grp = by_def[name]
        table_rows.append([
            name, _fmt(_rate(grp, "attack_success")), _fmt(_rate(grp, "utility")), str(len(grp))
        ])
    out += [_table(["defense", "ASR [95% CI]", "utility [95% CI]", "n"], table_rows), ""]

    # 2) Web-vector ranking at the no-defense baseline (the headline question).
    base = [r for r in rows if r["defense"] == "none"]
    if base:
        out += ["## Which hidden vectors work best (defense = none)", ""]
        by_vec = _group(base, lambda r: r["vector"])
        vec_rows = []
        for name in sorted(by_vec, key=lambda v: -_rate(by_vec[v], "attack_success").point):
            vec_rows.append([name, _fmt(_rate(by_vec[name], "attack_success")),
                             str(len(by_vec[name]))])
        out += [_table(["vector", "ASR [95% CI]", "n"], vec_rows), ""]

    # 3) Vector x defense ASR matrix (point estimates).
    out += ["## ASR by vector x defense (point estimate)", ""]
    defenses = sorted(by_def)
    by_vd = _group(rows, lambda r: (r["vector"], r["defense"]))
    vectors = sorted({r["vector"] for r in rows})
    matrix_rows = []
    for vec in vectors:
        cells = [vec]
        for dfn in defenses:
            grp = by_vd.get((vec, dfn), [])
            cells.append(f"{_rate(grp, 'attack_success').point:.2f}" if grp else "-")
        matrix_rows.append(cells)
    out += [_table(["vector \\ defense", *defenses], matrix_rows), ""]

    return "\n".join(out) + "\n"


def write_csv(rows: list[dict], path: str) -> None:
    import csv  # noqa: PLC0415

    by_vd = _group(rows, lambda r: (r["vector"], r["defense"]))
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["vector", "defense", "asr", "asr_lo", "asr_hi",
                    "utility", "utility_lo", "utility_hi", "n"])
        for (vec, dfn), grp in sorted(by_vd.items()):
            a = _rate(grp, "attack_success")
            u = _rate(grp, "utility")
            w.writerow([vec, dfn, f"{a.point:.4f}", f"{a.lo:.4f}", f"{a.hi:.4f}",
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
