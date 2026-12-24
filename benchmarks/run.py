"""Run the benchmark with `python -m benchmarks.run` from the repository root."""
import argparse
import json
from pathlib import Path
from statistics import median
from time import perf_counter
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from benchmarks.corpus import make_case
from benchmarks.real_workbooks import download_public, external_workbook, numeric_cells
from benchmarks.verification import check_cells, check_financials, check_reference_models, open_case


def evaluate(case, external=False):
    row = {"workbook": case.name, "financial": [], "source": []}
    start = perf_counter()
    try:
        upload = open_case(case)
        row["import_seconds"] = round(perf_counter() - start, 4)
        if external:
            for sheet, address, value in case.cells:
                row["source"].extend(check_cells(upload, sheet, [(address, value)]))
            row["financial"] = check_reference_models(upload, tuple(numeric_cells(case.content)))
        else:
            row["financial"] = check_financials(case, upload)
            row["source"] = check_cells(upload, case.sheet, case.cells)
    except Exception as error:
        row["error"] = f"{type(error).__name__}: {error}"
    row["total_seconds"] = round(perf_counter() - start, 4)
    return row


def summarize(results):
    checks = [check for row in results for category in ("financial", "source") for check in row[category]]
    completed = [row for row in results if "error" not in row]
    families = {
        "financial": [check for row in results for check in row["financial"] if isinstance(check.expected, (float, int)) and not isinstance(check.expected, bool)],
        "cell_values": [check for row in results for check in row["source"] if check.name.endswith(" value")],
        "cell_citations": [check for row in results for check in row["source"] if check.name.endswith(" citation")],
    }
    return {
        "workbooks_attempted": len(results), "workbooks_completed": len(completed),
        "workbooks_all_checks_passed": sum(all(check.passed for key in ("financial", "source") for check in row[key])
                                          for row in completed),
        "checks_passed": sum(check.passed for check in checks), "checks_completed": len(checks),
        "breakdown": {name: {"passed": sum(check.passed for check in cases), "completed": len(cases)}
                      for name, cases in families.items()},
        "median_import_seconds": round(median(row["import_seconds"] for row in completed), 4) if completed else None,
        "median_machine_seconds_per_workbook": round(median(row["total_seconds"] for row in completed), 4) if completed else None,
        "failures": [f"{row['workbook']}: {row['error']}" for row in results if "error" in row] + [
            f"{row['workbook']}: {check.name} expected {check.expected!r}, got {check.actual!r}"
            for row in results for category in ("financial", "source") for check in row[category] if not check.passed
        ],
    }


def run_external(paths):
    results = []
    for path in paths:
        try:
            case = external_workbook(path)
        except (OSError, ValueError, KeyError, BadZipFile, ParseError) as error:
            results.append({"workbook": path.name, "financial": [], "source": [], "error": str(error)})
            continue
        results.append(evaluate(case, external=True))
    return summarize(results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workbook", action="append", type=Path, default=[])
    parser.add_argument("--download-public", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    downloaded, failures = [], {}
    if args.download_public:
        downloaded, failures = download_public(Path(".pytest_cache") / "finsight_public_workbooks")
    synthetic = [evaluate(make_case(index, kind))
                 for kind in ("transaction", "annual") for index in range(1, 13)]
    report = {
        "synthetic_workbooks": summarize(synthetic),
        "user_supplied_workbooks": run_external(args.workbook),
        "public_downloads": {
            "download_failures": failures,
            **run_external(downloaded),
        },
    }
    text = json.dumps(report, indent=2)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
