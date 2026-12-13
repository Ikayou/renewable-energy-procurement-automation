MANUFACTURERS = {
    "jinko": "Jinko Solar",
    "jinko solar": "Jinko Solar",
    "jinkosolar": "Jinko Solar"
}


AVAILABILITY = {
    "auf lager": "IN_STOCK",
    "sofort lieferbar": "IN_STOCK",
    "begrenzt verfügbar": "IN_STOCK",
    "auf anfrage": "ON_REQUEST",
    "nicht mehr verfügbar": "UNAVAILABLE",
    "vorübergehend nicht verfügbar": "OUT_OF_STOCK"
}


def normalize_product(product):

    product = product.copy()

    manufacturer = product["manufacturer"].strip().lower()
    availability = product["availability"].strip().lower()

    product["manufacturer"] = MANUFACTURERS.get(
        manufacturer,
        product["manufacturer"]
    )

    product["availability_status"] = AVAILABILITY.get(
        availability.split(",", 1)[0].strip(),
        "UNKNOWN"
    )

    product["model_number"] = (
        product["model_number"].strip().upper()
    )

    product.setdefault("ean", None)
    product.setdefault("supplier_product_id", None)
    product.setdefault("delivery_time", None)
    product.setdefault("weight", None)
    product.setdefault("weight_kg", None)
    product.setdefault("shipping_method", None)
    product.setdefault("shipping_class", None)
    product.setdefault("shipping_check", None)
    product.setdefault("delivery", None)

    return product