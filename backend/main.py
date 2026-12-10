import os

from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

load_dotenv()

token = os.environ["BROWSERLESS_TOKEN"]

with sync_playwright() as p:

    browser = p.chromium.connect_over_cdp(
        f"ws://127.0.0.1:3000?token={token}"
    )

    try:
        page = browser.contexts[0].new_page()

        page.goto("https://books.toscrape.com/")

        products = page.locator("article.product_pod")
        products.first.wait_for()

        for product in products.all():
            name = product.locator("h3 a").get_attribute("title")
            price = product.locator(".price_color").inner_text()
            stock = product.locator(".availability").inner_text()

            print({
                "name": name,
                "price": price,
                "stock": stock.strip()
            })

    finally:
        browser.close()