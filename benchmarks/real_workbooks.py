"""Public workbook downloads and an independent oracle for saved Excel numbers."""
from io import BytesIO
from math import isfinite
from pathlib import Path, PurePosixPath
import posixpath
from urllib.request import Request, urlopen
from xml.etree import ElementTree
from zipfile import ZipFile, is_zipfile

from openpyxl.styles.numbers import BUILTIN_FORMATS, is_date_format

from benchmarks.corpus import WorkbookCase


PUBLIC_WORKBOOKS = {
    "Microsoft-Financial-Sample.xlsx": "https://go.microsoft.com/fwlink/?LinkID=521962",
    "ExcelBack-Budget-Variance.xlsx": "https://excelback.com/downloads/datasets/fpa-monthly-budget-variance-pack.xlsx",
    "ExcelTool-Inventory.xlsx": "https://www.exceltool.io/fixtures/inventory.xlsx",
    "ExcelTool-Monthly-Sales.xlsx": "https://www.exceltool.io/fixtures/monthly-sales-by-region.xlsx",
    "ExcelTool-Sample-Budget.xlsx": "https://www.exceltool.io/fixtures/sample-budget.xlsx",
    "ExcelTool-Merged-Formats.xlsx": "https://www.exceltool.io/fixtures/merged-formats.xlsx",
    "PowerQuery-Financials-Template.xlsx": "https://raw.githubusercontent.com/varmatf/powerquery-financials-template/main/Financials%20Template.xlsx",
}
MAX_DOWNLOAD = 20 * 1024 * 1024
MAIN_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def download_public(directory):
    directory.mkdir(parents=True, exist_ok=True)
    failures = {}
    downloaded = []
    for name, url in PUBLIC_WORKBOOKS.items():
        try:
            request = Request(url, headers={"User-Agent": "FinSight workbook benchmark"})
            with urlopen(request, timeout=10) as response:
                payload = response.read(MAX_DOWNLOAD + 1)
            if len(payload) > MAX_DOWNLOAD or not is_zipfile(BytesIO(payload)):
                raise ValueError("download is too large or not an Excel ZIP container")
            path = directory / name
            path.write_bytes(payload)
            downloaded.append(path)
        except (OSError, ValueError) as error:
            failures[name] = str(error)
    return downloaded, failures


def numeric_cells(payload):
    """Read stored numbers from OOXML, independently of FinSight's value reader."""
    with ZipFile(BytesIO(payload)) as archive:
        if sum(item.file_size for item in archive.infolist()) > 100 * 1024 * 1024:
            raise ValueError("Workbook expands beyond the benchmark size limit")

        def xml(name):
            return ElementTree.fromstring(archive.read(name))

        formats = dict(BUILTIN_FORMATS)
        styles = []
        if "xl/styles.xml" in archive.namelist():
            root = xml("xl/styles.xml")
            formats.update({int(item.get("numFmtId")): item.get("formatCode")
                            for item in root.findall(f".//{MAIN_NS}numFmt")})
            styles = [formats.get(int(item.get("numFmtId", 0)), "")
                      for item in root.findall(f"./{MAIN_NS}cellXfs/{MAIN_NS}xf")]
        relationships = {
            item.get("Id"): item.get("Target")
            for item in xml("xl/_rels/workbook.xml.rels")
            if item.get("TargetMode") != "External"
        }
        for sheet in xml("xl/workbook.xml").findall(f".//{MAIN_NS}sheet"):
            target = relationships[sheet.get(f"{REL_NS}id")]
            path = posixpath.normpath(target.lstrip("/") if target.startswith("/") else "xl/" + target)
            if not path.startswith("xl/") or ".." in PurePosixPath(path).parts:
                raise ValueError("Unsupported worksheet relationship")
            for cell in xml(path).iter(f"{MAIN_NS}c"):
                style = int(cell.get("s", 0))
                value = cell.findtext(f"{MAIN_NS}v")
                if value is None or cell.get("t", "n") != "n":
                    continue
                if style < len(styles) and is_date_format(styles[style]):
                    continue
                number = float(value)
                if isfinite(number):
                    yield sheet.get("name"), cell.get("r"), number


def external_workbook(path, count=20):
    payload = Path(path).read_bytes()
    values = list(numeric_cells(payload))
    if not values:
        raise ValueError("No eligible numeric cells")
    size = min(count, len(values))
    cells = [values[i * len(values) // size] for i in range(size)]
    return WorkbookCase(Path(path).name, payload, cells[0][0], [], cells)
