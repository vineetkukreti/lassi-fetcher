# Lassi-Fetcher

Amul's High Protein Rose Lassi is almost always sold out online. This script monitors the [Amul shop](https://shop.amul.com/en/product/amul-high-protein-rose-lassi-200-ml-or-pack-of-30) product page every 30 seconds using headless Chrome and notifies you the moment it's back in stock.

## How It Works

1. **Headless Chrome** (via Selenium) loads the product page and enters your delivery pincode
2. Parses the page for "Sold Out" indicators, disabled cart buttons, and 404 errors
3. When stock is detected, fires notifications through any/all enabled channels:
   - **Desktop** — Linux `notify-send` popup
   - **Email** — Gmail SMTP
   - **Telegram** — Bot message
   - **SMS** — Twilio

After notifying, it slows down to one check every 5 minutes. When the product goes out of stock again, it resets to 30-second checks.

## Prerequisites

- Python 3.10+
- Google Chrome / Chromium installed
- ChromeDriver (matching your Chrome version) on `$PATH`

## Setup

```bash
git clone https://github.com/kukretivineet/lassi-fetcher.git
cd lassi-fetcher

python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Copy the example env file and add your secrets:

```bash
cp .env.example .env
```

Then edit `.env`:

```
SMTP_PASSWORD=your_gmail_app_password
TELEGRAM_BOT_TOKEN=your_bot_token
TWILIO_ACCOUNT_SID=your_sid
TWILIO_AUTH_TOKEN=your_token
```

Only fill in the ones you plan to use. The script warns at startup if an enabled channel is missing its secret, and skips that channel gracefully.

## Configuration

All non-secret settings live in `config.json`:

| Setting | Default | Description |
|---|---|---|
| `product_url` | Amul Rose Lassi page | Any Amul shop product URL |
| `pincode` | `560102` | Delivery pincode (used to dismiss the location modal) |
| `check_interval_seconds` | `30` | Seconds between stock checks |

### Notification Channels

Enable/disable each channel in `config.json` under `notifications`:

| Channel | Config fields | Secret (in `.env`) |
|---|---|---|
| Desktop | `enabled` | None needed |
| Email | `enabled`, `smtp_server`, `smtp_port`, `sender_email`, `receiver_email` | `SMTP_PASSWORD` ([Gmail app password](https://myaccount.google.com/apppasswords)) |
| Telegram | `enabled`, `chat_id` | `TELEGRAM_BOT_TOKEN` (from [@BotFather](https://t.me/BotFather)) |
| Twilio | `enabled`, `from_number`, `to_number` | `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` |

## Usage

**Start the monitor** (runs in a loop):

```bash
python checker.py
```

**Run in the background** (persists after closing terminal):

```bash
nohup python checker.py &
```

**One-shot test** (single check, saves debug screenshots to `debug/`):

```bash
python test_check.py
```

This saves screenshots at each step (`debug_1_before_pincode.png` through `debug_4_final_page.png`) plus the raw HTML — useful for debugging if detection breaks after a site redesign.

## Project Structure

```
checker.py          # Main monitoring loop + notification logic
test_check.py       # One-shot test with debug screenshots
config.json         # Non-secret settings (product URL, pincode, notification toggles)
.env                # Secrets (gitignored)
.env.example        # Template for .env
requirements.txt    # Python dependencies
debug/              # Screenshot output from test_check.py (gitignored)
```

## Logs

`checker.py` writes to both stdout and `checker.log` in the project root. The log file is gitignored.

## Adapting for Other Products

Change `product_url` in `config.json` to any Amul shop product page. The stock detection logic looks for generic patterns (Sold Out divs, disabled Add to Cart buttons, 404 pages) that should work across the Amul shop site.
