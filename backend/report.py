from collections import defaultdict
from decimal import Decimal

from comparison import compare_suppliers, get_price_tier

UNAVAILABLE = {"UNAVAILABLE", "OUT_OF_STOCK"}


def price_tier(product, quantity):
    try:
        return get_price_tier(product, quantity)
    except ValueError:
        return None


def offer_key(product):
    return product["model_number"], product["supplier"], product["currency"]


def daily_report(catalog, products, previous_products):
    quantity = catalog.report_quantity
    previous = {offer_key(product): product for product in previous_products}
    current_by_model = defaultdict(list)
    changes = []
    without_previous_price = 0
    for product in products:
        tier = price_tier(product, quantity)
        if tier is None or product["currency"] != "EUR":
            continue
        model, supplier, currency = offer_key(product)
        if product["availability_status"] not in UNAVAILABLE:
            current_by_model[model].append(product)

        earlier = previous.get(offer_key(product))
        old_tier = price_tier(earlier, quantity) if earlier else None
        if old_tier is None:
            without_previous_price += 1
            continue
        old_prices = tuple(Decimal(old_tier[key]) for key in ("net_price", "gross_price"))
        new_prices = tuple(Decimal(tier[key]) for key in ("net_price", "gross_price"))
        if old_prices != new_prices:
            changes.append({
                "model_number": model,
                "supplier": supplier,
                "currency": currency,
                "previous_net": str(old_prices[0]),
                "current_net": str(new_prices[0]),
                "previous_gross": str(old_prices[1]),
                "current_gross": str(new_prices[1]),
                "previous_observed_at": earlier["scraped_at"],
            })

    best_by_product = []
    for item in catalog.products:
        offers = compare_suppliers(current_by_model[item.model_number], item.model_number, quantity)
        if offers:
            winner = offers[0]
            best_by_product.append({
                "name": item.name, **winner,
                "tied_suppliers": [
                    offer["supplier"] for offer in offers
                    if Decimal(offer["total_net"]) == Decimal(winner["total_net"])
                ],
            })
    minimum = min((Decimal(offer["total_net"]) for offer in best_by_product), default=None)
    return {
        "quantity": quantity,
        "best_by_product": best_by_product,
        "cheapest_products": [
            offer for offer in best_by_product if Decimal(offer["total_net"]) == minimum
        ],
        "price_changes": changes,
        "offers_without_previous_price": without_previous_price,
        "models_without_offer": [
            item.model_number for item in catalog.products if not current_by_model[item.model_number]
        ],
    }
