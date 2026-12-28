from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8000"
MOBILE_VIEWPORT = {"width": 390, "height": 844}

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

    page_errors = []
    page.on("pageerror", lambda e: page_errors.append(str(e)))

    # Desktop language screenshots and runtime checks.
    for name, path in pages:
        for lang in ("en", "tr"):
            page.goto(BASE + path, wait_until="networkidle", timeout=60000)
            page.evaluate(
                "(lang) => localStorage.setItem('byblack-language', lang)",
                lang
            )
            page.reload(wait_until="networkidle", timeout=60000)
            page.wait_for_timeout(2000)

            actual_lang = page.locator("html").get_attribute("lang")
            toggle = page.locator("#languageToggle").inner_text()
            if actual_lang != lang:
                raise AssertionError(f"{name}: expected HTML lang={lang}, got {actual_lang}")
            if lang.upper() not in toggle:
                raise AssertionError(f"{name}: language toggle mismatch: {toggle}")

            if lang == "en":
                body_text = page.locator("body").inner_text()
                untranslated = [
                    "Puanlama eşiği:",
                    "Toplam Puan = Başarı",
                    "Gerçek protokol veya AI kalite testi yapılmamış",
                    "En az 3 geçmiş ölçüm ve",
                    "Son ölçüm güncel (",
                ]
                leftovers = [phrase for phrase in untranslated if phrase in body_text]
                if leftovers:
                    raise AssertionError(f"{name}: untranslated English UI text: {leftovers}")

            filename = f"{name}-{lang}.png"
            page.screenshot(path=filename, full_page=True)
            print(filename, "| HTML:", actual_lang, "| Toggle:", toggle)

    # Mobile viewport checks at 390px for both pages and both languages.
    page.set_viewport_size(MOBILE_VIEWPORT)
    for name, path in pages:
        for lang in ("en", "tr"):
            page.goto(BASE + path, wait_until="networkidle", timeout=60000)
            page.evaluate(
                "(lang) => localStorage.setItem('byblack-language', lang)",
                lang
            )
            page.reload(wait_until="networkidle", timeout=60000)
            page.wait_for_timeout(1500)

            actual_lang = page.locator("html").get_attribute("lang")
            if actual_lang != lang:
                raise AssertionError(f"{name} mobile: expected lang={lang}, got {actual_lang}")

            dimensions = page.evaluate("""() => ({
                viewport: window.innerWidth,
                document: document.documentElement.scrollWidth,
                body: document.body.scrollWidth
            })""")
            if dimensions["document"] > dimensions["viewport"]:
                raise AssertionError(f"{name} {lang}: horizontal page overflow: {dimensions}")

            mobile_file = f"{name}-{lang}-mobile.png"
            page.screenshot(path=mobile_file, full_page=True)
            print(
                mobile_file,
                "| HTML:", actual_lang,
                "| Width:", dimensions["viewport"],
                "| Document:", dimensions["document"]
            )

    browser.close()

if page_errors:
    raise AssertionError("Browser JavaScript errors: " + " | ".join(page_errors))

print("DESKTOP + MOBILE BILINGUAL CHECKS PASSED.")
