"""
Configuration module for the Price Tracker Agent.
Loads environment variables and defines product targets.
"""

import os
from dotenv import load_dotenv

load_dotenv()

# --- ScraperAPI ---
SCRAPER_API_KEY = os.getenv("SCRAPER_API_KEY", "")
SCRAPER_API_BASE = "https://api.scraperapi.com"

# --- Twilio WhatsApp ---
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "")
TWILIO_FROM_NUMBER = os.getenv("TWILIO_FROM_NUMBER", "whatsapp:+14155238886")
MY_WHATSAPP_NUMBER = os.getenv("MY_WHATSAPP_NUMBER", "")

# --- GROQ LLM (fallback price extraction) ---
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

# --- Database ---
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///prices.db")

# --- Products to Track ---
# Each product is a dict with platform, name, and URL.
# The agent iterates over this list on every run.
#
# Flipkart URL verified from live search results (June 2026).
# Amazon URL uses the search page; ScraperAPI renders the JS to get results.
PRODUCTS = [
    {
        "platform": "Amazon",
        "product_name": "Vivo V70 5G",
        "product_url": "https://www.amazon.in/s?k=vivo+v70+5g&i=electronics",
    },
    {
        "platform": "Flipkart",
        "product_name": "Vivo V70 5G",
        "product_url": "https://www.flipkart.com/vivo-v70-passion-red-2026-256-gb/p/itmecfa7a31699de",
    },
]

# --- Alert Thresholds ---
# Set a target price. If the fetched price is at or below this,
# a WhatsApp alert is triggered regardless of drop direction.
# Vivo V70 5G currently retails at ~Rs.53,999. Set target slightly below.
TARGET_PRICE = 50_999  # INR -- adjust as desired

# --- Retry / Backoff ---
MAX_RETRIES = 3
INITIAL_BACKOFF_SECONDS = 5  # doubles each retry (5 -> 10 -> 20)
