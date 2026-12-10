import logging
import time
from uuid import uuid4

from browser import BrowserTimeout, RetryableScrapeError, screenshot_name
from database import connect, save_run
from normalizer import normalize_product
from scrapers.mg_solar import scrape as scrape_mg_solar
from scrapers.sauerlaender import scrape as scrape_sauerlaender

logger = logging.getLogger(__name__)
SCRAPERS = {
    "sauerlaender": ("Sauerländer Solarmarkt", scrape_sauerlaender),
    "mg_solar": ("mg-solar-shop", scrape_mg_solar),
}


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

            for slug, (supplier, scrape) in SCRAPERS.items():
                try:
                    products.append(collect(slug, scrape, run_id))
                except Exception as error:
                    logger.error("run=%s supplier=%s failed: %s", run_id, slug, error)
                    failures.append({"supplier": supplier, "error": str(error)[:300]})

            status = "success"
            if failures:
                status = "partial" if products else "failed"
            save_run(db, run_id, status, products, failures)

    logger.info("run=%s status=%s saved=%s", run_id, status, len(products))
    return {
        "run_id": run_id, "status": status, "saved": len(products), "failures": failures
    }
