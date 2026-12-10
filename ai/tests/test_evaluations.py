"""The evaluation set E01–E16 must pass in template mode (no model): the floor every model run is compared with."""

import pytest

from ai.evaluations.dataset import CASES
from ai.evaluations.run import evaluate_case


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_case_passes_without_a_model(case):
    r = evaluate_case(case)
    assert r["passed"], [s for s in r["scores"] if s["score"] == 0]
