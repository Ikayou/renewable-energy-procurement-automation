from decimal import Decimal, ROUND_HALF_UP

from shipping import shipping_cost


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

        total_net = net_price * quantity
        total_gross = gross_price * quantity
        shipping = shipping_cost(product, quantity)
        landed_net = landed_gross = None
        if shipping["net"] is not None:
            landed_net = total_net + Decimal(shipping["net"])
            landed_gross = total_gross + Decimal(shipping["gross"])

        results.append({
            "supplier": product["supplier"],
            "model_number": model_number,
            "quantity": quantity,
            "unit_price_net": str(net_price),
            "unit_price_gross": str(gross_price),
            "total_net": str(total_net),
            "total_gross": str(total_gross),
            "shipping_net": shipping["net"],
            "shipping_gross": shipping["gross"],
            "shipping_note": shipping["note"],
            "landed_total_net": None if landed_net is None else str(landed_net),
            "landed_total_gross": None if landed_gross is None else str(landed_gross),
            "landed_unit_price_net": None if landed_net is None else str(
                (landed_net / quantity).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            ),
            "delivery": product.get("delivery"),
            "currency": product["currency"],
            "availability": product["availability"],
            "availability_status": product["availability_status"],
            "product_url": product["product_url"]
        })

    return sorted(results, key=ranking_key)


def ranking_key(offer):
    """Sortiert nach Nettogesamtpreis inkl. Versand; Angebote mit unbekannten Versandkosten zuletzt."""
    if offer["landed_total_net"] is None:
        return (1, Decimal(offer["total_net"]))
    return (0, Decimal(offer["landed_total_net"]))
