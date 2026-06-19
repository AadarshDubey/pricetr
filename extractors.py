"""
Extraction layer -- fetches product pages via ScraperAPI and parses prices.

Both Amazon India and Flipkart are handled through ScraperAPI (which
manages proxy rotation, CAPTCHAs, and headless rendering). The price
is then extracted from the returned HTML using BeautifulSoup with
multiple fallback CSS selectors.

If all selectors fail, a GROQ LLM call is made as a last-resort
intelligent parser (it reads a text snippet from the page and returns
just the numeric price).
"""

import json
import logging
import re
import time
from typing import Optional

import requests
from bs4 import BeautifulSoup

from config import (
    GROQ_API_KEY,
    GROQ_MODEL,
    INITIAL_BACKOFF_SECONDS,
    MAX_RETRIES,
    SCRAPER_API_BASE,
    SCRAPER_API_KEY,
)

logger = logging.getLogger("price_tracker.extractors")


# ================================================================
#  Helpers
# ================================================================

def _clean_price(raw: str) -> Optional[float]:
    """
    Strip currency symbols, commas, whitespace and convert to float.
    e.g.  'Rs.23,999.00' -> 23999.0
          'Rs. 24,999'   -> 24999.0
    Returns None if conversion fails.
    """
    if not raw:
        return None
    cleaned = re.sub(r"[^\d.]", "", raw.strip())
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _fetch_html_with_retry(url: str) -> Optional[str]:
    """
    Fetch a product page through ScraperAPI with exponential backoff.
    Returns the HTML string or None on total failure.
    """
    backoff = INITIAL_BACKOFF_SECONDS
    params = {
        "api_key": SCRAPER_API_KEY,
        "url": url,
        "render": "true",          # JS rendering for SPAs
        "country_code": "in",      # India geo-target
    }

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            logger.info(
                "ScraperAPI attempt %d/%d for %s", attempt, MAX_RETRIES, url
            )
            resp = requests.get(
                SCRAPER_API_BASE, params=params, timeout=90
            )
            if resp.status_code == 200:
                logger.info("ScraperAPI returned 200 OK (content length: %d)", len(resp.text))
                return resp.text
            logger.warning(
                "ScraperAPI returned HTTP %d on attempt %d",
                resp.status_code,
                attempt,
            )
        except requests.RequestException as exc:
            logger.warning("Request error on attempt %d: %s", attempt, exc)

        if attempt < MAX_RETRIES:
            logger.info("Backing off for %d seconds...", backoff)
            time.sleep(backoff)
            backoff *= 2  # exponential

    logger.error("All %d ScraperAPI attempts exhausted for %s", MAX_RETRIES, url)
    return None


# ================================================================
#  Amazon India price extraction
# ================================================================

# Ordered list of CSS selectors Amazon might use for the selling price
_AMAZON_SELECTORS = [
    # Deal / discounted price
    "span.a-price span.a-offscreen",
    # Standard price whole + fraction
    "#priceblock_ourprice",
    "#priceblock_dealprice",
    "span.a-price-whole",
    # Fallback: any price block
    "#corePrice_feature_div span.a-offscreen",
    "#corePriceDisplay_desktop_feature_div span.a-offscreen",
    "span.priceToPay span.a-offscreen",
    # Search results page selectors
    "span.a-price > span.a-offscreen",
    "span.a-price[data-a-size='xl'] span.a-offscreen",
    "span.a-price[data-a-size='l'] span.a-offscreen",
    "span.a-price[data-a-size='b'] span.a-offscreen",
]


def extract_amazon_price(url: str) -> Optional[float]:
    """Fetch Amazon India page and extract the selling price."""
    html = _fetch_html_with_retry(url)
    if html is None:
        return None

    soup = BeautifulSoup(html, "lxml")

    # If this is a search results page, look for the first product price
    for selector in _AMAZON_SELECTORS:
        tags = soup.select(selector)
        for tag in tags:
            price = _clean_price(tag.get_text())
            if price and price > 5_000:  # sanity: phone prices are > Rs.5000
                logger.info("Amazon price found via '%s': Rs.%.2f", selector, price)
                return price

    # Fallback: regex scan the raw HTML for price patterns
    price = _regex_price_fallback(html, "Amazon")
    if price:
        return price

    # Last resort: LLM extraction
    return _llm_extract_price(html, "Amazon India")


# ================================================================
#  Flipkart price extraction
# ================================================================

