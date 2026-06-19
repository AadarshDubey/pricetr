"""
Core agent logic -- the main run-loop for the Price Tracker.

On each invocation the agent:
  1. Initialises the database (idempotent).
  2. Iterates over every product in config.PRODUCTS.
  3. Fetches the live price via ScraperAPI + extractors.
  4. Compares against stored state in SQLite.
  5. Triggers WhatsApp alerts on price drops or target hits.
  6. Updates the database.
  7. Terminates until next cron trigger.
"""

import logging
import sys
from datetime import datetime, timezone

from config import PRODUCTS, TARGET_PRICE
from extractors import fetch_price
from models import Price, SessionLocal, init_db
from notifier import (
    send_error_alert,
    send_price_drop_alert,
    send_status_report,
    send_target_price_alert,
)

# --- Logging (ASCII-safe format for Windows cp1252 compatibility) ---
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)-28s | %(levelname)-7s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("price_tracker.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger("price_tracker.agent")


def run() -> None:
    """Execute one full tracking cycle."""

    logger.info("=" * 60)
    logger.info("Price Tracker Agent -- starting run")
    logger.info("=" * 60)

    # -- Step 1: Ensure DB tables exist --
    init_db()
    session = SessionLocal()

    errors: list[str] = []
    summary_lines: list[str] = []

    try:
        for product in PRODUCTS:
            platform = product["platform"]
            name = product["product_name"]
            url = product["product_url"]

            logger.info("--- Checking %s on %s ---", name, platform)

            # -- Step 2: Fetch live price --
            new_price = fetch_price(platform, url)

            if new_price is None:
                msg = (
                    f"FAILED to extract price for {name} on "
                    f"{platform}. Selectors may be stale."
                )
                logger.error(msg)
                errors.append(msg)
                # DO NOT update the DB with None -- preserves last-known price
                continue

            logger.info(
                "Fetched price for %s on %s: Rs.%.2f", name, platform, new_price
            )

            # -- Step 3: Load or create DB record --
            record = (
                session.query(Price)
                .filter_by(platform=platform, product_name=name)
                .first()
            )

            if record is None:
                # First time seeing this product
                record = Price(
                    platform=platform,
                    product_name=name,
                    product_url=url,
                    current_price=new_price,
                    previous_price=None,
                    lowest_recorded_price=new_price,
                    highest_recorded_price=new_price,
                )
                session.add(record)
                logger.info(
                    "New product record created: %s on %s @ Rs.%.2f",
                    name,
                    platform,
                    new_price,
                )
                summary_lines.append(
                    f"NEW {platform}: {name} -- Rs.{new_price:,.0f} (first check)"
                )
            else:
                old_price = record.current_price

                # -- Step 4: Compare prices --
                if old_price is not None:
                    if new_price < old_price:
                        # PRICE DROPPED
                        drop = old_price - new_price
                        logger.info(
                            "PRICE DROP on %s (%s): Rs.%.0f -> Rs.%.0f (down Rs.%.0f)",
                            platform,
                            name,
                            old_price,
                            new_price,
                            drop,
                        )

                        send_price_drop_alert(
                            platform=platform,
                            product_name=name,
                            old_price=old_price,
                            new_price=new_price,
                            lowest_ever=record.lowest_recorded_price or new_price,
                            product_url=url,
                        )

                        summary_lines.append(
                            f"DROP {platform}: {name} -- "
                            f"Rs.{old_price:,.0f} -> Rs.{new_price:,.0f} "
                            f"(down Rs.{drop:,.0f})"
                        )

                    elif new_price > old_price:
                        increase = new_price - old_price
                        logger.info(
                            "Price increased on %s (%s): Rs.%.0f -> Rs.%.0f (up Rs.%.0f)",
                            platform,
                            name,
                            old_price,
                            new_price,
                            increase,
                        )
                        summary_lines.append(
                            f"UP {platform}: {name} -- "
                            f"Rs.{old_price:,.0f} -> Rs.{new_price:,.0f} "
                            f"(up Rs.{increase:,.0f})"
                        )

                    else:
                        logger.info(
                            "No change on %s (%s): Rs.%.0f",
                            platform,
                            name,
                            new_price,
                        )
                        summary_lines.append(
                            f"SAME {platform}: {name} -- Rs.{new_price:,.0f} (no change)"
                        )

                # -- Step 5: Check target price threshold --
                if new_price <= TARGET_PRICE:
                    logger.info(
                        "TARGET HIT on %s (%s): Rs.%.0f <= Rs.%.0f",
                        platform,
                        name,
                        new_price,
                        TARGET_PRICE,
                    )
                    send_target_price_alert(
                        platform=platform,
                        product_name=name,
                        current_price=new_price,
                        target_price=TARGET_PRICE,
                        product_url=url,
                    )

                # -- Step 6: Update DB record --
                record.previous_price = old_price
                record.current_price = new_price
                record.last_checked = datetime.now(timezone.utc)

                if (
                    record.lowest_recorded_price is None
                    or new_price < record.lowest_recorded_price
                ):
                    record.lowest_recorded_price = new_price

                if (
                    record.highest_recorded_price is None
                    or new_price > record.highest_recorded_price
                ):
                    record.highest_recorded_price = new_price

            session.commit()
            logger.info("Database updated for %s on %s", name, platform)

        # -- Error notifications --
        if errors:
            send_error_alert("\n".join(errors))

        # -- Log final summary --
        logger.info("--- Run Summary ---")
        for line in summary_lines:
            logger.info(line)

    except Exception as exc:
        logger.exception("Unhandled error in agent run: %s", exc)
        session.rollback()
        send_error_alert(f"Unhandled error: {exc}")
    finally:
        session.close()

    logger.info("=" * 60)
    logger.info("Price Tracker Agent -- run complete")
    logger.info("=" * 60)


if __name__ == "__main__":
    run()
