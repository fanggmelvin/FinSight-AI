"""Deterministic Excel fixtures with independently constructed source values."""
from dataclasses import dataclass
from datetime import date
from io import BytesIO
from random import Random

from openpyxl import Workbook
from openpyxl.utils import get_column_letter


@dataclass
class WorkbookCase:
    name: str
    content: bytes
    sheet: str
    rows: list
    cells: list
    scale: int = 1
    last_actual: int | None = None


def make_case(index, kind):
    rng = Random(index + (100 if kind == "annual" else 0))
    book = Workbook()
    readme = book.active
    readme.title = "Read me"
    readme.append(["Synthetic financial benchmark", index])
    sheet = book.create_sheet(f"FY{2020 + index} detail" if index % 2 else f"Finance_{index}")
    year = 2020 + index
    rows, cells = [], []
    scale, last_actual = 1, None
    if kind == "annual":
        units, scale = (("dollars", 1), ("thousands", 1000), ("millions", 1000000))[index % 3]
        sheet.append([f"Results in USD {units}"])
        years = list(range(year, year + 5))
        last_actual = years[-2] if index % 4 else None
        year_labels = [
            f"FY{y}{'A' if y <= last_actual else 'E'}" if last_actual is not None and index % 2 else y
            for y in years
        ]
        sheet.append(["Fiscal Year", *year_labels])
        if last_actual is not None and index % 2 == 0:
            sheet.append(["", *("Actual" if y <= last_actual else "Forecast" for y in years)])
        revenue = [rng.randrange(900, 2400) for _ in years]
        costs = [rng.randrange(450, 890) for _ in years]
        for label, amounts in (("Net revenue", revenue), ("Cost of sales", costs)):
            sheet.append([label, *amounts])
            cells.extend((f"{get_column_letter(c)}{sheet.max_row}", value)
                         for c, value in enumerate(amounts, 2))
        rows = list(zip(years, revenue, costs))
    else:
        headers = [
            ("Date", "Transaction Date", "Period")[index % 3],
            ("Revenue", "Net Sales", "Net Revenue")[index % 3],
            ("COGS", "Cost of Sales", "Cost of Goods Sold")[index % 3],
            ("Budget Revenue", "Revenue Budget", "Budgeted Revenue")[index % 3],
            "Product", "Country", "Segment",
        ]
        columns = list(range(len(headers)))
        rng.shuffle(columns)
        for n in range(index % 4):
            sheet.append([f"Preamble {n + 1}"])
        sheet.append([headers[c] for c in columns])
        for month in range(1, 13):
            if index % 2 and month % 3 == 0:
                sheet.append([None])
            for product in ("Atlas", "Nova", "Summit"):
                row = (date(year, month, 15), rng.randrange(1000, 5000) / 10,
                       rng.randrange(200, 800) / 10, rng.randrange(1100, 5300) / 10,
                       product, rng.choice(("US", "Canada")), rng.choice(("SMB", "Enterprise")))
                sheet.append([row[c] for c in columns])
                rows.append((sheet.max_row, *row))
                if len(cells) < 10:
                    cells.append((f"{get_column_letter(columns.index(1) + 1)}{sheet.max_row}", row[1]))
    output = BytesIO()
    book.save(output)
    return WorkbookCase(f"{kind}-{index:02}.xlsx", output.getvalue(), sheet.title,
                        rows, cells, scale, last_actual)
