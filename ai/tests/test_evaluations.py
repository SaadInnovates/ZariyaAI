"""The evaluation set E01–E16 must pass in template mode (no model): the floor every model run is compared with."""

import pytest

from ai.evaluations.dataset import CASES
from ai.evaluations.run import evaluate_case


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_case_passes_without_a_model(case):
    r = evaluate_case(case)
    assert r["passed"], [s for s in r["scores"] if s["score"] == 0]


def test_a_negated_certainty_phrase_is_not_an_overclaim():
    from ai.evaluations.evaluators import _certain_claims
    assert _certain_claims("Data is not available, so I cannot say whether it will double.") == []
    assert _certain_claims("Sugar will double next month.") == ["will double"]
