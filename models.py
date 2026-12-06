from sqlalchemy import Column, Integer, Float, Boolean, DateTime
from datetime import datetime
from zoneinfo import ZoneInfo

from database import Base


class EnergyReading(Base):
    __tablename__ = "energy_readings"

    # Primary key
    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    # PZEM measurements
    voltage = Column(Float, nullable=False)
    current = Column(Float, nullable=False)
    power = Column(Float, nullable=False)
    energy = Column(Float, nullable=False)
    frequency = Column(Float, nullable=False)
    power_factor = Column(Float, nullable=False)

    # Appliance states
    bulb = Column(Boolean, default=False)
    fan = Column(Boolean, default=False)
    socket = Column(Boolean, default=False)

    # Time of reading
    timestamp = Column(
    DateTime,
    default=lambda: datetime.now(
        ZoneInfo("Asia/Kolkata")
    ),
    nullable=False
)

class PowerOutage(Base):
    __tablename__ = "power_outages"

    id = Column(Integer, primary_key=True, index=True)
    start_time = Column(DateTime, nullable=False, default=lambda: datetime.now(ZoneInfo("Asia/Kolkata")))
    end_time = Column(DateTime, nullable=True)