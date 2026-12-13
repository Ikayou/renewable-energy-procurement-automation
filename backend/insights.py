from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP

from comparison import get_price_tier

SIGNAL_DAYS = 30
MINIMUM_HISTORY_DAYS = 7
NEAR_LOW_PERCENT = Decimal("2")


def unit_prices(products, quantity):
    for product in products:
        if product["currency"] != "EUR":
            continue
        try:
            tier = get_price_tier(product, quantity)
        except ValueError:
            continue
        yield datetime.fromisoformat(product["scraped_at"]), Decimal(tier["net_price"])


def price_signal(current_products, history_products, quantity, now):
    """Vergleicht den günstigsten aktuellen Netto-Stückpreis mit dem Tief der letzten 30 Tage.

    Grundlage ist der Artikelpreis ohne Versand, weil ältere Erfassungen kein Gewicht enthalten.
    """
    current = [price for _, price in unit_prices(current_products, quantity)]
    since = now - timedelta(days=SIGNAL_DAYS)
    observed = [(at, price) for at, price in unit_prices(history_products, quantity) if at >= since]
    if not current:
        return {"status": "NO_OFFER", "days": SIGNAL_DAYS}

    best = min(current)
    if not observed or min(at for at, _ in observed) > now - timedelta(days=MINIMUM_HISTORY_DAYS):
        return {"status": "INSUFFICIENT_HISTORY", "days": SIGNAL_DAYS, "current_unit_net": str(best)}

    prices = [price for _, price in observed] + current
    low, high = min(prices), max(prices)
    above = ((best - low) / low * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    if best <= low:
        status = "AT_LOW"
    elif above <= NEAR_LOW_PERCENT:
        status = "NEAR_LOW"
    else:
        status = "ABOVE_LOW"
    return {
        "status": status, "days": SIGNAL_DAYS, "current_unit_net": str(best),
        "low_unit_net": str(low), "high_unit_net": str(high), "percent_above_low": str(above),
    }
