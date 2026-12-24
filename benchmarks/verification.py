"""Score FinSight outputs against golden financial values and Excel source cells."""
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
from math import isclose
from numbers import Real
import re

from finsight.ai_engine import analyze_financial_data
from finsight.annual_analytics import annual_state
from finsight.data_validator import validate_financial_data
from finsight.finance_engine import calculate_metrics, calculate_monthly_performance
from finsight.financial_outlook import monthly_outlook
from finsight.investigation_engine import investigate
from finsight.statement_normalization import normalize_annual
from finsight.upload_ui import read_upload
from finsight.workbook_chat import answer


@dataclass
class Check:
    name: str
    actual: object
    expected: object
    tolerance: float = 1e-6

    @property
    def passed(self):
        if isinstance(self.expected, Real) and not isinstance(self.expected, bool):
            return isinstance(self.actual, Real) and isclose(
                self.actual, self.expected, rel_tol=0, abs_tol=self.tolerance
            )
        return self.actual == self.expected


def open_case(case):
    return read_upload(case.name, case.content, sha256(case.content).hexdigest())


def check_cells(upload, sheet, cells):
    results = []
    for address, expected in cells:
        reply = answer(upload["bytes"], f"Read cell {address}", sheet)
        line = next((line for line in reply.text.splitlines() if line.startswith(address + ": ")), "")
        try:
            value = float(line.split(": ", 1)[1].replace(",", ""))
        except (IndexError, ValueError):
            value = None
        results.extend((Check(f"{sheet}!{address} value", value, expected),
                        Check(f"{sheet}!{address} citation", (reply.sheet, reply.reference), (sheet, address))))
    return results


def check_financials(case, upload):
    candidate = upload["candidates"][case.sheet]
    checks = [Check("auto-selected sheet", upload["selected"], case.sheet)]
    if candidate.kind == "annual":
        annual = normalize_annual(candidate, candidate.units, candidate.last_actual)
        state = annual_state(annual, case.name, case.sheet, upload["id"])
        expected_years = [year for year, _, _ in case.rows
                          if case.last_actual is None or year <= case.last_actual]
        checks.append(Check("actual-only or unclassified dashboard years",
                            state["validated_data"]["Fiscal year"].tolist(), expected_years))
        indexed = annual.set_index("Fiscal year")
        for year, revenue, cogs in case.rows:
            actual = indexed.loc[year]
            expected_type = "Unclassified" if case.last_actual is None else "Actual" if year <= case.last_actual else "Forecast"
            expect = {"Revenue": revenue * case.scale, "COGS": cogs * case.scale,
                      "Gross profit": (revenue - cogs) * case.scale,
                      "Gross margin": (revenue - cogs) / revenue, "Period type": expected_type}
            checks.extend(Check(f"FY{year} {field}", actual[field], expected) for field, expected in expect.items())
        return checks

    frame = candidate.frame
    validation = validate_financial_data(frame, source_rows=frame.attrs["excel_rows"],
                                         excel_epoch=frame.attrs.get("excel_epoch"))
    if not validation["valid"]:
        raise ValueError(validation["errors"])
    data = validation["data"]
    checks.append(Check("original transaction row addresses", data["source_row"].tolist(),
                        [row[0] for row in case.rows]))
    metrics = calculate_metrics(data)
    revenue, cogs, budget = (sum(row[column] for row in case.rows) for column in (2, 3, 4))
    expected = {"revenue": revenue, "cogs": cogs, "gross_profit": revenue - cogs,
                "gross_margin": (revenue - cogs) / revenue,
                "budget_variance": revenue - budget, "budget_variance_pct": (revenue - budget) / budget}
    checks.extend(Check(field, metrics[field], value) for field, value in expected.items())
    monthly = calculate_monthly_performance(data)
    monthly_revenues = {month: sum(row[2] for row in case.rows if row[1].month == month)
                        for month in range(1, 13)}
    observed_months = {record.month.month: record.revenue for record in monthly.itertuples()}
    for month, expected_revenue in monthly_revenues.items():
        checks.append(Check(f"month {month} revenue", observed_months.get(month), expected_revenue))
    year = case.rows[0][1].year
    investigation = investigate(data, f"{year}-11", f"{year}-12")
    delta = monthly_revenues[12] - monthly_revenues[11]
    checks.extend(Check(f"{dimension} reconciled revenue change", details["net_change"], delta)
                  for dimension, details in investigation["dimensions"].items())
    outlook = monthly_outlook(data, "Predict next year's revenue at 10% growth")
    expected_outlook = sum(Decimal(str(row[2])) for row in case.rows) * Decimal("1.10")
    reported_outlook = re.search(r"\*\*User assumption.*?Revenue ([\d,.]+)", outlook)
    checks.append(Check("outlook at 10% growth", reported_outlook[1] if reported_outlook else None,
                        f"{expected_outlook.quantize(Decimal('.01'), rounding=ROUND_HALF_UP):,.2f}"))
    report = analyze_financial_data("Prepare an executive financial performance report", data,
                                    case.name, case.sheet, enabled=False)
    checks.append(Check("report contains benchmarked revenue", f"{revenue:,.2f}" in report["answer"], True))
    checks.append(Check("report citations verify", report["verification"]["passed"], True))
    return checks


