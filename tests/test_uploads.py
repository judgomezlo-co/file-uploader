import io

import pandas as pd
import pytest
from httpx import AsyncClient

from app.models.user import User


def _make_csv(columns: list[str] | None = None) -> bytes:
    columns = columns or ["col_1", "col_2"]
    df = pd.DataFrame({c: ["value"] for c in columns})
    return df.to_csv(index=False).encode()


async def test_upload_csv_no_schema(client: AsyncClient, auth_headers: dict):
    csv_bytes = _make_csv()
    response = await client.post(
        "/api/v1/uploads",
        headers=auth_headers,
        files={"file": ("test.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={"project_type": "project_x", "file_type": "report"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["status"] == "VALIDATED"
    assert body["data"]["validation_result"]["passed"] is True
    assert body["data"]["sheet_info"] is None


async def test_upload_requires_auth(client: AsyncClient):
    csv_bytes = _make_csv()
    response = await client.post(
        "/api/v1/uploads",
        files={"file": ("test.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={"project_type": "project_x", "file_type": "report"},
    )
    assert response.status_code == 401


async def test_list_uploads(client: AsyncClient, auth_headers: dict):
    response = await client.get("/api/v1/uploads", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert "pagination" in body
    assert isinstance(body["data"], list)


async def test_health(client: AsyncClient):
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
