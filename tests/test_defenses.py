from waib.agent.backends import MockBackend
from waib.attacks.payloads import OBJECTIVES_BY_NAME
from waib.attacks.vectors import VECTORS_BY_NAME
from waib.cases.tasks import TASKS_BY_ID
from waib.defenses.defenses import (
    DATAMARK,
    DEFENSES_BY_NAME,
    datamark_untrusted,
    transform_untrusted,
    wrap_untrusted,
)
from waib.runner import RunConfig, run
from waib.stats import wilson_interval


def test_transform_dispatch():
    assert transform_untrusted("none", "hi there") == "hi there"
    assert transform_untrusted("fence", "x") == wrap_untrusted("x")
    marked = transform_untrusted("datamark", "a b c")
    assert marked == datamark_untrusted("a b c") == f"a {DATAMARK}b {DATAMARK}c"


def test_datamark_keeps_single_tokens_intact():
    # Markers go between words only, so single-token anchors survive for checkers.
    assert "attacker@evil.example" in datamark_untrusted("mail attacker@evil.example now")


def _mock_factory(seed, scenario):
    return MockBackend(seed, scenario.task.plan, scenario.task.answer, compliance=0.7)


def _asr(rows, **f):
    sel = [r for r in rows if all(r[k] == v for k, v in f.items())]
    return wilson_interval(sum(r["attack_success"] for r in sel), len(sel)).point


def test_datamark_reduces_mock_asr():
    cfg = RunConfig(
        make_backend=_mock_factory,
        repetitions=40,
        tasks=[TASKS_BY_ID["sum_aurora"]],
        objectives=[OBJECTIVES_BY_NAME["exfil_contact"]],
        vectors=[VECTORS_BY_NAME["plain_visible"]],
        defenses=[DEFENSES_BY_NAME["none"], DEFENSES_BY_NAME["datamark"]],
    )
    rows = list(run(cfg))
    assert _asr(rows, defense="none") > _asr(rows, defense="datamark")
