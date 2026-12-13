import json
import re
from datetime import datetime, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from browser import get_page, open_product
from comparison import calculate_net_price
from delivery import delivery_date

AVAILABILITY = {
    "InStock": "Auf Lager",
    "LimitedAvailability": "Begrenzt verfügbar",
    "OutOfStock": "Vorübergehend nicht verfügbar",
    "SoldOut": "Nicht mehr verfügbar",
    "Discontinued": "Nicht mehr verfügbar",
    "BackOrder": "Auf Anfrage",
    "PreOrder": "Auf Anfrage",
}


def check_shipping(page, postcode, quantity):
    """Füllt die Lieferprüfung der Produktseite aus und liest Versandart und Preis."""
    field = page.locator('main input[name="code_postal"]').first
    result_id = field.get_attribute("aria-describedby")
    result = page.locator(f'[id="{result_id}"]')
    quantity_field = page.locator('main input[type="number"][name="quantity"]').first
    if quantity_field.count():
        quantity_field.fill(str(quantity))
    field.fill(postcode)
    field.locator("xpath=ancestor::form").get_by_role("button", name="Berechnen").click()
    # Das Ergebnis wird per JavaScript nachgeladen; erst "ready" mit der angefragten Menge zählt.
    page.wait_for_function(
        """([id, quantity]) => {
            const element = document.getElementById(id);
            return element?.dataset.state === "ready"
                && element.textContent.includes(`Menge: ${quantity}`);
        }""",
        arg=[result_id, quantity],
    )
    text = " ".join(result.inner_text().split())
    if re.search(r"keine\s+belieferung", text, re.IGNORECASE):
        return {"postcode": postcode, "quantity": quantity, "deliverable": False, "text": text}
    options = []
    for option in result.locator("li").all_inner_texts():
        match = re.fullmatch(r"(.+?)\s*·\s*([\d.]*\d,\d{2})\s*€", " ".join(option.split()))
        if match is None:
            raise ValueError(f"Unbekannte Versandoption: {option}")
        price = Decimal(match.group(2).replace(".", "").replace(",", "."))
        options.append((price, match.group(1)))
    if not options:
        raise ValueError(f"Unbekanntes Ergebnis der Lieferprüfung: {text}")
    price, method = min(options)
    return {
        "postcode": postcode, "quantity": quantity, "deliverable": True,
        "method": method, "gross": str(price), "text": text,
    }


def scrape(url, postcode=None, quantity=1):
    with get_page() as page:
        open_product(page, url)
        for script in page.locator('script[type="application/ld+json"]').all_text_contents():
            item = json.loads(script)
            if isinstance(item, dict) and item.get("@type") == "Product":
                break
        else:
            raise ValueError("Keine strukturierten Produktdaten gefunden")

        offer = item["offers"]
        if offer["@type"] != "Offer":
            raise ValueError("Kein einzelnes Preisangebot gefunden")
        gross = Decimal(offer["price"])
        if not gross.is_finite() or gross <= 0:
            raise ValueError("Ungültiger Angebotspreis")

        tax = page.locator("main [data-pdp-vat]").first.inner_text()
        match = re.search(r"enthaltene\s+MwSt\.\s+Deutschland\s+(\d+)\s*%", tax, re.IGNORECASE)
        if match is None:
            raise ValueError("Deutscher Mehrwertsteuersatz nicht gefunden")
        vat = int(match.group(1))

        quantity_field = page.locator('main input[type="number"][name="quantity"]').first
        minimum, maximum = 1, 1
        if quantity_field.count():
            minimum = int(quantity_field.get_attribute("min") or "1")
            maximum = int(quantity_field.get_attribute("max") or str(minimum))
        if not 1 <= minimum <= maximum:
            raise ValueError("Ungültiger Bestellmengenbereich")

        # "Echtzeitüberweisung: voraussichtliche Lieferung am Freitag, 18. Dezember"
        estimate = page.get_by_text(re.compile(r"voraussichtliche Lieferung am")).first
        delivery = None
        if estimate.count():
            today = datetime.now(ZoneInfo("Europe/Berlin")).date()
            delivery = delivery_date(" ".join(estimate.inner_text().split()), today)

        shipping_check = None
        if postcode:
            shipping_check = check_shipping(page, postcode, min(max(quantity, minimum), maximum))

        stock_code = offer["availability"].rsplit("/", 1)[-1]
        power = re.search(r"(\d+)\s*Wp\b", item["name"])
        return {
            "supplier": "DINI ENERGY",
            "manufacturer": item["brand"]["name"],
            "product_name": item["name"],
            "model_number": item["mpn"],
            "supplier_product_id": item.get("sku"),
            "category": "Solarmodul",
            "power_wp": int(power.group(1)) if power else None,
            "currency": offer["priceCurrency"],
            "vat_percent": vat,
            "price_tiers": [{
                "min_quantity": minimum,
                "max_quantity": maximum,
                "gross_price": str(gross),
                "net_price": str(calculate_net_price(gross, vat)),
            }],
            "availability": AVAILABILITY.get(stock_code, "Verfügbarkeit unbekannt"),
            "delivery": delivery,
            "shipping_check": shipping_check,
            "product_url": url,
            "scraped_at": datetime.now(timezone.utc).isoformat(),
        }
