from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func

from database import get_db
from models import EnergyReading
from device_models import Device
from device_usage import DeviceUsage


router = APIRouter(
    prefix="/api/dashboard",
    tags=["Dashboard"]
)


# =====================================================
# IST TIME
# =====================================================

def ist_now():
    return datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).replace(tzinfo=None)


# =====================================================
# DASHBOARD SUMMARY
# =====================================================

@router.get("/summary")
def dashboard_summary(
    db: Session = Depends(get_db)
):

    now = ist_now()

    today = now.date()

    start_of_day = datetime.combine(
        today,
        datetime.min.time()
    )

    end_of_day = start_of_day + timedelta(days=1)

    # =================================================
    # LATEST PZEM READING
    # =================================================

    latest_reading = (
        db.query(EnergyReading)
        .order_by(
            EnergyReading.timestamp.desc()
        )
        .first()
    )

    # -------------------------------------------------
    # OFFLINE CHECK & AUTO OUTAGE TRACKING
    # -------------------------------------------------
    is_online = False
    now_ist = ist_now()
    
    if latest_reading and latest_reading.timestamp:
        # If the reading is within the last 15 seconds, we consider it online
        time_diff = (now_ist - latest_reading.timestamp).total_seconds()
        if time_diff <= 15:
            is_online = True

    # Get active outage
    from models import PowerOutage
    active_outage = db.query(PowerOutage).filter(PowerOutage.end_time == None).first()

    if not is_online:
        if not active_outage and latest_reading and latest_reading.timestamp:
            # Device went offline without reporting a voltage drop!
            # Auto-create an outage starting from the last known reading.
            new_outage = PowerOutage(start_time=latest_reading.timestamp)
            db.add(new_outage)
            
            # FORCE ALL DEVICES OFF
            active_devices_db = db.query(Device).filter(Device.is_on == True).all()
            for d in active_devices_db:
                if d.turned_on_at:
                    runtime_seconds = (latest_reading.timestamp - d.turned_on_at).total_seconds()
                    if runtime_seconds < 0: runtime_seconds = 0
                    runtime_hours = runtime_seconds / 3600
                    estimated_energy = d.rated_power_w * runtime_hours / 1000
                    usage = DeviceUsage(
                        device_id=d.id,
                        turned_on_at=d.turned_on_at,
                        turned_off_at=latest_reading.timestamp,
                        runtime_hours=runtime_hours,
                        estimated_energy_kwh=estimated_energy,
                        rated_power_w=d.rated_power_w
                    )
                    db.add(usage)
                    d.estimated_energy_kwh += estimated_energy
                d.is_on = False
                d.turned_on_at = None
            db.commit()
    else:
        # Device is online. Close any active outage (if voltage is normal).
        # (Note: voltage < 100 is also an outage, which is handled in POST /api/energy, 
        # but if we are online and voltage is fine, close it.)
        if active_outage and latest_reading.voltage >= 100:
            active_outage.end_time = now_ist
            db.commit()

    # =================================================
    # TODAY'S DEVICE ESTIMATED CONSUMPTION
    # =================================================

    today_records = (
        db.query(DeviceUsage)
        .filter(
            DeviceUsage.turned_off_at >= start_of_day,
            DeviceUsage.turned_off_at < end_of_day
        )
        .all()
    )

    today_estimated_energy = sum(
        record.estimated_energy_kwh
        for record in today_records
    )

    # =================================================
    # ACTIVE DEVICES
    # =================================================

    active_devices = (
        db.query(Device)
        .filter(Device.is_on == True)
        .all()
    )
    
    # -------------------------------------------------
    # COMPUTE REALTIME ACTIVE SESSION USAGE
    # -------------------------------------------------
    
    active_energy_kwh = 0.0
    for device in active_devices:
        if device.turned_on_at:
            seconds_active = (now - device.turned_on_at).total_seconds()
            if seconds_active > 0:
                hours_active = seconds_active / 3600.0
                active_energy_kwh += (device.rated_power_w * hours_active) / 1000.0
                
    today_estimated_energy += active_energy_kwh

    # =================================================
    # TOTAL DEVICE CONSUMPTION
    # =================================================

    total_device_energy = (
        db.query(
            func.sum(
                Device.estimated_energy_kwh
            )
        )
        .scalar()
    )

    total_device_energy = (
        total_device_energy or 0.0
    ) + active_energy_kwh

    # =================================================
    # TODAY'S PEAK ESTIMATED DEVICE POWER
    # =================================================

    peak_power = 0.0

    for record in today_records:

        if record.rated_power_w > peak_power:
            peak_power = record.rated_power_w

    # =================================================
    # RESPONSE
    # =================================================

    return {
        "success": True,

        # ---------------------------------------------
        # CURRENT ENERGY
        # ---------------------------------------------

        "current": {
            "voltage": (
                latest_reading.voltage
                if is_online else 0.0
            ),

            "current": (
                latest_reading.current
                if is_online else 0.0
            ),

            "power": (
                latest_reading.power
                if is_online else 0.0
            ),

            "frequency": (
                latest_reading.frequency
                if is_online else 0.0
            ),

            "power_factor": (
                latest_reading.power_factor
                if is_online else 0.0
            ),

            "energy": (
                latest_reading.energy
                if latest_reading else 0.0
            ),

            "timestamp": (
                latest_reading.timestamp
                if latest_reading else None
            )
        },

        # ---------------------------------------------
        # DEVICE SUMMARY
        # ---------------------------------------------

        "devices": {
            "total": db.query(Device).count(),

            "active": len(active_devices),

            "active_devices": [
                {
                    "id": device.id,
                    "name": device.name,
                    "type": device.device_type,
                    "rated_power_w":
                        device.rated_power_w
                }

                for device in active_devices
            ]
        },

        # ---------------------------------------------
        # CONSUMPTION
        # ---------------------------------------------

        "consumption": {
            "today_estimated_kwh":
                round(
                    today_estimated_energy,
                    6
                ),

            "total_device_estimated_kwh":
                round(
                    total_device_energy,
                    6
                ),

            "today_peak_device_power_w":
                round(
                    peak_power,
                    2
                )
        }
    }


# =====================================================
# LIVE TIME-SERIES GRAPH DATA
# =====================================================

@router.get("/live-graph")
def live_graph(
    db: Session = Depends(get_db)
):
    # Fetch the last 30 readings
    readings = (
        db.query(EnergyReading)
        .order_by(EnergyReading.timestamp.desc())
        .limit(30)
        .all()
    )

    # Reverse to chronological order (oldest first)
    readings.reverse()

    data = []
    for r in readings:
        data.append({
            "timestamp": r.timestamp.strftime("%H:%M:%S") if r.timestamp else "",
            "power": round(r.power, 2),
            "voltage": round(r.voltage, 2)
        })

    # If the latest reading is older than 15 seconds, append a 0-point to show it's offline
    now = ist_now()
    if readings and readings[-1].timestamp:
        time_diff = (now - readings[-1].timestamp).total_seconds()
        if time_diff > 15:
            data.append({
                "timestamp": now.strftime("%H:%M:%S"),
                "power": 0.0,
                "voltage": 0.0
            })

    return {
        "success": True,
        "data": data
    }