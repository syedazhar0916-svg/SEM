from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime
from datetime import datetime
from zoneinfo import ZoneInfo

from database import Base


# =====================================================
# IST TIME HELPER
# =====================================================

def ist_now():
    """
    Returns current Indian Standard Time (IST)
    as a naive datetime for SQLite compatibility.
    """
    return datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).replace(tzinfo=None)


# =====================================================
# DEVICE MODEL
# =====================================================

class Device(Base):
    __tablename__ = "devices"

    # -------------------------------------------------
    # PRIMARY KEY
    # -------------------------------------------------

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    # -------------------------------------------------
    # DEVICE INFORMATION
    # -------------------------------------------------

    name = Column(
        String(100),
        nullable=False
    )

    device_type = Column(
        String(50),
        nullable=False
    )

    # Rated / estimated power consumption
    # Example:
    # Bulb = 40 W
    # Fan  = 70 W
    # Socket = 100 W
    rated_power_w = Column(
        Float,
        nullable=False,
        default=0.0
    )

    # Physical relay associated with device
    relay_number = Column(
        Integer,
        nullable=True
    )

    # -------------------------------------------------
    # DEVICE STATE
    # -------------------------------------------------

    is_on = Column(
        Boolean,
        default=False,
        nullable=False
    )

    # Timestamp when device was switched ON
    turned_on_at = Column(
        DateTime,
        nullable=True
    )

    # -------------------------------------------------
    # ESTIMATED ENERGY
    # -------------------------------------------------

    estimated_energy_kwh = Column(
        Float,
        default=0.0,
        nullable=False
    )

    # -------------------------------------------------
    # CREATION TIME
    # -------------------------------------------------

    created_at = Column(
        DateTime,
        default=ist_now,
        nullable=False
    )

    # -------------------------------------------------
    # AUTO MODE (SCHEDULE)
    # -------------------------------------------------

    auto_mode_enabled = Column(
        Boolean,
        default=False,
        nullable=False
    )

    auto_start_time = Column(
        String(5),
        nullable=True
    )

    auto_end_time = Column(
        String(5),
        nullable=True
    )