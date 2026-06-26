import io
import logging

import pandas as pd

from app.core.config import settings
from app.models.validation_schema import ValidationSchema

logger = logging.getLogger(__name__)


def _read_dataframe(file_bytes: bytes, extension: str, sheet_name: str | None) -> pd.DataFrame:
    buf = io.BytesIO(file_bytes)
    ext = extension.lower().lstrip(".")
    max_rows = settings.MAX_ROWS_PER_FILE

    if ext in ("xlsx", "xls"):
        return pd.read_excel(buf, sheet_name=sheet_name, nrows=max_rows)
    if ext == "csv":
        return pd.read_csv(buf, nrows=max_rows)
    if ext == "parquet":
        df = pd.read_parquet(buf)
        return df.iloc[:max_rows]
    raise ValueError(f"Unsupported file extension: {extension}")


def validate(
    file_bytes: bytes,
    extension: str,
    sheet_name: str | None,
    schema: ValidationSchema | None,
) -> dict:
    result: dict = {
        "passed": False,
        "errors": [],
        "warnings": [],
        "row_count": 0,
        "null_summary": {},
    }

    try:
        df = _read_dataframe(file_bytes, extension, sheet_name)
        result["row_count"] = len(df)

        if schema is None:
            result["warnings"].append({
                "code": "VALIDATION_SCHEMA_NOT_FOUND",
                "message": (
                    "No schema defined for this project_type + file_type."
                    " File saved without column validation."
                ),
            })
            result["passed"] = True
            return result

        col_defs: list[dict] = schema.columns
        expected = {c["name"] for c in col_defs}
        missing = sorted(expected - set(df.columns))

        if missing:
            result["errors"].append({
                "code": "VALIDATION_COLUMN_MISSING",
                "message": "Required columns are missing.",
                "details": {"missing": missing},
            })

        for col_def in col_defs:
            col = col_def["name"]
            if col not in df.columns:
                continue
            null_pct = round(float(df[col].isna().mean() * 100), 2)
            result["null_summary"][col] = null_pct
            threshold = col_def.get("null_threshold", 100.0)
            if null_pct > threshold:
                result["errors"].append({
                    "code": "VALIDATION_NULL_THRESHOLD_EXCEEDED",
                    "message": f"Column '{col}' has {null_pct}% nulls, exceeding threshold of {threshold}%.",
                    "details": {"column": col, "null_pct": null_pct, "threshold": threshold},
                })

        result["passed"] = len(result["errors"]) == 0

    except Exception:
        logger.exception("File parse error: extension=%s sheet=%s", extension, sheet_name)
        result["errors"].append({
            "code": "VALIDATION_READ_ERROR",
            "message": "The file could not be read. Ensure it is a valid, uncorrupted file.",
        })

    return result
