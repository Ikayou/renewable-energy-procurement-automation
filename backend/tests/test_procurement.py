import os
from decimal import Decimal
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from psycopg import sql

import database
import pipeline
from catalog import Catalog
from comparison import compare_suppliers
from delivery import delivery_date, delivery_range
from insights import price_signal
from report import daily_report
from shipping import shipping_cost
from scrapers.sauerlaender import parse_quantity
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

    supplier_a = "Sauerländer Solarmarkt"
    supplier_b = "mg-solar-shop"
    catalog = Catalog.model_validate({
        "report_quantity": 10,
        "products": [{
            "model_number": "MOD-123", "name": "Module",
            "offers": [
                {"supplier": "sauerlaender", "url": "https://sauerlaender-solarmarkt.de/product"},
                {"supplier": "mg_solar", "url": "https://www.mg-solar-shop.de/product"},
            ],
        }],
    })
    monkeypatch.setattr(pipeline, "load_catalog", lambda: catalog)
    monkeypatch.setitem(pipeline.SUPPLIERS, "sauerlaender",
                        (supplier_a, "sauerlaender-solarmarkt.de", lambda url, **_: product(supplier_a)))
    monkeypatch.setitem(pipeline.SUPPLIERS, "mg_solar",
                        (supplier_b, "www.mg-solar-shop.de", lambda url, **_: product(supplier_b, "70.00")))
    response = client.post("/api/scrape", headers=headers)
    assert response.status_code == 200
    assert response.json()["status"] == "success"
    assert response.json()["saved"] == 2

    assert response.json()["report"]["cheapest_products"][0]["supplier"] == supplier_b
    assert response.json()["report"]["price_changes"] == []

    def blocked(url, **_):
        raise RuntimeError("HTTP 403")

    monkeypatch.setitem(pipeline.SUPPLIERS, "sauerlaender",
                        (supplier_a, "sauerlaender-solarmarkt.de", lambda url, **_: product(supplier_a, "60.00")))
    monkeypatch.setitem(pipeline.SUPPLIERS, "mg_solar",
                        (supplier_b, "www.mg-solar-shop.de", blocked))
    response = client.post("/api/scrape", headers=headers)
    assert response.json()["status"] == "partial"
    assert response.json()["saved"] == 1
    report = response.json()["report"]
    assert report["cheapest_products"][0]["supplier"] == supplier_a
    assert report["price_changes"][0]["previous_net"] == "80.00"
    assert report["price_changes"][0]["current_net"] == "60.00"
    comparison = client.get("/api/comparison", params=params).json()
    assert [(row["supplier"], row["total_net"]) for row in comparison] == [
        (supplier_a, "600.00"), (supplier_b, "700.00")
    ]
    history = client.get("/api/history", params=params).json()
    assert [row["net_price"] for row in history] == ["60.00", "70.00", "80.00"]
    assert client.get("/api/runs/latest").json()["failures"] == [
        {"supplier": supplier_b, "model_number": "MOD-123", "error": "HTTP 403"}
    ]
    assert client.get("/api/comparison", params=dict(params, quantity=0)).status_code == 422
    # Testprodukte haben kein Gewicht: Versand unbekannt, Rangfolge nach Warenwert.
    assert comparison[0]["shipping_note"] == "Artikelgewicht unbekannt"
    signal = client.get("/api/price-signal", params=params).json()
    assert signal == {"status": "INSUFFICIENT_HISTORY", "days": 30, "current_unit_net": "60.00"}


@pytest.mark.parametrize(("label", "expected"), [
    ("bis 22 Stück", (1, 22)),
    ("23-35 Stück", (23, 35)),
    ("23 – 35 Stück", (23, 35)),
    ("ab 36 Stück", (36, None)),
])
def test_sauerlaender_quantity_ranges(label, expected):
    assert parse_quantity(label) == expected


def test_daily_report_compares_current_offers_only_and_respects_minimums():
    catalog = pipeline.load_catalog()
    first, second, third = catalog.products[:3]
    catalog.report_quantity = 10

    def offer(item, supplier, amount, **details):
        return {
            **product(supplier, amount), "model_number": item.model_number,
            "availability_status": "IN_STOCK", **details,
        }

    current = [
        offer(first, "A", "70.00"),
        offer(first, "B", "10.00", minimum_order_quantity=12),
        offer(second, "A", "70.00"),
        offer(second, "B", "5.00", availability_status="UNAVAILABLE"),
    ]
    previous = [
        offer(first, "A", "60.00"),
        offer(second, "A", "70.0"),
        offer(third, "A", "1.00"),
    ]
    report = daily_report(catalog, current, previous)
    assert [row["model_number"] for row in report["cheapest_products"]] == [
        first.model_number, second.model_number,
    ]
    assert [row["supplier"] for row in report["best_by_product"]] == ["A", "A"]
    assert report["models_without_offer"] == [third.model_number]
    assert len(report["price_changes"]) == 1
    assert report["price_changes"][0]["current_net"] == "70.00"


def module(supplier, net, **details):
    return {
        **product(supplier, net), "model_number": "MOD-123", "category": "Solarmodul",
        "availability_status": "IN_STOCK", "weight_kg": "22", **details,
    }


