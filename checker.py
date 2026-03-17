#!/usr/bin/env python3
"""Amul Rose Lassi Stock Checker - checks every 30s and notifies when back in stock."""

import json
import os
import time
import subprocess
import smtplib
import logging
from email.mime.text import MIMEText
from pathlib import Path

from dotenv import load_dotenv
import requests

load_dotenv()

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.keys import Keys

CONFIG_PATH = Path(__file__).parent / "config.json"
LOG_PATH = Path(__file__).parent / "checker.log"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_PATH),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger(__name__)


def load_config():
    with open(CONFIG_PATH) as f:
        return json.load(f)


def create_driver():
    """Create a headless Chrome browser instance."""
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
    driver = webdriver.Chrome(options=opts)
    return driver


def dismiss_pincode_modal(driver, pincode):
    """Enter pincode in the location modal if it appears."""
    try:
        modal = WebDriverWait(driver, 5).until(
            EC.visibility_of_element_located((By.CSS_SELECTOR, "#locationWidgetModal.show"))
        )
        pincode_input = modal.find_element(By.CSS_SELECTOR, "input#search")
        pincode_input.clear()
        pincode_input.send_keys(pincode)
        time.sleep(1)

        # Click the actual pincode result (not the "Showing result for..." header)
        try:
            suggestion = WebDriverWait(driver, 5).until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, "#locationWidgetModal a.searchitem-name"))
            )
            suggestion.click()
        except Exception:
            # No suggestion appeared — try pressing Enter
            pincode_input.send_keys(Keys.RETURN)

        # Wait for modal to close
        WebDriverWait(driver, 10).until(
            EC.invisibility_of_element_located((By.CSS_SELECTOR, "#locationWidgetModal.show"))
        )
        log.info("Pincode %s entered, location modal dismissed", pincode)
    except Exception:
        # Modal didn't appear — pincode may already be set (cookie/session)
        pass


def check_stock(driver, url, pincode=None):
    """Load the product page and check if 'Sold Out' is present.
    Returns (is_in_stock: bool, status_text: str)
    """
    driver.get(url)

    # Handle pincode modal if it appears
    if pincode:
        dismiss_pincode_modal(driver, pincode)

    # Wait for page content to load (wait for product info to appear)
    try:
        WebDriverWait(driver, 15).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, ".product-detail, .product-info, .add-to-cart, .alert-danger, .stock-indicator-text"))
        )
    except Exception:
        pass
    # Extra wait for JS to finish rendering stock status
    time.sleep(3)

    page_text = driver.page_source

    # Check 0: Detect 404 / error pages (product removed or URL changed)
    try:
        error_sections = driver.find_elements(By.CSS_SELECTOR, "section.error_page, .page_404")
        if error_sections:
            return False, "Product page not found (404 error page detected)"
    except Exception:
        pass
    if 'name="prerender-status-code" content="404"' in page_text:
        return False, "Product page not found (404 status code)"
    if "The Web address you entered is not a functioning page" in page_text:
        return False, "Product page not found (error message on page)"

    # Check 1: alert-danger div with "Sold Out"
    try:
        alert_divs = driver.find_elements(By.CSS_SELECTOR, "div.alert-danger")
        for div in alert_divs:
            if "Sold Out" in div.text:
                return False, "Sold Out (alert-danger div)"
    except Exception:
        pass

    # Check 2: stock-indicator-text spans
    try:
        indicators = driver.find_elements(By.CSS_SELECTOR, "span.stock-indicator-text")
        for span in indicators:
            if "Sold Out" in span.text:
                return False, "Sold Out (stock indicator)"
    except Exception:
        pass

    # Check 3: raw "Sold Out" anywhere in page
    if "Sold Out" in page_text:
        return False, "Sold Out (found in page source)"

    # Check 4: Verify this is actually a product page
    try:
        product_detail = driver.find_elements(By.CSS_SELECTOR, "div.product-detail")
        if not product_detail:
            return False, "Not a product page (no product-detail section found)"
    except Exception:
        return False, "Could not verify product page"

    # Check 5: Add to Cart button present and not disabled (positive confirmation)
    try:
        cart_btns = driver.find_elements(By.CSS_SELECTOR, "a.add-to-cart")
        for btn in cart_btns:
            classes = btn.get_attribute("class") or ""
            disabled_attr = btn.get_attribute("disabled")
            # disabled="0" means NOT disabled, disabled="1" or "disabled" means disabled
            is_disabled = "disabled" in classes or disabled_attr in ("1", "true", "disabled")
            if not is_disabled:
                return True, "IN STOCK - Add to Cart button is active!"
    except Exception:
        pass

    # Product page loaded but no active Add to Cart button
    return False, "Product page loaded but Add to Cart not available"


# --- Notification methods ---

