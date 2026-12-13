from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, model_validator

from scrapers import dini_energy, mg_solar, sauerlaender

SUPPLIERS = {
    "dini_energy": ("DINI ENERGY", "dinienergy.com", dini_energy.scrape),
    "sauerlaender": ("Sauerländer Solarmarkt", "sauerlaender-solarmarkt.de", sauerlaender.scrape),
    "mg_solar": ("mg-solar-shop", "www.mg-solar-shop.de", mg_solar.scrape),
}


class Offer(BaseModel):
    supplier: str
    url: str

    @model_validator(mode="after")
    def check_supplier(self):
        if self.supplier not in SUPPLIERS:
            raise ValueError(f"Unknown supplier: {self.supplier}")
        url = urlsplit(self.url)
        if url.scheme != "https" or url.netloc != SUPPLIERS[self.supplier][1]:
            raise ValueError(f"Invalid product URL for {self.supplier}")
        return self


class Product(BaseModel):
    model_number: str = Field(pattern=r"^[A-Z0-9][A-Z0-9. /_-]{0,99}$")
    name: str
    offers: list[Offer] = Field(min_length=1)
    # Benachrichtigen, sobald der Netto-Stückpreis inkl. Versand diesen Wert erreicht.
    alert_unit_price_net: Decimal | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def unique_suppliers(self):
        if len({offer.supplier for offer in self.offers}) != len(self.offers):
            raise ValueError(f"Duplicate supplier for {self.model_number}")
        return self


class Catalog(BaseModel):
    report_quantity: int = Field(ge=1)
    # Postleitzahl des Lieferorts für Lieferprüfungen der Shops (optional).
    delivery_postcode: str | None = Field(default=None, pattern=r"^\d{5}$")
    products: list[Product] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_products(self):
        if len({product.model_number for product in self.products}) != len(self.products):
            raise ValueError("Duplicate model number")
        return self


def load_catalog():
    return Catalog.model_validate_json(Path(__file__).with_name("catalog.json").read_text())
