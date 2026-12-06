from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from database import get_db
from models import EnergyReading
from device_models import Device
from device_usage import DeviceUsage


router = APIRouter(
    prefix="/api/reports",
    tags=["Reports"]
)


# =====================================================
# IST
# =====================================================

def ist_now():
    return datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).replace(tzinfo=None)


# =====================================================
# REPORT DATA
# =====================================================

def build_report(
    db: Session,
    start: datetime,
    end: datetime
):

    # -------------------------------------------------
    # PZEM readings
    # -------------------------------------------------

    readings = (
        db.query(EnergyReading)
        .filter(
            EnergyReading.timestamp >= start,
            EnergyReading.timestamp < end
        )
        .order_by(
            EnergyReading.timestamp.asc()
        )
        .all()
    )

    # -------------------------------------------------
    # Device usage
    # -------------------------------------------------

    usage = (
        db.query(DeviceUsage)
        .filter(
            DeviceUsage.turned_off_at >= start,
            DeviceUsage.turned_off_at < end
        )
        .all()
    )

    # -------------------------------------------------
    # Measured PZEM energy
    # -------------------------------------------------

    if len(readings) >= 2:

        measured_energy = max(
            0.0,
            readings[-1].energy
            - readings[0].energy
        )

    else:
        measured_energy = 0.0

    # -------------------------------------------------
    # Device estimated energy
    # -------------------------------------------------

    estimated_energy = sum(
        item.estimated_energy_kwh
        for item in usage
    )

    # -------------------------------------------------
    # Runtime
    # -------------------------------------------------

    total_runtime = sum(
        item.runtime_hours
        for item in usage
    )

    # -------------------------------------------------
    # Peak power
    # -------------------------------------------------

    peak_power = 0.0

    peak_time = None

    for reading in readings:

        if reading.power > peak_power:

            peak_power = reading.power
            peak_time = reading.timestamp

    # -------------------------------------------------
    # Device-wise summary
    # -------------------------------------------------

    devices = (
        db.query(Device)
        .order_by(Device.id)
        .all()
    )

    device_summary = []

    for device in devices:

        device_usage = [
            item
            for item in usage
            if item.device_id == device.id
        ]

        device_energy = sum(
            item.estimated_energy_kwh
            for item in device_usage
        )

        device_runtime = sum(
            item.runtime_hours
            for item in device_usage
        )

        if device_usage:

            device_summary.append({
                "device_id": device.id,
                "name": device.name,
                "type": device.device_type,
                "rated_power_w":
                    device.rated_power_w,
                "runtime_hours":
                    round(device_runtime, 3),
                "estimated_energy_kwh":
                    round(device_energy, 6)
            })

    # -------------------------------------------------
    # Return report
    # -------------------------------------------------

    return {
        "period": {
            "start": start,
            "end": end
        },

        "energy": {
            "measured_pzem_kwh":
                round(measured_energy, 3),

            "estimated_device_kwh":
                round(estimated_energy, 3)
        },

        "usage": {
            "total_runtime_hours":
                round(total_runtime, 3),

            "reading_count":
                len(readings),

            "usage_sessions":
                len(usage)
        },

        "peak": {
            "power_w":
                round(peak_power, 2),

            "timestamp":
                peak_time
        },

        "devices":
            device_summary
    }


# =====================================================
# DAILY REPORT
# =====================================================

@router.get("/daily")
def daily_report(
    db: Session = Depends(get_db)
):

    now = ist_now()

    start = datetime.combine(
        now.date(),
        datetime.min.time()
    )

    end = start + timedelta(days=1)

    report = build_report(
        db,
        start,
        end
    )

    return {
        "success": True,
        "report_type": "daily",
        "report": report
    }


# =====================================================
# WEEKLY REPORT
# =====================================================

@router.get("/weekly")
def weekly_report(
    db: Session = Depends(get_db)
):

    now = ist_now()

    start = datetime.combine(
        now.date() - timedelta(days=6),
        datetime.min.time()
    )

    end = datetime.combine(
        now.date() + timedelta(days=1),
        datetime.min.time()
    )

    report = build_report(
        db,
        start,
        end
    )

    return {
        "success": True,
        "report_type": "weekly",
        "report": report
    }


# =====================================================
# MONTHLY REPORT
# =====================================================

@router.get("/monthly")
def monthly_report(
    db: Session = Depends(get_db)
):

    now = ist_now()

    start = datetime(
        now.year,
        now.month,
        1
    )

    if now.month == 12:

        end = datetime(
            now.year + 1,
            1,
            1
        )

    else:

        end = datetime(
            now.year,
            now.month + 1,
            1
        )

    report = build_report(
        db,
        start,
        end
    )

    return {
        "success": True,
        "report_type": "monthly",
        "report": report
    }


# =====================================================
# CUSTOM REPORT
# =====================================================

@router.get("/custom")
def custom_report(
    start_date: str = Query(
        ...,
        description="YYYY-MM-DD"
    ),
    end_date: str = Query(
        ...,
        description="YYYY-MM-DD"
    ),
    db: Session = Depends(get_db)
):

    start = datetime.strptime(
        start_date,
        "%Y-%m-%d"
    )

    end = (
        datetime.strptime(
            end_date,
            "%Y-%m-%d"
        )
        + timedelta(days=1)
    )

    report = build_report(
        db,
        start,
        end
    )

    return {
        "success": True,
        "report_type": "custom",
        "report": report
    }