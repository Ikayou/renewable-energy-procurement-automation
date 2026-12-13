from decimal import Decimal, ROUND_HALF_UP


def calculate_net_price(gross_price, vat_percent):

    net_price = gross_price / (
        Decimal("1") + Decimal(vat_percent) / Decimal("100")
    )

    return net_price.quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP
    )


def get_price_tier(product, quantity):

    if quantity < 1:
        raise ValueError("Bestellmenge muss mindestens 1 sein")

    if quantity < product.get("minimum_order_quantity", 1):
        raise ValueError("Mindestbestellmenge unterschritten")

    for tier in product["price_tiers"]:

        minimum = tier["min_quantity"]
        maximum = tier["max_quantity"]

        if quantity >= minimum and (
            maximum is None or quantity <= maximum
        ):
            return tier

    raise ValueError("Keine passende Preisstaffel gefunden")


def compare_suppliers(products, model_number, quantity):

    results = []

    for product in products:

        if product["model_number"] != model_number:
            continue

        if product["currency"] != "EUR":
            continue

        tier = get_price_tier(product, quantity)

        net_price = Decimal(tier["net_price"])
        gross_price = Decimal(tier["gross_price"])

        results.append({
            "supplier": product["supplier"],
            "model_number": model_number,
            "quantity": quantity,
            "unit_price_net": str(net_price),
            "unit_price_gross": str(gross_price),
            "total_net": str(net_price * quantity),
            "total_gross": str(gross_price * quantity),
            "currency": product["currency"],
            "availability": product["availability"],
            "availability_status": product["availability_status"],
            "product_url": product["product_url"]
        })

    return sorted(
        results,
        key=lambda item: Decimal(item["total_net"])
    )