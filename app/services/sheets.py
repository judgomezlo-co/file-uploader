import io
from typing import NamedTuple

import openpyxl
from rapidfuzz import fuzz, process

from app.core.exceptions import SheetNotFoundError

FUZZY_THRESHOLD = 85.0


class SheetResolution(NamedTuple):
    sheet_name_used: str
    fuzzy_matched: bool
    fuzzy_score: float | None


def get_sheet_names(file_bytes: bytes) -> list[str]:
    wb = openpyxl.load_workbook(
        filename=io.BytesIO(file_bytes), read_only=True, data_only=True
    )
    names = wb.sheetnames
    wb.close()
    return names


def resolve_sheet(file_bytes: bytes, sheet_name: str | None) -> SheetResolution:
    sheet_names = get_sheet_names(file_bytes)

    if not sheet_name:
        return SheetResolution(sheet_name_used=sheet_names[0], fuzzy_matched=False, fuzzy_score=None)  # noqa: E501

    if sheet_name in sheet_names:
        return SheetResolution(sheet_name_used=sheet_name, fuzzy_matched=False, fuzzy_score=None)  # noqa: E501

    match = process.extractOne(sheet_name, sheet_names, scorer=fuzz.ratio)

    if match and match[1] >= FUZZY_THRESHOLD:
        return SheetResolution(
            sheet_name_used=match[0],
            fuzzy_matched=True,
            fuzzy_score=round(match[1], 2),
        )

    raise SheetNotFoundError(requested=sheet_name, available=sheet_names)
