import io

import pandas as pd
import pytest

from app.services.sheets import FUZZY_THRESHOLD, resolve_sheet
from app.services.validation import validate
from app.core.exceptions import SheetNotFoundError


def _make_xlsx(sheet_name: str = "Sheet1", columns: list[str] | None = None) -> bytes:
    columns = columns or ["col_1", "col_2"]
    df = pd.DataFrame({c: ["value"] for c in columns})
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=sheet_name, index=False)
    return buf.getvalue()


def _make_csv(columns: list[str] | None = None) -> bytes:
    columns = columns or ["col_1", "col_2"]
    df = pd.DataFrame({c: ["value"] for c in columns})
    return df.to_csv(index=False).encode()


# --- Sheet resolution ---

def test_resolve_sheet_no_name_takes_first():
    xlsx = _make_xlsx(sheet_name="reporteCredito")
    resolution = resolve_sheet(xlsx, None)
    assert resolution.sheet_name_used == "reporteCredito"
    assert resolution.fuzzy_matched is False


def test_resolve_sheet_exact_match():
    xlsx = _make_xlsx(sheet_name="reporteCredito")
    resolution = resolve_sheet(xlsx, "reporteCredito")
    assert resolution.sheet_name_used == "reporteCredito"
    assert resolution.fuzzy_matched is False


def test_resolve_sheet_fuzzy_match():
    xlsx = _make_xlsx(sheet_name="reporteCredito")
    resolution = resolve_sheet(xlsx, "eportecredito")
    assert resolution.sheet_name_used == "reporteCredito"
    assert resolution.fuzzy_matched is True
    assert resolution.fuzzy_score is not None


def test_resolve_sheet_not_found_raises():
    xlsx = _make_xlsx(sheet_name="reporteCredito")
    with pytest.raises(SheetNotFoundError):
        resolve_sheet(xlsx, "completelydifferent123")


# --- File validation ---

class _FakeSchema:
    columns = [
        {"name": "col_1", "dtype": "string", "nullable": True, "null_threshold": 100.0},
        {"name": "col_2", "dtype": "string", "nullable": True, "null_threshold": 100.0},
    ]


def test_validate_csv_passes():
    csv = _make_csv(["col_1", "col_2"])
    result = validate(csv, "csv", None, _FakeSchema())
    assert result["passed"] is True
    assert result["errors"] == []


def test_validate_csv_missing_column():
    csv = _make_csv(["col_1"])
    result = validate(csv, "csv", None, _FakeSchema())
    assert result["passed"] is False
    error_codes = [e["code"] for e in result["errors"]]
    assert "VALIDATION_COLUMN_MISSING" in error_codes


def test_validate_no_schema_passes_with_warning():
    csv = _make_csv()
    result = validate(csv, "csv", None, None)
    assert result["passed"] is True
    warning_codes = [w["code"] for w in result["warnings"]]
    assert "VALIDATION_SCHEMA_NOT_FOUND" in warning_codes


def test_validate_null_threshold_exceeded():
    df = pd.DataFrame({"col_1": [None, None, None], "col_2": ["v", "v", "v"]})
    csv = df.to_csv(index=False).encode()

    class StrictSchema:
        columns = [
            {"name": "col_1", "dtype": "string", "nullable": False, "null_threshold": 0.0},
            {"name": "col_2", "dtype": "string", "nullable": True, "null_threshold": 100.0},
        ]

    result = validate(csv, "csv", None, StrictSchema())
    assert result["passed"] is False
    error_codes = [e["code"] for e in result["errors"]]
    assert "VALIDATION_NULL_THRESHOLD_EXCEEDED" in error_codes
