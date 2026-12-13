import re
from decimal import Decimal
from datetime import datetime, timezone

from browser import get_page, open_product
from delivery import delivery_range


URL = (
    "https://www.mg-solar-shop.de/"
    "jinko-tiger-neo-440-wp-n-type-solarmodul-54hl4r-v"
)


def scrape(url=URL, postcode=None, quantity=1):

    with get_page() as page:

        open_product(page, url)

        # Produktname
        name = page.locator(
            "h1.product-detail-name"
        ).inner_text().strip()

        # Hersteller
        manufacturer = page.locator(
            '[itemprop="brand"] meta[itemprop="name"]'
        ).first.get_attribute("content")

        # Herstellernummer
        model_number = page.locator(
            'meta[itemprop="mpn"]'
        ).first.get_attribute("content")

        # Manche Anbieter lassen den EAN-Eintrag leer.
        ean_tag = page.locator('meta[itemprop="gtin13"]').first
        ean = ean_tag.get_attribute("content") if ean_tag.count() else None

        # Artikelnummer
        supplier_product_id = page.locator(
            '[itemprop="sku"]'
        ).first.text_content().strip()

        weight_tag = page.locator('meta[itemprop="weight"]').first
        weight = weight_tag.get_attribute("content") if weight_tag.count() else None
        weight_match = re.fullmatch(r"\s*([\d.,]+)\s*kg\s*", weight or "")
        weight_kg = Decimal(weight_match.group(1).replace(",", ".")) if weight_match else None

        # <li><strong>Versandhinweis:</strong> <span class="entry--content">Spedition</span></li>
        shipping_note = page.locator("li.base-info--entry").filter(
            has=page.get_by_text("Versandhinweis:", exact=True)
        ).locator(".entry--content").first
        shipping_method = shipping_note.inner_text().strip() if shipping_note.count() else None

        # Leistung
        power_match = re.search(
            r"(\d+)\s*Wp", name
        )

        power_wp = (
            int(power_match.group(1))
            if power_match else None
        )

        # Staffelpreise
        price_tiers = []

        rows = page.locator(
            "tbody.product-block-prices-body tr.product-block-prices-row"
        )

        rows.first.wait_for(state="attached")

        min_quantity = 1

        for row in rows.all():

            quantity = int(
                row.locator(
                    ".product-block-prices-quantity"
                ).inner_text().strip()
            )

            quantity_text = row.locator(
                "th"
            ).inner_text().lower()

            net_price = Decimal(
                row.locator(
                    'meta[itemprop="price"]'
                ).get_attribute("content")
            )

            gross_text = row.locator(
                ".extra-price-staffel"
            ).inner_text()

            gross_match = re.search(
                r"([\d.,]+)\s*€",
                gross_text
            )

            if not gross_match:
                raise ValueError(
                    f"Unbekannter Bruttopreis: {gross_text}"
                )

            gross_price = Decimal(
                gross_match.group(1)
                .replace(".", "")
                .replace(",", ".")
            )

            if "ab" in quantity_text:
                tier_min = quantity
                max_quantity = None

            elif "bis" in quantity_text:
                tier_min = min_quantity
                max_quantity = quantity

            else:
                raise ValueError(
                    f"Unbekannte Mengenangabe: {quantity_text}"
                )

            price_tiers.append({
                "min_quantity": tier_min,
                "max_quantity": max_quantity,
                "gross_price": str(gross_price),
                "net_price": str(net_price)
            })

            min_quantity = quantity + 1

        # Verfügbarkeit
        availability = " ".join(page.locator(
            ".product-delivery-information p"
        ).first.inner_text().split())

        return {
            "supplier": "mg-solar-shop",
            "manufacturer": manufacturer,
            "product_name": name,
            "model_number": model_number,
            "ean": ean,
            "supplier_product_id": supplier_product_id,
            "category": "Solarmodul",
            "power_wp": power_wp,
            "weight": weight,
            "currency": "EUR",
            "vat_percent": 19,
            "price_tiers": price_tiers,
            "availability": availability,
            "weight_kg": str(weight_kg) if weight_kg is not None else None,
            "shipping_method": shipping_method,
            "delivery": delivery_range(availability),
            "product_url": url,
            "scraped_at": datetime.now(
                timezone.utc
            ).isoformat()
        }