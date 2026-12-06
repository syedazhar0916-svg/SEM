from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func

from database import get_db
from device_usage import DeviceUsage
from device_models import Device
from models import PowerOutage


router = APIRouter(
    prefix="/api/analytics",
    tags=["Analytics"]
)


# =====================================================
# IST TIME
# =====================================================

def ist_now():
    return datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).replace(tzinfo=None)


# =====================================================
# DEVICE-WISE SUMMARY
# =====================================================

@router.get("/devices")
def device_summary(
    db: Session = Depends(get_db)
):
    devices = (
        db.query(Device)
        .order_by(Device.id)
        .all()
    )

    result = []

    for device in devices:

        active_energy = 0.0
        if device.is_on and device.turned_on_at:
            now = ist_now()
            seconds_active = (now - device.turned_on_at).total_seconds()
            if seconds_active > 0:
                hours = seconds_active / 3600.0
                active_energy = (device.rated_power_w * hours) / 1000.0

        result.append({
            "device_id": device.id,
            "name": device.name,
            "device_type": device.device_type,
            "rated_power_w": device.rated_power_w,
            "is_on": device.is_on,
            "estimated_energy_kwh": round(
                device.estimated_energy_kwh + active_energy,
                6
            )
        })

    return {
        "success": True,
        "devices": result
    }


def get_device_breakdown(db: Session, start: datetime, end: datetime):
    records = (
        db.query(
            DeviceUsage.device_id,
            func.sum(DeviceUsage.estimated_energy_kwh).label("energy"),
            func.sum(DeviceUsage.runtime_hours).label("runtime")
        )
        .filter(
            DeviceUsage.turned_off_at >= start,
            DeviceUsage.turned_off_at < end
        )
        .group_by(DeviceUsage.device_id)
        .all()
    )

    result = []
    energy_map = {device_id: (energy or 0.0, runtime or 0.0) for device_id, energy, runtime in records}

    all_devices = db.query(Device).all()
    now = ist_now()

    for device in all_devices:
        energy, runtime = energy_map.get(device.id, (0.0, 0.0))
        
        # Add active session energy if device is currently on
        if device.is_on and device.turned_on_at:
            seconds_active = (now - device.turned_on_at).total_seconds()
            if seconds_active > 0:
                hours = seconds_active / 3600.0
                energy += (device.rated_power_w * hours) / 1000.0
                runtime += hours

        if energy > 0 or device.is_on:
            result.append({
                "device_id": device.id,
                "device_name": device.name,
                "energy_kwh": round(energy, 6),
                "runtime_hours": round(runtime, 6),
                "is_on": device.is_on
            })

    return result

# =====================================================
# DAILY DEVICE CONSUMPTION
# =====================================================

@router.get("/daily")
def daily_consumption(
    db: Session = Depends(get_db)
):
    today = ist_now().date()

    start = datetime.combine(
        today,
        datetime.min.time()
    )

    end = start + timedelta(days=1)

    result = get_device_breakdown(db, start, end)

    total = sum(
        item["energy_kwh"]
        for item in result
    )

    return {
        "success": True,
        "date": str(today),
        "total_estimated_energy_kwh": round(
            total,
            6
        ),
        "devices": result
    }


# =====================================================
# LAST 7 DAYS
# =====================================================

@router.get("/weekly")
def weekly_consumption(
    db: Session = Depends(get_db)
):
    today = ist_now().date()

    start = datetime.combine(
        today - timedelta(days=6),
        datetime.min.time()
    )

    end = datetime.combine(
        today + timedelta(days=1),
        datetime.min.time()
    )

    records = (
        db.query(
            func.date(
                DeviceUsage.turned_off_at
            ).label("date"),
            func.sum(
                DeviceUsage.estimated_energy_kwh
            ).label("energy")
        )
        .filter(
            DeviceUsage.turned_off_at >= start,
            DeviceUsage.turned_off_at < end
        )
        .group_by(
            func.date(
                DeviceUsage.turned_off_at
            )
        )
        .order_by(
            func.date(
                DeviceUsage.turned_off_at
            )
        )
        .all()
    )

    result = []

    for date, energy in records:

        result.append({
            "date": str(date),
            "energy_kwh": round(
                energy or 0,
                6
            )
        })

    total = sum(
        item["energy_kwh"]
        for item in result
    )

    return {
        "success": True,
        "period": "last_7_days",
        "total_estimated_energy_kwh": round(
            total,
            6
        ),
        "daily_consumption": result,
        "devices": get_device_breakdown(db, start, end)
    }


# =====================================================
# LAST 30 DAYS
# =====================================================

@router.get("/monthly")
def monthly_consumption(
    db: Session = Depends(get_db)
):
    today = ist_now().date()

    start = datetime.combine(
        today - timedelta(days=29),
        datetime.min.time()
    )

    end = datetime.combine(
        today + timedelta(days=1),
        datetime.min.time()
    )

    records = (
        db.query(
            func.date(
                DeviceUsage.turned_off_at
            ).label("date"),
            func.sum(
                DeviceUsage.estimated_energy_kwh
            ).label("energy")
        )
        .filter(
            DeviceUsage.turned_off_at >= start,
            DeviceUsage.turned_off_at < end
        )
        .group_by(
            func.date(
                DeviceUsage.turned_off_at
            )
        )
        .order_by(
            func.date(
                DeviceUsage.turned_off_at
            )
        )
        .all()
    )

    result = []

    for date, energy in records:

        result.append({
            "date": str(date),
            "energy_kwh": round(
                energy or 0,
                6
            )
        })

    total = sum(
        item["energy_kwh"]
        for item in result
    )

    return {
        "success": True,
        "period": "last_30_days",
        "total_estimated_energy_kwh": round(
            total,
            6
        ),
        "daily_consumption": result,
        "devices": get_device_breakdown(db, start, end)
    }

# =====================================================
# GRID OUTAGE ANALYTICS
# =====================================================

@router.get("/outages")
def get_outages(
    period: str = "monthly",
    db: Session = Depends(get_db)
):
    today = ist_now().date()
    
    if period == "daily":
        start = datetime.combine(today, datetime.min.time())
    elif period == "weekly":
        start = datetime.combine(today - timedelta(days=6), datetime.min.time())
    else: # monthly
        start = datetime.combine(today - timedelta(days=29), datetime.min.time())
    
    outages = (
        db.query(PowerOutage)
        .filter(PowerOutage.start_time >= start)
        .order_by(PowerOutage.start_time.desc())
        .all()
    )
    
    result = []
    total_duration_minutes = 0
    for out in outages:
        duration_minutes = None
        if out.end_time:
            duration_minutes = (out.end_time - out.start_time).total_seconds() / 60
            total_duration_minutes += duration_minutes
            
        result.append({
            "id": out.id,
            "start_time": out.start_time.isoformat(),
            "end_time": out.end_time.isoformat() if out.end_time else None,
            "duration_minutes": duration_minutes
        })
        
    return {
        "success": True,
        "period": period,
        "total_outages": len(outages),
        "total_downtime_minutes": round(total_duration_minutes, 1),
        "outages": result
    }