def notify_desktop(message):
    """Linux desktop notification via notify-send."""
    try:
        subprocess.run(
            ["notify-send", "-u", "critical", "-t", "0", "LASSI IN STOCK!", message],
            check=True,
        )
        log.info("Desktop notification sent")
    except Exception as e:
        log.error("Desktop notification failed: %s", e)


def notify_telegram(config, message):
    """Send Telegram message via bot."""
    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not bot_token:
        log.warning("TELEGRAM_BOT_TOKEN not set — skipping Telegram notification")
        return
    try:
        tg = config["notifications"]["telegram"]
        url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        resp = requests.post(url, json={"chat_id": tg["chat_id"], "text": message}, timeout=10)
        resp.raise_for_status()
        log.info("Telegram notification sent")
    except Exception as e:
        log.error("Telegram notification failed: %s", e)


def notify_email(config, message):
    """Send email via Gmail SMTP."""
    password = os.environ.get("SMTP_PASSWORD")
    if not password:
        log.warning("SMTP_PASSWORD not set — skipping email notification")
        return
    try:
        em = config["notifications"]["email"]
        msg = MIMEText(message)
        msg["Subject"] = "AMUL ROSE LASSI IS BACK IN STOCK!"
        msg["From"] = em["sender_email"]
        msg["To"] = em["receiver_email"]

        with smtplib.SMTP(em["smtp_server"], em["smtp_port"]) as server:
            server.starttls()
            server.login(em["sender_email"], password)
            server.send_message(msg)
        log.info("Email notification sent")
    except Exception as e:
        log.error("Email notification failed: %s", e)


def notify_twilio(config, message):
    """Send SMS via Twilio API."""
    account_sid = os.environ.get("TWILIO_ACCOUNT_SID")
    auth_token = os.environ.get("TWILIO_AUTH_TOKEN")
    if not account_sid or not auth_token:
        log.warning("TWILIO_ACCOUNT_SID/AUTH_TOKEN not set — skipping Twilio notification")
        return
    try:
        tw = config["notifications"]["twilio"]
        url = f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json"
        resp = requests.post(
            url,
            data={"From": tw["from_number"], "To": tw["to_number"], "Body": message},
            auth=(account_sid, auth_token),
            timeout=10,
        )
        resp.raise_for_status()
        log.info("Twilio SMS sent")
    except Exception as e:
        log.error("Twilio SMS failed: %s", e)


def send_notifications(config, message):
    """Send notifications through all enabled channels."""
    notifs = config["notifications"]

    if notifs.get("desktop", {}).get("enabled"):
        notify_desktop(message)
    if notifs.get("telegram", {}).get("enabled"):
        notify_telegram(config, message)
    if notifs.get("email", {}).get("enabled"):
        notify_email(config, message)
    if notifs.get("twilio", {}).get("enabled"):
        notify_twilio(config, message)


def main():
    config = load_config()
    url = config["product_url"]
    pincode = config.get("pincode")
    interval = config["check_interval_seconds"]
    notified = False

    log.info("Starting Amul Rose Lassi stock checker")
    log.info("URL: %s", url)
    log.info("Pincode: %s", pincode or "not set")
    log.info("Check interval: %ds", interval)

    # Warn about missing secrets
    notifs = config["notifications"]
    if notifs.get("email", {}).get("enabled") and not os.environ.get("SMTP_PASSWORD"):
        log.warning("Email enabled but SMTP_PASSWORD not set in environment")
    if notifs.get("telegram", {}).get("enabled") and not os.environ.get("TELEGRAM_BOT_TOKEN"):
        log.warning("Telegram enabled but TELEGRAM_BOT_TOKEN not set in environment")
    if notifs.get("twilio", {}).get("enabled"):
        if not os.environ.get("TWILIO_ACCOUNT_SID") or not os.environ.get("TWILIO_AUTH_TOKEN"):
            log.warning("Twilio enabled but TWILIO_ACCOUNT_SID/AUTH_TOKEN not set in environment")

    driver = create_driver()
    log.info("Headless Chrome started")

    try:
        while True:
            try:
                in_stock, status = check_stock(driver, url, pincode)
                log.info("Check result: %s", status)

                if in_stock and not notified:
                    message = (
                        f"Amul High Protein Rose Lassi is BACK IN STOCK!\n\n"
                        f"Status: {status}\n"
                        f"Buy now: {url}"
                    )
                    log.info("PRODUCT IS IN STOCK! Sending notifications...")
                    send_notifications(config, message)
                    notified = True
                    interval = 300  # slow down after notifying
                elif not in_stock:
                    notified = False
                    interval = config["check_interval_seconds"]

            except Exception as e:
                log.error("Error during check: %s", e)
                # Recreate driver if it crashed
                try:
                    driver.quit()
                except Exception:
                    pass
                driver = create_driver()
                log.info("Browser restarted")

            time.sleep(interval)
    finally:
        driver.quit()


if __name__ == "__main__":
    main()