# Confirmed from live Flipkart HTML (June 2026)
# The price element uses class "hZ3P6w DeU9vF" on product pages
# and "Nx9bqj" on search results
_FLIPKART_SELECTORS = [
    # Current live product page selectors (confirmed June 2026)
    "div.hZ3P6w.DeU9vF",       # main selling price on product page
    "div.Nx9bqj.CxhGGd",      # main price on some product pages
    "div.Nx9bqj",              # generic price block
    "div.CEmiEU div.Nx9bqj",   # price in buy box
    # Older but still seen selectors
    "div._30jeq3._16Jk6d",
    "div._30jeq3",
    "div._16Jk6d",
    "span._2I_Wkx",            # variant price
]


def extract_flipkart_price(url: str) -> Optional[float]:
    """Fetch Flipkart page and extract the selling price."""
    html = _fetch_html_with_retry(url)
    if html is None:
        return None

    soup = BeautifulSoup(html, "lxml")

    for selector in _FLIPKART_SELECTORS:
        tag = soup.select_one(selector)
        if tag:
            price = _clean_price(tag.get_text())
            if price and price > 5_000:
                logger.info("Flipkart price found via '%s': Rs.%.2f", selector, price)
                return price

    # Fallback: regex scan
    price = _regex_price_fallback(html, "Flipkart")
    if price:
        return price

    # Last resort: LLM extraction
    return _llm_extract_price(html, "Flipkart")


# ================================================================
#  Fallback strategies
# ================================================================

def _regex_price_fallback(html: str, platform: str) -> Optional[float]:
    """
    Scan raw HTML for Indian price patterns like Rs.23,999 or Rs. 24,999.00
    Pick the most likely product price (typically 5-digit range for phones).
    """
    # Match both rupee symbol and Rs./INR patterns
    patterns = [
        r"₹\s*[\d,]+(?:\.\d{1,2})?",
        r"Rs\.?\s*[\d,]+(?:\.\d{1,2})?",
        r"INR\s*[\d,]+(?:\.\d{1,2})?",
    ]

    candidates = []
    for pattern in patterns:
        matches = re.findall(pattern, html)
        for m in matches:
            p = _clean_price(m)
            if p and 5_000 < p < 200_000:  # phone price range
                candidates.append(p)

    if candidates:
        # The selling price is typically the most-repeated reasonable price
        from collections import Counter
        most_common_price = Counter(candidates).most_common(1)[0][0]
        logger.info(
            "%s price found via regex fallback: Rs.%.2f", platform, most_common_price
        )
        return most_common_price

    logger.warning("Regex fallback found no valid prices for %s", platform)
    return None


def _llm_extract_price(html: str, platform: str) -> Optional[float]:
    """
    Use GROQ (Llama) to intelligently extract the price from a
    stripped-down text version of the page. This is the nuclear option
    when all CSS selectors and regex patterns fail.
    """
    if not GROQ_API_KEY:
        logger.warning("GROQ API key not set -- skipping LLM fallback")
        return None

    # Reduce HTML to visible text, truncated to ~3000 chars
    soup = BeautifulSoup(html, "lxml")
    text = soup.get_text(separator=" ", strip=True)[:3000]

    prompt = (
        f"The following is text extracted from a {platform} product page "
        f"for a Vivo V70 5G smartphone. Extract ONLY the current selling "
        f"price in Indian Rupees as a plain number (no commas, no Rs. symbol). "
        f"If you cannot determine the price, respond with 'UNKNOWN'.\n\n"
        f"Page text:\n{text}"
    )

    try:
        resp = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {GROQ_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": GROQ_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0,
                "max_tokens": 30,
            },
            timeout=30,
        )
        if resp.status_code == 200:
            answer = resp.json()["choices"][0]["message"]["content"].strip()
            logger.info("LLM raw answer for %s: %s", platform, answer)
            price = _clean_price(answer)
            if price and 5_000 < price < 200_000:
                logger.info(
                    "%s price via LLM extraction: Rs.%.2f", platform, price
                )
                return price
        else:
            logger.warning("GROQ API returned HTTP %d", resp.status_code)
    except requests.RequestException as exc:
        logger.warning("GROQ API call failed: %s", exc)

    logger.error(
        "LLM extraction failed for %s -- all fallbacks exhausted", platform
    )
    return None


# ================================================================
#  Public dispatcher
# ================================================================

def fetch_price(platform: str, url: str) -> Optional[float]:
    """
    Route to the correct extractor based on platform name.
    Returns the price as a float or None if extraction failed.
    """
    platform_lower = platform.lower()
    if "amazon" in platform_lower:
        return extract_amazon_price(url)
    elif "flipkart" in platform_lower:
        return extract_flipkart_price(url)
    else:
        logger.error("Unknown platform: %s", platform)
        return None
