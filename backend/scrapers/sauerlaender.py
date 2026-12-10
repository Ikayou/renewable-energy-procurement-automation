import re
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime, timezone

from browser import get_page, open_product


URL = (
    "https://sauerlaender-solarmarkt.de/"
    "Photovoltaik/Solarmodule/"
    "Jinko-Solar-Tiger-Neo-N-Type-54HL4R-V-"
    "440-Watt-JKM440N-54HL4R-V.html"
)


def parse_price(text):

    return Decimal(
        text.replace("€", "")
        .replace(".", "")
        .replace(",", ".")
        .strip()
    )


def parse_quantity(text):

    text = " ".join(text.split())

    match = re.fullmatch(r"(bis|ab)\s+(\d+)\s+Stück", text)

    if not match:
        raise ValueError(f"Unbekannte Mengenangabe: {text}")

    quantity = int(match.group(2))

    if match.group(1) == "bis":
        return 1, quantity

    return quantity, None


def calculate_net_price(gross_price, vat_percent):

    net_price = gross_price / (
        Decimal("1") + Decimal(vat_percent) / Decimal("100")
    )

    return net_price.quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP
    )


def scrape():

    with get_page() as page:

        open_product(page, URL)

        # Produktname
        name = page.locator(
            "#productTitle"
        ).inner_text().strip()

        # Hersteller
        manufacturer = page.locator(
            '[itemprop="brand"]'
        ).text_content().strip()

        # Mehrwertsteuer
        vat_text = page.locator(
            ".vattext > span"
        ).first.inner_text().strip()

        vat_match = re.search(
            r"inkl\.\s*(\d+)\s*%",
            vat_text
        )

        if not vat_match:
            raise ValueError(f"Unbekannte Steuerangabe: {vat_text}")

        vat_percent = int(vat_match.group(1))

        # Staffelpreise
        price_tiers = []

        rows = page.locator(
            "table.table-priceinfo tbody tr"
        )

        rows.first.wait_for(state="attached")

        for row in rows.all():

            cells = row.locator("td")

            quantity_text = cells.nth(0).inner_text()
            price_text = cells.nth(1).inner_text()

            min_quantity, max_quantity = parse_quantity(
                quantity_text
            )

            gross_price = parse_price(price_text)

            net_price = calculate_net_price(
                gross_price,
                vat_percent
            )

            price_tiers.append({
                "min_quantity": min_quantity,
                "max_quantity": max_quantity,
                "gross_price": str(gross_price),
                "net_price": str(net_price)
            })

        # Verfügbarkeit
        stock = page.locator(
            ".stockFlag"
        ).first.inner_text().strip()

        stock = stock.split("\n")[0].strip()

        # Modellnummer
        model_match = re.search(r"\(([^()]+)\)", name)
        model_number = model_match.group(1) if model_match else None

        # Leistung
        power_match = re.search(r"(\d+)\s*Watt", name)
        power_wp = int(power_match.group(1)) if power_match else None

        return {
            "supplier": "Sauerländer Solarmarkt",
            "manufacturer": manufacturer,
            "product_name": name,
            "model_number": model_number,
            "category": "Solarmodul",
            "power_wp": power_wp,
            "currency": "EUR",
            "vat_percent": vat_percent,
            "price_tiers": price_tiers,
            "availability": stock,
            "delivery_time": None,
            "product_url": URL,
            "scraped_at": datetime.now(timezone.utc).isoformat()
        }