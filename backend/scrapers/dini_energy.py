import json
import re
from datetime import datetime, timezone
from decimal import Decimal

from browser import get_page, open_product
from comparison import calculate_net_price

AVAILABILITY = {
    "InStock": "Auf Lager",
    "LimitedAvailability": "Begrenzt verfügbar",
    "OutOfStock": "Vorübergehend nicht verfügbar",
    "SoldOut": "Nicht mehr verfügbar",
    "Discontinued": "Nicht mehr verfügbar",
    "BackOrder": "Auf Anfrage",
    "PreOrder": "Auf Anfrage",
}


def scrape(url):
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

        quantity = page.locator('main input[type="number"][name="quantity"]').first
        minimum, maximum = 1, 1
        if quantity.count():
            minimum = int(quantity.get_attribute("min") or "1")
            maximum = int(quantity.get_attribute("max") or str(minimum))
        if not 1 <= minimum <= maximum:
            raise ValueError("Ungültiger Bestellmengenbereich")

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
            "product_url": url,
            "scraped_at": datetime.now(timezone.utc).isoformat(),
        }
