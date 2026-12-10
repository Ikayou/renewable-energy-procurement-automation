import logging
import os
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from urllib.parse import quote

from dotenv import load_dotenv
from playwright.sync_api import TimeoutError as BrowserTimeout
from playwright.sync_api import sync_playwright

load_dotenv()
logger = logging.getLogger(__name__)
screenshot_name = ContextVar("screenshot_name", default=None)


class RetryableScrapeError(RuntimeError):
    pass


def open_product(page, url):
    response = page.goto(url, wait_until="domcontentloaded", timeout=30_000)
    if response is None:
        raise RetryableScrapeError("No HTTP response")
    if response.status in {408, 429, 500, 502, 503, 504}:
        raise RetryableScrapeError(f"HTTP {response.status}")
    if response.status != 200:
        raise RuntimeError(f"HTTP {response.status}")


def capture_failure(page):
    name = screenshot_name.get()
    if name is None:
        return
    try:
        directory = Path(os.getenv("ARTIFACTS_DIR", "artifacts"))
        directory.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(directory / f"{name}.png"), timeout=5_000)
    except Exception:
        logger.warning("Could not save screenshot %s", name)


@contextmanager
def get_page():
    token = quote(os.environ["BROWSERLESS_TOKEN"], safe="")
    endpoint = os.getenv("BROWSERLESS_WS_URL", "ws://127.0.0.1:3000")

    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.connect_over_cdp(
                f"{endpoint}?token={token}", timeout=15_000
            )
        except BrowserTimeout:
            raise RetryableScrapeError("Browserless connection timed out") from None
        except Exception:
            # Playwright's connection error may include the URL and token.
            raise RuntimeError("Browserless connection failed") from None

        try:
            page = browser.contexts[0].new_page()
            page.set_default_timeout(10_000)
            try:
                yield page
            except Exception:
                capture_failure(page)
                raise
        finally:
            try:
                browser.close()
            except Exception:
                logger.warning("Could not close Browserless connection")
