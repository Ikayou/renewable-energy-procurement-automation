import os
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from psycopg import sql

import database
import pipeline
from api import app
from browser import BrowserTimeout, open_product, screenshot_name


def product(supplier, bulk="80.00"):
    return {
        "supplier": supplier, "manufacturer": " jinko ", "model_number": " mod-123 ",
        "currency": "EUR", "availability": "auf Lager", "vat_percent": 19,
        "product_url": "https://example.com/product",
        "scraped_at": datetime.now(timezone.utc).isoformat(),
        "price_tiers": [
            {"min_quantity": 1, "max_quantity": 9, "net_price": "100.00", "gross_price": "119.00"},
            {"min_quantity": 10, "max_quantity": None, "net_price": bulk, "gross_price": "95.20"},
        ],
    }


def test_retry_limit_and_attempt_names(monkeypatch):
    sleeps, attempts = [], []
    monkeypatch.setattr(pipeline.time, "sleep", sleeps.append)

    def scrape():
        attempts.append(screenshot_name.get())
        raise BrowserTimeout("timeout")

    run_id = uuid4()
    with pytest.raises(BrowserTimeout):
        pipeline.collect("supplier", scrape, run_id)
    assert attempts == [f"{run_id}-supplier-{i}" for i in range(1, 4)]
    assert sleeps == [2, 4]
    assert screenshot_name.get() is None


def test_http_403_is_not_retried(monkeypatch):
    class Page:
        def goto(self, *args, **kwargs):
            return type("Response", (), {"status": 403})()

    def scrape():
        open_product(Page(), "https://example.com")

    monkeypatch.setattr(pipeline.time, "sleep", lambda _: pytest.fail("Unexpected retry"))
    with pytest.raises(RuntimeError, match="HTTP 403"):
        pipeline.collect("supplier", scrape, uuid4())


@pytest.fixture
def client(monkeypatch):
    dsn = os.getenv("TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL integration tests")

    schema = f"test_{uuid4().hex}"
    monkeypatch.setenv("DATABASE_URL", dsn)
    monkeypatch.setenv("SCRAPE_API_TOKEN", "test-token")
    original_connect = database.connect
    with original_connect() as db:
        db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))

    def connect():
        db = original_connect()
        db.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
        db.commit()
        return db

    monkeypatch.setattr(database, "connect", connect)
    monkeypatch.setattr(pipeline, "connect", connect)
    try:
        with TestClient(app) as client:
            yield client
    finally:
        with original_connect() as db:
            db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def test_api_keeps_price_history_and_last_known_offer(client, monkeypatch):
    headers = {"Authorization": "Bearer test-token"}
    params = {"model_number": "mod-123", "quantity": 10}
    assert client.post("/api/scrape").status_code == 401
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/api/runs/latest").json() is None

    with database.connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(4405401)")
        assert client.post("/api/scrape", headers=headers).status_code == 409

    monkeypatch.setattr(pipeline, "SCRAPERS", {
        "a": ("A", lambda: product("A")),
        "b": ("B", lambda: product("B", "70.00")),
    })
    response = client.post("/api/scrape", headers=headers)
    assert response.status_code == 200
    assert response.json()["status"] == "success"
    assert response.json()["saved"] == 2

    def blocked():
        raise RuntimeError("HTTP 403")

    monkeypatch.setattr(pipeline, "SCRAPERS", {
        "a": ("A", lambda: product("A", "60.00")),
        "b": ("B", blocked),
    })
    response = client.post("/api/scrape", headers=headers)
    assert response.json()["status"] == "partial"
    assert response.json()["saved"] == 1
    comparison = client.get("/api/comparison", params=params).json()
    assert [(row["supplier"], row["total_net"]) for row in comparison] == [
        ("A", "600.00"), ("B", "700.00")
    ]
    history = client.get("/api/history", params=params).json()
    assert [row["net_price"] for row in history] == ["60.00", "70.00", "80.00"]
    assert client.get("/api/runs/latest").json()["failures"] == [
        {"supplier": "B", "error": "HTTP 403"}
    ]
    assert client.get("/api/comparison", params=dict(params, quantity=0)).status_code == 422
