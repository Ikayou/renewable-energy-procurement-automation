import logging
import time
from datetime import datetime, timezone
from functools import partial
from uuid import uuid4

from browser import BrowserTimeout, RetryableScrapeError, screenshot_name
from catalog import SUPPLIERS, load_catalog
from database import connect, latest_products_for_models, save_run
from normalizer import normalize_product
from report import daily_report

logger = logging.getLogger(__name__)


def collect(slug, scrape, run_id):
    for attempt in range(1, 4):
        context = screenshot_name.set(f"{run_id}-{slug}-{attempt}")
        try:
            product = normalize_product(scrape())
            logger.info("run=%s supplier=%s attempt=%s collected", run_id, slug, attempt)
            return product
        except (BrowserTimeout, RetryableScrapeError):
            if attempt == 3:
                raise
            logger.warning("run=%s supplier=%s attempt=%s retrying", run_id, slug, attempt)
        finally:
            screenshot_name.reset(context)
        time.sleep(2 ** attempt)


def run_scrape():
    run_id = uuid4()
    products, failures = [], []
    with connect() as db:
        with db.transaction():
            locked = db.execute(
                "SELECT pg_try_advisory_xact_lock(4405401) AS acquired"
            ).fetchone()["acquired"]
            if not locked:
                return None

            catalog = load_catalog()
            for item in catalog.products:
                for offer in item.offers:
                    supplier, _, scrape = SUPPLIERS[offer.supplier]
                    slug = f"{offer.supplier}-{len(products) + len(failures) + 1}"
                    try:
                        product = collect(slug, partial(scrape, offer.url), run_id)
                        if product["model_number"] != item.model_number:
                            raise ValueError(f"Unexpected model: {product['model_number']}")
                        if product["supplier"] != supplier:
                            raise ValueError(f"Unexpected supplier: {product['supplier']}")
                        products.append(product)
                    except Exception as error:
                        logger.error("run=%s supplier=%s model=%s failed: %s",
                                     run_id, supplier, item.model_number, error)
                        failures.append({
                            "supplier": supplier, "model_number": item.model_number,
                            "error": str(error)[:300],
                        })

            previous = latest_products_for_models(db, [item.model_number for item in catalog.products])
            report = daily_report(catalog, products, previous)

            status = "success"
            if failures:
                status = "partial" if products else "failed"
            save_run(db, run_id, status, products, failures)

    logger.info("run=%s status=%s saved=%s", run_id, status, len(products))
    return {
        "run_id": run_id, "status": status, "saved": len(products), "failures": failures,
        "observed_at": datetime.now(timezone.utc), "report": report
    }
