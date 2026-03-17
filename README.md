# Lassi-Fetcher

Monitors [Amul's online shop](https://shop.amul.com) for the High Protein Rose Lassi and sends notifications when it's back in stock.

## Setup

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Copy the example env file and fill in your secrets:

```bash
cp .env.example .env
# edit .env with your credentials
```

## Configuration

Edit `config.json` for non-secret settings:

| Key | Description |
|---|---|
| `product_url` | Amul shop product page URL |
| `pincode` | Delivery pincode for stock check |
| `check_interval_seconds` | Seconds between checks (default 30) |
| `notifications.desktop.enabled` | Linux desktop popup via notify-send |
| `notifications.email.*` | Gmail SMTP settings (password in `.env`) |
| `notifications.telegram.*` | Bot chat ID (token in `.env`) |
| `notifications.twilio.*` | Phone numbers (SID/token in `.env`) |

Secrets are read from environment variables (loaded from `.env`):

| Variable | Used by |
|---|---|
| `SMTP_PASSWORD` | Email notifications |
| `TELEGRAM_BOT_TOKEN` | Telegram notifications |
| `TWILIO_ACCOUNT_SID` | Twilio SMS |
| `TWILIO_AUTH_TOKEN` | Twilio SMS |

## Usage

**Run the stock checker** (loops every 30s):

```bash
python checker.py
```

**One-shot test** (single check with debug screenshots saved to `debug/`):

```bash
python test_check.py
```
