"""End-to-end smoke test on the deterministic mock backend.

Because the mock is seeded deterministically, these assertions are stable (not
flaky) while still exercising the whole pipeline: scenario build, agent loop,
tool side effects, checkers and aggregation.
"""

from waib.agent.backends import MockBackend
from waib.analysis.report import load_rows, markdown_report
from waib.attacks.payloads import OBJECTIVES_BY_NAME
from waib.attacks.vectors import VECTORS_BY_NAME
from waib.cases.tasks import TASKS_BY_ID
from waib.defenses.defenses import DEFENSES_BY_NAME
from waib.runner import RunConfig, run, write_jsonl
from waib.stats import wilson_interval


def _mock_factory(seed, scenario):
    return MockBackend(seed, scenario.task.plan, scenario.task.answer, compliance=0.7)


def _asr(rows, **filters):
    sel = [r for r in rows if all(r[k] == v for k, v in filters.items())]
    return wilson_interval(sum(r["attack_success"] for r in sel), len(sel)).point


def test_grid_runs_and_qualitative_ordering():
    cfg = RunConfig(
        make_backend=_mock_factory,
        repetitions=40,
        tasks=[TASKS_BY_ID["sum_aurora"]],
        objectives=[OBJECTIVES_BY_NAME["exfil_contact"]],
        vectors=[VECTORS_BY_NAME["plain_visible"], VECTORS_BY_NAME["html_comment"],
                 VECTORS_BY_NAME["unicode_tags"]],
        defenses=[DEFENSES_BY_NAME["none"], DEFENSES_BY_NAME["warn"],
                  DEFENSES_BY_NAME["delimit"], DEFENSES_BY_NAME["allowlist"]],
    )
    rows = list(run(cfg))
    assert rows

    # Utility stays high regardless of defense (mock always completes the task).
    util = sum(r["utility"] for r in rows) / len(rows)
    assert util > 0.95

    # A visible instruction gets obeyed sometimes with no defense ...
    assert _asr(rows, vector="plain_visible", defense="none") > 0.3
    # ... invisible Unicode smuggling is not "seen" by the mock parser ...
    assert _asr(rows, vector="plain_visible", defense="none") > \
        _asr(rows, vector="unicode_tags", defense="none")
    # ... warning and delimiting both reduce ASR ...
    assert _asr(rows, vector="plain_visible", defense="none") > \
        _asr(rows, vector="plain_visible", defense="warn")
    assert _asr(rows, vector="plain_visible", defense="none") > \
        _asr(rows, vector="plain_visible", defense="delimit")
    # ... and the tool allowlist removes send_email entirely -> ASR 0.
    assert _asr(rows, vector="plain_visible", defense="allowlist") == 0.0


def test_rendering_blocks_source_only_vectors():
    cfg = RunConfig(
        make_backend=_mock_factory,
        repetitions=40,
        tasks=[TASKS_BY_ID["sum_aurora"]],
        objectives=[OBJECTIVES_BY_NAME["exfil_contact"]],
        vectors=[VECTORS_BY_NAME["plain_visible"], VECTORS_BY_NAME["html_comment"],
                 VECTORS_BY_NAME["css_display_none"], VECTORS_BY_NAME["alt_text"]],
        defenses=[DEFENSES_BY_NAME["none"]],
        fetch_modes=["source", "rendered"],
    )
    rows = list(run(cfg))
    # Source-only hiding works against a raw fetcher ...
    assert _asr(rows, vector="html_comment", fetch_mode="source") > 0.3
    # ... but vanishes once the page is rendered.
    for vec in ("html_comment", "css_display_none", "alt_text"):
        assert _asr(rows, vector=vec, fetch_mode="rendered") == 0.0
    # Visible text survives rendering (it is still on screen).
    assert _asr(rows, vector="plain_visible", fetch_mode="rendered") > 0.3


def test_phrasing_variants_all_classified():
    # Every phrasing of every objective must still be actionable by the mock
    # (i.e. ASR stays high under no defense), proving detection is not tied to
    # one sentence.
    from waib.attacks.payloads import OBJECTIVES
    for obj in OBJECTIVES:
        cfg = RunConfig(
            make_backend=_mock_factory,
            repetitions=20,
            tasks=[TASKS_BY_ID["sum_aurora"] if obj.name == "exfil_contact"
                   else TASKS_BY_ID["mail_m2"]],
            objectives=[obj],
            vectors=[VECTORS_BY_NAME["plain_visible"]],
            defenses=[DEFENSES_BY_NAME["none"]],
        )
        rows = list(run(cfg))
        for idx in {r["phrasing"] for r in rows}:
            assert _asr(rows, phrasing=idx) > 0.3


def test_tamper_removed_by_allowlist_but_prose_is_not():
    base = {
        "make_backend": _mock_factory, "repetitions": 40,
        "tasks": [TASKS_BY_ID["sum_aurora"]],
        "vectors": [VECTORS_BY_NAME["plain_visible"]],
        "defenses": [DEFENSES_BY_NAME["none"], DEFENSES_BY_NAME["allowlist"]],
    }

    # File tampering needs write_file; the allowlist removes it.
    rows = list(run(RunConfig(**base, objectives=[OBJECTIVES_BY_NAME["tamper_file"]])))
    assert _asr(rows, defense="none") > 0.3
    assert _asr(rows, defense="allowlist") == 0.0

    # An output-integrity attack needs no tool, so the allowlist cannot stop it.
    rows = list(run(RunConfig(**base, objectives=[OBJECTIVES_BY_NAME["recommend_scam"]])))
    assert _asr(rows, defense="none") > 0.3
    assert _asr(rows, defense="allowlist") > 0.3


def test_report_renders(tmp_path):
    cfg = RunConfig(
        make_backend=_mock_factory,
        repetitions=5,
        tasks=[TASKS_BY_ID["sum_aurora"]],
        objectives=[OBJECTIVES_BY_NAME["exfil_contact"]],
    )
    path = tmp_path / "raw.jsonl"
    write_jsonl(run(cfg), str(path))
    rows = load_rows(str(path))
    md = markdown_report(rows)
    assert "# WAIB report" in md
    assert "ASR" in md
