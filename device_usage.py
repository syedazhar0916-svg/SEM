from sqlalchemy import Column, Integer, Float, DateTime, ForeignKey
from datetime import datetime
from zoneinfo import ZoneInfo

from database import Base


# =====================================================
# IST TIME HELPER
# =====================================================

def ist_now():
    return datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).replace(tzinfo=None)


# =====================================================
# DEVICE USAGE HISTORY
# =====================================================

class DeviceUsage(Base):
    __tablename__ = "device_usage"

    # -------------------------------------------------
    # PRIMARY KEY
    # -------------------------------------------------

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    # -------------------------------------------------
    # DEVICE
    # -------------------------------------------------

    device_id = Column(
        Integer,
        ForeignKey("devices.id"),
        nullable=False,
        index=True
    )

    # -------------------------------------------------
    # USAGE SESSION
    # -------------------------------------------------

    turned_on_at = Column(
        DateTime,
        nullable=False
    )

    turned_off_at = Column(
        DateTime,
        nullable=False
    )

    # Runtime in hours
    runtime_hours = Column(
        Float,
        nullable=False
    )

    # Estimated consumption for this session
    estimated_energy_kwh = Column(
        Float,
        nullable=False
    )

    # -------------------------------------------------
    # DEVICE POWER AT TIME OF USAGE
    # -------------------------------------------------

    rated_power_w = Column(
        Float,
        nullable=False
    )

    # -------------------------------------------------
    # RECORD CREATION TIME
    # -------------------------------------------------

    created_at = Column(
        DateTime,
        default=ist_now,
        nullable=False
    )