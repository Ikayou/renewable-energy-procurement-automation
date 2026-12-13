import re
from decimal import Decimal
from datetime import datetime, timezone

from browser import get_page, open_product
from comparison import calculate_net_price
from delivery import delivery_range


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

    bounded = re.fullmatch(r"(\d+)\s*[-–]\s*(\d+)\s*Stück", text)
    if bounded:
        minimum, maximum = map(int, bounded.groups())
        if minimum <= maximum:
            return minimum, maximum

    match = re.fullmatch(r"(bis|ab)\s+(\d+)\s*Stück", text, re.IGNORECASE)
    if not match:
        raise ValueError(f"Unbekannte Mengenangabe: {text}")

    quantity = int(match.group(2))
    return (1, quantity) if match.group(1).lower() == "bis" else (quantity, None)


def scrape(url=URL, postcode=None, quantity=1):

    with get_page() as page:

        open_product(page, url)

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
        stock_text = page.locator(".stockFlag").first.inner_text().strip()
        stock = stock_text.splitlines()[0].strip()
        minimum_match = re.search(r"Mindestbestellmenge:\s*(\d+)", stock_text)
        minimum_order_quantity = int(minimum_match.group(1)) if minimum_match else 1

        # Versand: z. B. "Abholung oder Versand per Spedition (K)" und "Gewicht: 22 kg"
        shipping_text = " ".join(page.locator(".shippingText").first.inner_text().split())
        shipping_match = re.search(r"(Spedition|Paketdienst)\s*\(([A-P])\)", shipping_text)
        if shipping_match is None:
            raise ValueError(f"Unbekannte Versandangabe: {shipping_text}")
        weight_text = page.get_by_text(re.compile(r"^\s*Gewicht:")).first.inner_text()
        weight_match = re.search(r"Gewicht:\s*([\d.,]+)\s*kg", weight_text)
        if weight_match is None:
            raise ValueError(f"Unbekannte Gewichtsangabe: {weight_text}")
        weight_kg = Decimal(weight_match.group(1).replace(",", "."))

        model_match = re.search(r"\(([A-Z0-9][A-Z0-9.-]*\d[A-Z0-9.-]*)\)", name)
        model_number = model_match.group(1) if model_match else None
        power_match = re.search(r"(\d+)\s*Watt", name)
        power_wp = int(power_match.group(1)) if power_match else None

        # Trina pages show the series and wattage separately in the title.
        trina = re.search(r"TSM-(NEG[A-Z0-9.]+)\s*-\s*(\d{3})\b", name, re.IGNORECASE)
        if trina:
            series, watts = trina.groups()
            model_number = f"TSM-{watts}{series}"
            power_wp = int(watts)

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
            "minimum_order_quantity": minimum_order_quantity,
            "availability": stock,
            "weight_kg": str(weight_kg),
            "shipping_method": shipping_match.group(1),
            "shipping_class": shipping_match.group(2),
            "delivery": delivery_range(stock_text),
            "product_url": url,
            "scraped_at": datetime.now(timezone.utc).isoformat()
        }