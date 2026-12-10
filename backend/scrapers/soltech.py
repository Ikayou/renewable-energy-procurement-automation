from browser import get_page


URL = (
    "https://soltechshop.de/de_DE/p/"
    "Solarmodul-Jinko-440-JKM-54HL4R-V-N-type-BF/1973"
)


def inspect():

    with get_page() as page:

        response = page.goto(
            URL,
            wait_until="domcontentloaded",
            timeout=30000
        )

        print("HTTP Status:", response.status)
        print("Seitentitel:", page.title())
        if response.status == 403:
            page.screenshot(
                path="artifacts/soltech_403.png"
            )

            print("ERROR: Zugriff verweigert (HTTP 403)")
            return None

        if response.status != 200:
            print(f"ERROR: HTTP {response.status}")
            return None

        print(page.locator("body").inner_text())

        page.screenshot(
            path="artifacts/soltech.png",
            full_page=True
        )

        with open(
            "artifacts/soltech.html",
            "w",
            encoding="utf-8"
        ) as file:
            file.write(page.content())