@pytest.mark.parametrize(("quantity", "gross"), [
    # 22 kg -> 9 € + Klasse K 100 € + Modulzuschlag 60 €
    (1, "169.00"),
    # 6 Module = 132 kg -> 39 € + 100 € + 60 €
    (6, "199.00"),
    # 10 Module = 220 kg -> 59 € + 100 € + 40 €
    (10, "199.00"),
    # 36 Module = 792 kg -> 79 € + 100 €, kein Modulzuschlag
    (36, "179.00"),
])
def test_sauerlaender_shipping_follows_published_table(quantity, gross):
    offer = module("Sauerländer Solarmarkt", "80.00", shipping_class="K")
    cost = shipping_cost(offer, quantity)
    assert cost["gross"] == gross
    assert cost["net"] == str((Decimal(gross) / Decimal("1.19")).quantize(Decimal("0.01")))


@pytest.mark.parametrize(("quantity", "gross"), [
    (1, "79.00"),     # Spedition: mindestens Stufe bis 100 kg
    (36, "225.00"),   # 792 kg
    (114, None),      # 2.508 kg: nur auf Anfrage
])
def test_mg_solar_shipping_uses_freight_minimum_and_limit(quantity, gross):
    offer = module("mg-solar-shop", "80.00", shipping_method="Spedition")
    assert shipping_cost(offer, quantity)["gross"] == gross


def test_dini_shipping_uses_postcode_check():
    checked = module("DINI ENERGY", "80.00", weight_kg=None, shipping_check={
        "postcode": "10115", "quantity": 36, "deliverable": True,
        "method": "Standardversand", "gross": "0.00",
    })
    assert shipping_cost(checked, 36)["gross"] == "0.00"
    unchecked = module("DINI ENERGY", "80.00", weight_kg=None)
    assert shipping_cost(unchecked, 36)["gross"] == "0.00"
    blocked = dict(checked, shipping_check={**checked["shipping_check"], "deliverable": False})
    assert shipping_cost(blocked, 36)["net"] is None


def test_comparison_ranks_by_total_including_shipping():
    cheap_but_costly_freight = module("Sauerländer Solarmarkt", "70.00", shipping_class="P")
    free_freight = module("DINI ENERGY", "72.00", weight_kg=None, shipping_check={
        "postcode": "10115", "quantity": 10, "deliverable": True,
        "method": "Standardversand", "gross": "0.00",
    })
    unknown = module("mg-solar-shop", "10.00", weight_kg=None)
    offers = compare_suppliers(
        [cheap_but_costly_freight, unknown, free_freight], "MOD-123", 10
    )
    assert [offer["supplier"] for offer in offers] == [
        "DINI ENERGY", "Sauerländer Solarmarkt", "mg-solar-shop",
    ]
    assert offers[0]["landed_total_net"] == "720.00"
    assert offers[0]["landed_unit_price_net"] == "72.00"
    assert offers[2]["landed_total_net"] is None


def test_delivery_parsing():
    assert delivery_range("Auf Lager, Lieferzeit: 5-7 Werktage (Ausland abweichend)") == {
        "min_days": 5, "max_days": 7, "unit": "Werktage",
        "text": "Auf Lager, Lieferzeit: 5-7 Werktage (Ausland abweichend)",
    }
    assert delivery_range("Sofort lieferbar, bei uns lagernd") is None
    estimate = delivery_date(
        "Echtzeitüberweisung: voraussichtliche Lieferung am Freitag, 18. Dezember", date(2026, 12, 13)
    )
    assert (estimate["min_days"], estimate["expected_date"]) == (5, "2026-12-18")
    next_year = delivery_date("voraussichtliche Lieferung am Montag, 4. Januar", date(2026, 12, 30))
    assert next_year["expected_date"] == "2027-01-04"


def test_price_signal_compares_with_thirty_day_low():
    now = datetime(2026, 12, 13, tzinfo=timezone.utc)

    def seen(net, days_ago):
        return dict(module("A", net), scraped_at=(now - timedelta(days=days_ago)).isoformat())

    history = [seen("70.00", 20), seen("75.00", 10), seen("60.00", 40)]
    assert price_signal([seen("69.00", 0)], history, 10, now)["status"] == "AT_LOW"
    near = price_signal([seen("71.00", 0)], history, 10, now)
    assert (near["status"], near["low_unit_net"], near["percent_above_low"]) == ("NEAR_LOW", "70.00", "1.4")
    assert price_signal([seen("80.00", 0)], history, 10, now)["status"] == "ABOVE_LOW"
    assert price_signal([seen("80.00", 0)], [seen("70.00", 3)], 10, now)["status"] == "INSUFFICIENT_HISTORY"
    assert price_signal([], history, 10, now)["status"] == "NO_OFFER"


def test_daily_report_alerts_on_landed_unit_price():
    catalog = Catalog.model_validate({
        "report_quantity": 10,
        "products": [{
            "model_number": "MOD-123", "name": "Module", "alert_unit_price_net": "75",
            "offers": [{"supplier": "dini_energy", "url": "https://dinienergy.com/product"}],
        }],
    })
    offer = module("DINI ENERGY", "72.00", weight_kg=None, shipping_check={
        "postcode": "10115", "quantity": 10, "deliverable": True,
        "method": "Standardversand", "gross": "0.00",
    })
    report = daily_report(catalog, [offer], [], [], datetime.now(timezone.utc))
    assert report["price_alerts"] == [{
        "name": "Module", "model_number": "MOD-123", "supplier": "DINI ENERGY",
        "landed_unit_price_net": "72.00", "alert_unit_price_net": "75",
        "product_url": "https://example.com/product",
    }]
    assert report["price_signals"][0]["status"] == "INSUFFICIENT_HISTORY"
    catalog.products[0].alert_unit_price_net = Decimal("71")
    assert daily_report(catalog, [offer], [])["price_alerts"] == []
