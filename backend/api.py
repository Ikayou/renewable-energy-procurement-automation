import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from secrets import compare_digest
from typing import Annotated

import psycopg
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse

import database
from catalog import load_catalog
from comparison import compare_suppliers, get_price_tier
from insights import SIGNAL_DAYS, price_signal
from pipeline import run_scrape
from report import UNAVAILABLE

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger(__name__)
Quantity = Annotated[int, Query(ge=1)]
Model = Annotated[str, Query(min_length=1, max_length=100)]


@asynccontextmanager
async def lifespan(app):
    database.initialize()
    yield


app = FastAPI(title="Solar Procurement", lifespan=lifespan)


@app.exception_handler(psycopg.Error)
async def database_error(request: Request, error: psycopg.Error):
    logger.error("Database operation failed: %s", type(error).__name__)
    return JSONResponse(status_code=503, content={"detail": "Database unavailable"})


@app.get("/health")
def health():
    with database.connect() as db:
        db.execute("SELECT 1")
    return {"status": "ok"}


def eligible_products(products, quantity):
    for product in products:
        try:
            get_price_tier(product, quantity)
        except ValueError:
            continue
        yield product


@app.get("/api/catalog")
def catalog():
    configuration = load_catalog()
    return {
        "report_quantity": configuration.report_quantity,
        "products": [
            {"model_number": product.model_number, "name": product.name}
            for product in configuration.products
        ],
    }


@app.get("/api/comparison")
def comparison(model_number: Model, quantity: Quantity = 100):
    model = model_number.strip().upper()
    products = {
        (product["supplier"], product["currency"]): product
        for product in eligible_products(database.latest_products(model), quantity)
    }
    rows = compare_suppliers(products.values(), model, quantity)
    for row in rows:
        product = products[row["supplier"], row["currency"]]
        row.update(observed_at=product["scraped_at"], vat_percent=product["vat_percent"])
    return rows


@app.get("/api/history")
def history(
    model_number: Model, quantity: Quantity = 100,
    days: Annotated[int, Query(ge=1, le=365)] = 30,
):
    since = datetime.now(timezone.utc) - timedelta(days=days)
    products = database.historical_products(model_number.strip().upper(), since)
    return [
        {
            "supplier": product["supplier"], "observed_at": product["scraped_at"],
            "currency": product["currency"], "vat_percent": product["vat_percent"],
            **get_price_tier(product, quantity),
        }
        for product in eligible_products(products, quantity)
    ]


@app.get("/api/price-signal")
def signal(model_number: Model, quantity: Quantity = 100):
    """Vergleicht den günstigsten verfügbaren Stückpreis mit dem 30-Tage-Tief."""
    model = model_number.strip().upper()
    now = datetime.now(timezone.utc)
    current = [
        product for product in database.latest_products(model)
        if product["availability_status"] not in UNAVAILABLE
    ]
    history = database.historical_products(model, now - timedelta(days=SIGNAL_DAYS))
    return price_signal(current, history, quantity, now)


@app.get("/api/runs/latest")
def latest_run():
    return database.latest_run()


@app.post("/api/scrape")
def scrape(authorization: Annotated[str | None, Header()] = None):
    token = os.getenv("SCRAPE_API_TOKEN")
    if not token:
        raise HTTPException(503, "Scrape endpoint is unavailable")
    if not compare_digest((authorization or "").encode(), f"Bearer {token}".encode()):
        raise HTTPException(401, "Invalid bearer token", headers={"WWW-Authenticate": "Bearer"})
    result = run_scrape()
    if result is None:
        raise HTTPException(409, "A scrape is already running")
    return result
