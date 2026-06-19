"""
CLI utility to view the current state of the price database
and manually test individual components.
"""

import argparse
import sys
from datetime import datetime, timezone

from models import Price, SessionLocal, init_db
from extractors import fetch_price
from notifier import send_price_drop_alert, send_status_report, send_target_price_alert
from config import PRODUCTS, TARGET_PRICE


def cmd_status(args):
    """Show current database state."""
    init_db()
    session = SessionLocal()

    records = session.query(Price).all()
    if not records:
        print("\nNo records in database yet. Run the agent first!\n")
        session.close()
        return

    print("\n" + "=" * 75)
    print("  PRICE TRACKER -- CURRENT STATUS")
    print("=" * 75)

    for r in records:
        checked = r.last_checked.strftime("%Y-%m-%d %H:%M UTC") if r.last_checked else "never"
        print(f"\n  Platform:       {r.platform}")
        print(f"  Product:        {r.product_name}")
        print(f"  Current Price:  Rs.{r.current_price:,.0f}" if r.current_price else "  Current Price:  N/A")
        print(f"  Lowest Ever:    Rs.{r.lowest_recorded_price:,.0f}" if r.lowest_recorded_price else "  Lowest Ever:    N/A")
        print(f"  Highest Ever:   Rs.{r.highest_recorded_price:,.0f}" if r.highest_recorded_price else "  Highest Ever:   N/A")
        if r.previous_price and r.current_price:
            diff = r.current_price - r.previous_price
            direction = "down" if diff < 0 else "up" if diff > 0 else "flat"
            print(f"  Last Change:    Rs.{abs(diff):,.0f} {direction}")
        print(f"  Last Checked:   {checked}")
        print(f"  URL:            {r.product_url}")

    print("\n" + "=" * 75)
    print(f"  Target Price: Rs.{TARGET_PRICE:,}")
    print("=" * 75 + "\n")
    session.close()


def cmd_test_extract(args):
    """Test price extraction for a specific platform."""
    platform = args.platform.capitalize()
    product = next(
        (p for p in PRODUCTS if p["platform"].lower() == platform.lower()),
        None,
    )
    if not product:
        print(f"No product configured for platform: {platform}")
        return

    print(f"\nTesting price extraction for {product['product_name']} on {platform}...")
    print(f"   URL: {product['product_url']}\n")

    price = fetch_price(platform, product["product_url"])

    if price:
        print(f"   Extracted Price: Rs.{price:,.2f}\n")
    else:
        print(f"   Failed to extract price. Check logs for details.\n")


def cmd_test_notify(args):
    """Send a test WhatsApp notification."""
    print("\nSending test WhatsApp notification...")

    success = send_price_drop_alert(
        platform="Test",
        product_name="Vivo V70 5G (TEST)",
        old_price=55999,
        new_price=53999,
        lowest_ever=53999,
        product_url="https://example.com",
    )

    if success:
        print("   Test notification sent! Check your WhatsApp.\n")
    else:
        print("   Failed to send. Check Twilio credentials.\n")


def cmd_reset(args):
    """Reset the database (delete all records)."""
    confirm = input("This will delete all tracked price data. Continue? (yes/no): ")
    if confirm.lower() != "yes":
        print("Cancelled.")
        return

    init_db()
    session = SessionLocal()
    deleted = session.query(Price).delete()
    session.commit()
    session.close()
    print(f"Deleted {deleted} record(s). Database reset.\n")


def main():
    parser = argparse.ArgumentParser(
        description="Price Tracker CLI Utility",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python cli.py status              Show current tracked prices
  python cli.py test-extract amazon Test Amazon price extraction
  python cli.py test-extract flipkart Test Flipkart price extraction
  python cli.py test-notify         Send a test WhatsApp message
  python cli.py reset               Clear the database
        """,
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # status
    subparsers.add_parser("status", help="Show current price database state")

    # test-extract
    te = subparsers.add_parser("test-extract", help="Test price extraction")
    te.add_argument("platform", choices=["amazon", "flipkart"], help="Platform to test")

    # test-notify
    subparsers.add_parser("test-notify", help="Send a test WhatsApp notification")

    # reset
    subparsers.add_parser("reset", help="Reset the price database")

    args = parser.parse_args()

    if args.command == "status":
        cmd_status(args)
    elif args.command == "test-extract":
        cmd_test_extract(args)
    elif args.command == "test-notify":
        cmd_test_notify(args)
    elif args.command == "reset":
        cmd_reset(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
