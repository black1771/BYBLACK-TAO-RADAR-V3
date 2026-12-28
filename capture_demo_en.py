import os
import time
from pathlib import Path
from selenium import webdriver
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.support.ui import WebDriverWait

BASE = "http://127.0.0.1:8000"
OUT = Path("demo_screenshots_en")
OUT.mkdir(exist_ok=True)

options = Options()
options.binary_location = "/snap/firefox/current/usr/lib/firefox/firefox"
options.add_argument("-headless")

driver = webdriver.Firefox(
    service=Service("/snap/bin/geckodriver"),
    options=options
)
driver.set_window_size(1440, 1100)

def capture(name):
    time.sleep(3)
    path = OUT / name
    driver.save_screenshot(str(path))
    print("SAVED:", path, path.stat().st_size, "bytes")

try:
    # Dashboard
    driver.get(BASE + "/dashboard")
    driver.execute_script(
        "localStorage.setItem('byblack-language','en')"
    )
    driver.refresh()
    WebDriverWait(driver, 30).until(
        lambda d: d.execute_script(
            "return document.documentElement.lang"
        ) == "en"
    )
    WebDriverWait(driver, 30).until(
        lambda d: d.find_element("id", "healthRows")
    )
    time.sleep(5)
    capture("01-dashboard.png")

    # Miner Health
    health = driver.find_element("id", "healthRows")
    driver.execute_script(
        "arguments[0].scrollIntoView({block:'start'});", health
    )
    capture("03-miner-health.png")

    # Subnet Explorer
    subnet = driver.find_element("id", "subnetRows")
    driver.execute_script(
        "arguments[0].scrollIntoView({block:'start'});", subnet
    )
    capture("04-subnet-explorer.png")

    # Miner detail + history
    driver.execute_script("openMiner(32, 216)")
    WebDriverWait(driver, 30).until(
        lambda d: d.find_element("id", "historyChart").text.strip() != ""
    )
    modal = driver.find_element("id", "minerModal")
    driver.execute_script(
        "arguments[0].scrollIntoView({block:'start'});", modal
    )
    capture("05-miner-history.png")

    # Smart Selection
    driver.get(BASE + "/smart-selection")
    time.sleep(2)
    driver.execute_script(
        "localStorage.setItem('byblack-language','en')"
    )
    driver.refresh()
    WebDriverWait(driver, 30).until(
        lambda d: d.execute_script(
            "return document.documentElement.lang"
        ) == "en"
    )
    time.sleep(8)
    capture("02-smart-selection.png")

    print("\nALL CAPTURES COMPLETED")

finally:
    driver.quit()
