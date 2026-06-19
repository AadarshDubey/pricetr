# 🔍 PriceTracker Agent

An autonomous price-tracking agent that monitors the **Vivo V70 5G** across **Amazon India** and **Flipkart**, sending **WhatsApp alerts** when prices drop or hit your target.

## ✨ Features

- **ScraperAPI** extraction with proxy rotation & CAPTCHA solving
- **3-layer price parsing**: CSS selectors → Regex fallback → LLM (GROQ) fallback
- **SQLite** database via SQLAlchemy ORM (PostgreSQL-ready)
- **Twilio WhatsApp** alerts for price drops & target hits
- **GitHub Actions** cron for free, serverless hourly execution
- **Exponential backoff** retry on API failures
- **Safe state management**: never writes null prices to the database

## 🏗️ Architecture

```
┌─────────────┐    ┌──────────────┐    ┌───────────┐
│ GitHub Cron  │───▶│  agent.py    │───▶│ SQLite DB │
│ (hourly)     │    │  (main loop) │    │ prices.db │
└─────────────┘    └──────┬───────┘    └───────────┘
                          │
               ┌──────────┴──────────┐
               ▼                     ▼
     ┌──────────────────┐  ┌─────────────────┐
     │  extractors.py   │  │   notifier.py   │
     │  (ScraperAPI +   │  │  (Twilio        │
     │   BeautifulSoup) │  │   WhatsApp)     │
     └──────────────────┘  └─────────────────┘
```

## 🚀 Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure `.env`

```env
SCRAPER_API_KEY="your_scraperapi_key"
TWILIO_ACCOUNT_SID="your_twilio_sid"
TWILIO_AUTH_TOKEN="your_twilio_token"
TWILIO_FROM_NUMBER="whatsapp:+14155238886"
MY_WHATSAPP_NUMBER="whatsapp:+91XXXXXXXXXX"
GROQ_API_KEY="your_groq_key"
GROQ_MODEL="llama-3.3-70b-versatile"
```

### 3. Test individual components

```bash
# Check extraction works
python cli.py test-extract amazon
python cli.py test-extract flipkart

# Send a test WhatsApp message
python cli.py test-notify

# View database state
python cli.py status
```

### 4. Run the agent

```bash
python agent.py
```

### 5. Deploy to GitHub Actions

1. Push the repo to GitHub.
2. Go to **Settings → Secrets → Actions**.
3. Add each `.env` variable as a repository secret.
4. The workflow runs automatically every hour!

## 📁 Project Structure

```
PriceTracker/
├── .env                        # API keys (not committed)
├── .github/
│   └── workflows/
│       └── tracker.yml         # GitHub Actions cron workflow
├── agent.py                    # Main orchestrator
├── cli.py                      # CLI testing utility
├── config.py                   # Configuration & product list
├── extractors.py               # ScraperAPI + price parsing
├── models.py                   # SQLAlchemy ORM models
├── notifier.py                 # Twilio WhatsApp alerts
├── requirements.txt            # Python dependencies
└── README.md                   # This file
```

## 🎯 Adjusting Targets

Edit `config.py` to:
- Change `TARGET_PRICE` to your desired alert threshold
- Add more products to the `PRODUCTS` list
- Adjust retry/backoff settings

## 📊 Database Schema

| Column | Type | Description |
|---|---|---|
| `id` | UUID | Primary key |
| `platform` | String | 'Amazon' or 'Flipkart' |
| `product_name` | String | Product name |
| `product_url` | String | Product URL |
| `current_price` | Float | Latest fetched price |
| `previous_price` | Float | Price from previous run |
| `lowest_recorded_price` | Float | All-time low |
| `highest_recorded_price` | Float | All-time high |
| `last_checked` | Timestamp | Last successful check |
| `created_at` | Timestamp | Record creation time |

## License

MIT
