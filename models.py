"""
Database models & session factory for the Price Tracker.

Uses SQLAlchemy 2.0 ORM style. The schema stores one row per
platform-product combination and is updated in-place on each run.
Migrating to PostgreSQL later only requires changing DATABASE_URL.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    DateTime,
    Float,
    String,
    create_engine,
    event,
)
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from config import DATABASE_URL


# ─── Base class (SQLAlchemy 2.0 style) ───────────────────────
class Base(DeclarativeBase):
    pass


class Price(Base):
    """Tracks the latest and historical-low price for a product on a platform."""

    __tablename__ = "prices"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    platform = Column(String, nullable=False)          # 'Amazon' | 'Flipkart'
    product_name = Column(String, nullable=False)
    product_url = Column(String, nullable=False)
    current_price = Column(Float, nullable=True)       # latest fetched price
    previous_price = Column(Float, nullable=True)      # price from the run before
    lowest_recorded_price = Column(Float, nullable=True)
    highest_recorded_price = Column(Float, nullable=True)
    last_checked = Column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
    created_at = Column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )

    def __repr__(self) -> str:
        return (
            f"<Price(platform={self.platform!r}, "
            f"product={self.product_name!r}, "
            f"current=₹{self.current_price}, "
            f"lowest=₹{self.lowest_recorded_price})>"
        )


# ─── Engine & Session ────────────────────────────────────────
engine = create_engine(DATABASE_URL, echo=False)


# Enable WAL mode for SQLite (better concurrent read/write)
@event.listens_for(engine, "connect")
def _set_sqlite_pragma(dbapi_conn, connection_record):
    if DATABASE_URL.startswith("sqlite"):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.close()


SessionLocal = sessionmaker(bind=engine)


def init_db() -> None:
    """Create all tables if they don't exist yet."""
    Base.metadata.create_all(bind=engine)
