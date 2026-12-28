from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8000"

pages = [
    ("dashboard", "/dashboard"),
    ("smart-selection", "/smart-selection"),
]

with sync_playwright() as p:
    browser = p.firefox.launch(headless=True)
    page = browser.new_page(
        viewport={"width": 1440, "height": 1000},
        device_scale_factor=1
    )

    page.on("pageerror", lambda e: print("PAGE ERROR:", e))

    for name, path in pages:
        for lang in ("en", "tr"):
            page.goto(BASE + path, wait_until="networkidle", timeout=60000)
            page.evaluate(
                "(lang) => localStorage.setItem('byblack-language', lang)",
                lang
            )
            page.reload(wait_until="networkidle", timeout=60000)
            page.wait_for_timeout(2000)

            filename = f"{name}-{lang}.png"
            page.screenshot(path=filename, full_page=True)

            print(
                filename,
                "| HTML:", page.locator("html").get_attribute("lang"),
                "| Toggle:", page.locator("#languageToggle").inner_text()
            )

    browser.close()

print("DÖRT EKRAN GÖRÜNTÜSÜ TAMAMLANDI.")