def check_reference_models(upload, saved_cells):
    """Financial checks for the two known source models using their original cells."""
    candidates = upload["candidates"]
    annual = candidates.get("IncStat")
    if annual and annual.kind == "annual" and annual.header_row == 5 and annual.units == "USD millions":
        frame = normalize_annual(annual, annual.units, annual.last_actual).set_index("Fiscal year")
        cells = {address: value for sheet, address, value in saved_cells if sheet == "IncStat"}
        fields = {"Revenue": (7, 1000000), "COGS": (10, 1000000), "Gross profit": (11, 1000000),
                  "Gross margin": (12, 1)}
        years = {int(value): address[:-1] for address, value in cells.items()
                 if address.endswith("5") and address[:-1].isalpha() and 1900 <= value <= 2099}
        checks = [Check("Home Depot annual year coverage", sorted(frame.index), sorted(years))]
        for year, column in years.items():
            for field, (row, scale) in fields.items():
                expected = cells.get(f"{column}{row}")
                actual = frame.at[year, field] if year in frame.index else None
                # Raw monetary inputs and stored margins are calculated separately in Excel.
                if expected is None:
                    raise ValueError(f"Missing benchmark source cell IncStat!{column}{row}")
                checks.append(Check(f"Home Depot FY{year} {field}", actual, expected * scale,
                                    tolerance=0.005 if scale > 1 else 1e-6))
        return checks

    transactions = candidates.get("Raw_Data")
    if transactions and transactions.kind == "transaction":
        original = transactions.frame
        if list(original.columns[9:14]) != ["Sales", "COGS", "Profit", "Date", "Month Number"]:
            return []
        cells = {address: Decimal(str(value)) for sheet, address, value in saved_cells if sheet == "Raw_Data"}
        revenue_rows = [int(address[1:]) for address in cells if address.startswith("J")
                        and address[1:].isdigit() and int(address[1:]) > 1]
        expected_revenue = sum(cells[f"J{n}"] for n in revenue_rows)
        expected_cogs = sum(cells[f"K{n}"] for n in revenue_rows)
        validation = validate_financial_data(original, source_rows=original.attrs["excel_rows"],
                                             excel_epoch=original.attrs.get("excel_epoch"))
        if not validation["valid"]:
            raise ValueError(validation["errors"])
        data = validation["data"]
        metrics = calculate_metrics(data)
        checks = [Check("FP&A original revenue row count", len(data), len(revenue_rows))]
        profit = expected_revenue - expected_cogs
        expected = {"revenue": expected_revenue, "cogs": expected_cogs,
                    "gross_profit": profit, "gross_margin": profit / expected_revenue}
        checks.extend(Check(f"FP&A {field}", metrics[field], float(value)) for field, value in expected.items())
        source_months = {month: sum(cells[f"J{n}"] for n in revenue_rows if cells[f"N{n}"] == month)
                         for month in range(1, 13)}
        grouped = data.groupby(data["date"].dt.month)["revenue"].sum()
        checks.extend(Check(f"FP&A calendar month {month} revenue across years", grouped.get(month), float(value))
                      for month, value in source_months.items())
        return checks
    return []
