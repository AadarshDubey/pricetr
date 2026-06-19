"""
WhatsApp notification layer using Twilio.

Sends formatted price-drop alerts and target-price-hit alerts
to the configured WhatsApp number.
"""

import logging

from twilio.rest import Client

from config import (
    MY_WHATSAPP_NUMBER,
    TWILIO_ACCOUNT_SID,
    TWILIO_AUTH_TOKEN,
    TWILIO_FROM_NUMBER,
)

logger = logging.getLogger("price_tracker.notifier")


def _get_twilio_client() -> Client:
    """Lazily create and return a Twilio REST client."""
    return Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)


def send_price_drop_alert(
    platform: str,
    product_name: str,
    old_price: float,
    new_price: float,
    lowest_ever: float,
    product_url: str,
) -> bool:
    """
    Send a WhatsApp message when a price drop is detected.
    Returns True if the message was sent successfully.
    """
    drop_amount = old_price - new_price
    drop_pct = (drop_amount / old_price) * 100 if old_price else 0

    is_all_time_low = new_price <= lowest_ever

    body = (
        f"🔻 *PRICE DROP ALERT* 🔻\n\n"
        f"📱 *{product_name}*\n"
        f"🏪 Platform: *{platform}*\n\n"
        f"💰 Old Price: ₹{old_price:,.0f}\n"
        f"🎯 New Price: *₹{new_price:,.0f}*\n"
        f"📉 Drop: ₹{drop_amount:,.0f} ({drop_pct:.1f}%)\n"
    )

    if is_all_time_low:
        body += f"\n🏆 *ALL-TIME LOW PRICE!*\n"

    body += f"\n🔗 {product_url}\n"
    body += f"\n_Tracked by PriceTracker Agent_ 🤖"

    return _send_whatsapp(body)


def send_target_price_alert(
    platform: str,
    product_name: str,
    current_price: float,
    target_price: float,
    product_url: str,
) -> bool:
    """
    Send a WhatsApp message when the price hits the target threshold.
    """
    body = (
        f"🎯 *TARGET PRICE HIT!* 🎯\n\n"
        f"📱 *{product_name}*\n"
        f"🏪 Platform: *{platform}*\n\n"
        f"💰 Current Price: *₹{current_price:,.0f}*\n"
        f"🎯 Your Target: ₹{target_price:,.0f}\n\n"
        f"⚡ The price is at or below your target!\n"
        f"🔗 {product_url}\n"
        f"\n_Tracked by PriceTracker Agent_ 🤖"
    )

    return _send_whatsapp(body)


def send_status_report(summary: str) -> bool:
    """
    Send a daily/periodic summary of all tracked prices.
    """
    body = (
        f"📊 *Price Tracker Status Report* 📊\n\n"
        f"{summary}\n"
        f"\n_Tracked by PriceTracker Agent_ 🤖"
    )
    return _send_whatsapp(body)


def send_error_alert(error_msg: str) -> bool:
    """
    Notify about extraction failures so the user can investigate.
    """
    body = (
        f"⚠️ *Price Tracker Error* ⚠️\n\n"
        f"{error_msg}\n"
        f"\n_Please check the agent logs for details._"
    )
    return _send_whatsapp(body)


def _send_whatsapp(body: str) -> bool:
    """
    Low-level send via Twilio. Returns True on success.
    """
    if not all([TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, MY_WHATSAPP_NUMBER]):
        logger.error(
            "Twilio credentials or destination number not configured — "
            "skipping WhatsApp notification."
        )
        return False

    try:
        client = _get_twilio_client()
        message = client.messages.create(
            body=body,
            from_=TWILIO_FROM_NUMBER,
            to=MY_WHATSAPP_NUMBER,
        )
        logger.info(
            "WhatsApp message sent successfully (SID: %s)", message.sid
        )
        return True
    except Exception as exc:
        logger.error("Failed to send WhatsApp message: %s", exc)
        return False
