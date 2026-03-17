#!/usr/bin/env python3
"""One-shot test: load the Amul product page, enter pincode, check stock, save debug info."""

import json
import time
import sys
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.keys import Keys

CONFIG_PATH = Path(__file__).parent / "config.json"
DEBUG_DIR = Path(__file__).parent / "debug"

def load_config():
    with open(CONFIG_PATH) as f:
        return json.load(f)


def create_driver():
    opts = Options()
    opts.add_argument("--headless=new")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--window-size=1920,1080")
    opts.add_argument(
        "--user-agent=Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
    return webdriver.Chrome(options=opts)


def main():
    config = load_config()
    url = config["product_url"]
    pincode = config.get("pincode", "560102")

    DEBUG_DIR.mkdir(exist_ok=True)

    print(f"URL: {url}")
    print(f"Pincode: {pincode}")
    print()

    driver = create_driver()
    print("Browser started. Loading page...")

    try:
        driver.get(url)
        print("Page loaded. Waiting for content...")

        # Screenshot before pincode
        driver.save_screenshot(str(DEBUG_DIR / "debug_1_before_pincode.png"))
        print("Saved: debug_1_before_pincode.png")

        # Try to dismiss pincode modal
        print("\nLooking for pincode modal...")
        try:
            modal = WebDriverWait(driver, 5).until(
                EC.visibility_of_element_located((By.CSS_SELECTOR, "#locationWidgetModal.show"))
            )
            print("Pincode modal found! Entering pincode...")
            pincode_input = modal.find_element(By.CSS_SELECTOR, "input#search")
            pincode_input.clear()
            pincode_input.send_keys(pincode)
            time.sleep(2)

            # Screenshot after typing pincode
            driver.save_screenshot(str(DEBUG_DIR / "debug_2_pincode_typed.png"))
            print("Saved: debug_2_pincode_typed.png")

            # Click the actual pincode result (not the "Showing result for..." header)
            try:
                suggestion = WebDriverWait(driver, 5).until(
                    EC.element_to_be_clickable((By.CSS_SELECTOR,
                        "#locationWidgetModal a.searchitem-name"
                    ))
                )
                print(f"Suggestion found: '{suggestion.text}'. Clicking...")
                suggestion.click()
            except Exception:
                print("No suggestion dropdown. Pressing Enter...")
                pincode_input.send_keys(Keys.RETURN)

            time.sleep(3)

            # Screenshot after pincode submitted
            driver.save_screenshot(str(DEBUG_DIR / "debug_3_after_pincode.png"))
            print("Saved: debug_3_after_pincode.png")

            # Check if modal closed
            try:
                WebDriverWait(driver, 10).until(
                    EC.invisibility_of_element_located((By.CSS_SELECTOR, "#locationWidgetModal.show"))
                )
                print("Modal dismissed successfully!")
            except Exception:
                print("WARNING: Modal may still be open")
        except Exception:
            print("No pincode modal appeared (may already be set)")

        # Wait for product page to load
        print("\nWaiting for product page to render...")
        try:
            WebDriverWait(driver, 15).until(
                EC.presence_of_element_located((By.CSS_SELECTOR,
                    ".product-detail, .product-info, .add-to-cart, "
                    ".alert-danger, .stock-indicator-text, section.error_page"
                ))
            )
        except Exception:
            print("WARNING: Timed out waiting for product elements")
        time.sleep(3)

        # Final screenshot
        driver.save_screenshot(str(DEBUG_DIR / "debug_4_final_page.png"))
        print("Saved: debug_4_final_page.png")

        # Save page source
        page_source = driver.page_source
        (DEBUG_DIR / "debug_page_source.html").write_text(page_source)
        print("Saved: debug_page_source.html")

        # Run all stock checks
        print("\n" + "=" * 60)
        print("STOCK CHECK RESULTS")
        print("=" * 60)

        # Check: 404 error page
        error_sections = driver.find_elements(By.CSS_SELECTOR, "section.error_page, .page_404")
        if error_sections:
            print("RESULT: Product page not found (404 error page detected)")
            return
        if 'name="prerender-status-code" content="404"' in page_source:
            print("RESULT: Product page not found (404 status code in meta)")
            return
        if "The Web address you entered is not a functioning page" in page_source:
            print("RESULT: Product page not found (error message)")
            return
        print("[PASS] Not a 404 page")

        # Check: product-detail section
        product_detail = driver.find_elements(By.CSS_SELECTOR, "div.product-detail")
        if product_detail:
            print("[PASS] Product detail section found")
        else:
            print("[FAIL] No product-detail section found")
            # List what major elements ARE on the page
            for sel in ["h1", ".product-name", ".error_page", ".modal.show", "#locationWidgetModal"]:
                els = driver.find_elements(By.CSS_SELECTOR, sel)
                if els:
                    print(f"  Found: {sel} -> '{els[0].text[:80]}'")
            return

        # Check: Sold Out indicators
        sold_out_found = False
        alert_divs = driver.find_elements(By.CSS_SELECTOR, "div.alert-danger")
        for div in alert_divs:
            if "Sold Out" in div.text:
                print(f"[SOLD OUT] alert-danger div: '{div.text}'")
                sold_out_found = True

        indicators = driver.find_elements(By.CSS_SELECTOR, "span.stock-indicator-text")
        for span in indicators:
            if "Sold Out" in span.text:
                print(f"[SOLD OUT] stock indicator: '{span.text}'")
                sold_out_found = True

        if "Sold Out" in page_source:
            print("[SOLD OUT] 'Sold Out' found in raw page source")
            sold_out_found = True

        if not sold_out_found:
            print("[PASS] No 'Sold Out' indicators found")

        # Check: Add to Cart button
        cart_btns = driver.find_elements(By.CSS_SELECTOR, "a.add-to-cart")
        print(f"\nAdd to Cart buttons found: {len(cart_btns)}")
        for i, btn in enumerate(cart_btns):
            classes = btn.get_attribute("class") or ""
            disabled_attr = btn.get_attribute("disabled")
            text = btn.text.strip()
            is_disabled = "disabled" in classes or disabled_attr in ("1", "true", "disabled")
            print(f"  Button {i}: text='{text}', disabled_attr='{disabled_attr}', "
                  f"has_disabled_class={'disabled' in classes}, is_disabled={is_disabled}")

        # Final verdict
        print("\n" + "-" * 60)
        if sold_out_found:
            print("VERDICT: OUT OF STOCK (Sold Out indicators found)")
        elif cart_btns:
            active_btns = [b for b in cart_btns if not (
                "disabled" in (b.get_attribute("class") or "") or
                b.get_attribute("disabled") in ("1", "true", "disabled")
            )]
            if active_btns:
                print("VERDICT: IN STOCK (active Add to Cart button found)")
            else:
                print("VERDICT: OUT OF STOCK (Add to Cart button is disabled)")
        else:
            print("VERDICT: UNKNOWN (no Add to Cart button found)")

    finally:
        driver.quit()
        print("\nBrowser closed.")


if __name__ == "__main__":
    main()
