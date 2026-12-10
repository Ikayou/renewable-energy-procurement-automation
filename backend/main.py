import json
import sys

from scrapers.sauerlaender import scrape as scrape_sauerlaender
from scrapers.mg_solar import scrape as scrape_mg_solar

from normalizer import normalize_product
from comparison import compare_suppliers


def main():

    products = []

    scrapers = {
        "Sauerländer Solarmarkt": scrape_sauerlaender,
        "mg-solar-shop": scrape_mg_solar
    }

    for supplier, scrape in scrapers.items():

        try:
            product = scrape()
            product = normalize_product(product)

            products.append(product)

        except Exception as error:

            print(
                f"ERROR: {supplier}: {error}",
                file=sys.stderr
            )

    results = compare_suppliers(
        products,
        model_number="JKM440N-54HL4R-V",
        quantity=100
    )

    print(json.dumps(
        results,
        indent=4,
        ensure_ascii=False
    ))


if __name__ == "__main__":
    main()