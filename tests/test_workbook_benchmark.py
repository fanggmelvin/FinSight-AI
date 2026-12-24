import pytest

from benchmarks.corpus import make_case
from benchmarks.verification import check_cells, check_financials, open_case


@pytest.fixture(params=[(kind, index) for kind in ("transaction", "annual") for index in range(1, 13)],
                ids=lambda case: f"{case[0]}-{case[1]}")
def workbook(request):
    kind, index = request.param
    return make_case(index, kind)


def test_golden_financial_outputs(workbook):
    checks = check_financials(workbook, open_case(workbook))
    assert checks
    assert not [check for check in checks if not check.passed]


def test_golden_workbook_answers_and_citations(workbook):
    checks = check_cells(open_case(workbook), workbook.sheet, workbook.cells)
    assert checks
    assert not [check for check in checks if not check.passed]
