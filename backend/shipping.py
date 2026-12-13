"""Versandkosten je Lieferant für Lieferungen innerhalb Deutschlands.

Die Tabellen bilden die veröffentlichten Versandbedingungen nach (Stand 2026-12-13).
Die Lieferanten berechnen den verbindlichen Betrag erst im Warenkorb, daher
handelt es sich um eine Schätzung. Alle Tabellenbeträge enthalten die
Mehrwertsteuer.
"""

from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal("0.01")

# https://sauerlaender-solarmarkt.de/Zahlung-und-Versand/
SAUERLAENDER_WEIGHT = [
    (2, "4.00"), (10, "6.00"), (30, "9.00"), (50, "19.00"), (100, "29.00"),
    (150, "39.00"), (200, "49.00"), (250, "59.00"), (300, "69.00"), (800, "79.00"),
    (870, "89.00"), (950, "99.00"), (1050, "149.00"), (1150, "169.00"),
    (1250, "189.00"), (1350, "209.00"), (1450, "229.00"), (1550, "259.00"),
    (1850, "349.00"), (None, "499.00"),
]
SAUERLAENDER_SURCHARGE = {
    "A": "5", "B": "10", "C": "15", "D": "20", "E": "30", "F": "40", "G": "50",
    "H": "60", "I": "70", "J": "80", "K": "100", "L": "120", "M": "150",
    "N": "200", "O": "300", "P": "500",
}

# https://www.mg-solar-shop.de/versandbedingungen (Spalte "Standard", Deutschland)
MG_SOLAR_WEIGHT = [
    (3, "5.50"), (31.5, "8.90"), (100, "79.00"), (300, "119.00"), (500, "139.00"),
    (1000, "225.00"), (1500, "359.00"), (2000, "437.00"), (2500, "589.00"),
]
MG_SOLAR_FREIGHT_MINIMUM_KG = Decimal("31.5")  # Speditionsware kostet mindestens "bis 100 kg".


def weight_rate(table, weight):
    for limit, price in table:
        if limit is None or weight <= Decimal(str(limit)):
            return Decimal(price)
    return None


def sauerlaender(product, quantity, weight):
    gross = weight_rate(SAUERLAENDER_WEIGHT, weight)
    surcharge_class = product.get("shipping_class")
    if surcharge_class:
        gross += Decimal(SAUERLAENDER_SURCHARGE[surcharge_class])
    if product.get("category") == "Solarmodul":
        # Veröffentlicht als "1 bis 6" und "6 bis 15" Module; 6 Module fallen in die erste Stufe.
        if quantity <= 6:
            gross += Decimal("60")
        elif quantity <= 15:
            gross += Decimal("40")
    return gross, "Spedition, Schätzung nach Versandkostentabelle"


def mg_solar(product, quantity, weight):
    if product.get("shipping_method") == "Spedition":
        weight = max(weight, MG_SOLAR_FREIGHT_MINIMUM_KG + Decimal("0.01"))
    gross = weight_rate(MG_SOLAR_WEIGHT, weight)
    if gross is None:
        return None, "Über 2.500 kg: Frachtpreis nur auf Anfrage"
    return gross, "Spedition, Schätzung nach Versandkostentabelle"


def dini_energy(product, quantity, weight):
    check = product.get("shipping_check")
    if check is None:
        # https://dinienergy.com/de-de/lieferung: "Kostenloser Standardversand" auf dem deutschen Festland
        return Decimal("0"), "Kostenloser Standardversand (Festland, PLZ nicht geprüft)"
    if not check["deliverable"]:
        return None, f"Keine Belieferung für PLZ {check['postcode']}"
    return Decimal(check["gross"]), f"{check['method']} laut Lieferprüfung für PLZ {check['postcode']}"


RULES = {
    "Sauerländer Solarmarkt": sauerlaender,
    "mg-solar-shop": mg_solar,
    "DINI ENERGY": dini_energy,
}


def shipping_cost(product, quantity):
    """Liefert Versandkosten für die Bestellmenge oder None-Beträge, wenn sie unbekannt sind."""
    rule = RULES.get(product["supplier"])
    weight = product.get("weight_kg")
    if rule is None:
        return {"net": None, "gross": None, "note": "Keine Versandregel hinterlegt"}
    if weight is None and rule is not dini_energy:
        return {"net": None, "gross": None, "note": "Artikelgewicht unbekannt"}
    total_weight = Decimal(weight) * quantity if weight is not None else None
    gross, note = rule(product, quantity, total_weight)
    if gross is None:
        return {"net": None, "gross": None, "note": note}
    gross = gross.quantize(CENT, rounding=ROUND_HALF_UP)
    net = gross / (1 + Decimal(product["vat_percent"]) / 100)
    return {
        "net": str(net.quantize(CENT, rounding=ROUND_HALF_UP)),
        "gross": str(gross),
        "note": note,
    }
