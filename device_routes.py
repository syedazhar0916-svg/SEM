from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from database import get_db
from device_models import Device
from device_usage import DeviceUsage


# =====================================================
# ROUTER
# =====================================================

router = APIRouter(
    prefix="/api/devices",
    tags=["Devices"]
)


# =====================================================
# IST TIME HELPER
# =====================================================

def ist_now():
    """
    Returns current IST as a naive datetime.

    SQLite DateTime columns are stored without timezone
    information, so we keep both timestamps consistent.
    """

    return datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).replace(tzinfo=None)


# =====================================================
# REQUEST SCHEMAS
# =====================================================

class DeviceCreate(BaseModel):
    name: str
    device_type: str
    rated_power_w: float
    relay_number: int | None = None


class DeviceUpdate(BaseModel):
    name: str | None = None
    device_type: str | None = None
    rated_power_w: float | None = None
    relay_number: int | None = None
    auto_mode_enabled: bool | None = None
    auto_start_time: str | None = None
    auto_end_time: str | None = None


class DeviceControl(BaseModel):
    state: bool


# =====================================================
# ADD DEVICE
# =====================================================

@router.post("")
def add_device(
    data: DeviceCreate,
    db: Session = Depends(get_db)
):

    # ---------------------------------------------
    # Validate power
    # ---------------------------------------------

    if data.rated_power_w < 0:
        raise HTTPException(
            status_code=400,
            detail="Rated power cannot be negative"
        )

    # ---------------------------------------------
    # Create device
    # ---------------------------------------------

    device = Device(
        name=data.name,
        device_type=data.device_type,
        rated_power_w=data.rated_power_w,
        relay_number=data.relay_number,
        is_on=False,
        turned_on_at=None,
        estimated_energy_kwh=0.0
    )

    db.add(device)
    db.commit()
    db.refresh(device)

    return {
        "success": True,
        "message": "Device added successfully",
        "device": {
            "id": device.id,
            "name": device.name,
            "device_type": device.device_type,
            "rated_power_w": device.rated_power_w,
            "relay_number": device.relay_number,
            "is_on": device.is_on,
            "estimated_energy_kwh": device.estimated_energy_kwh,
            "created_at": device.created_at
        }
    }


# =====================================================
# GET ALL DEVICES
# =====================================================

@router.get("")
def get_devices(
    db: Session = Depends(get_db)
):

    devices = (
        db.query(Device)
        .order_by(Device.id)
        .all()
    )

    return {
        "success": True,
        "count": len(devices),

        "devices": [
            {
                "id": device.id,
                "name": device.name,
                "device_type": device.device_type,
                "rated_power_w": device.rated_power_w,
                "relay_number": device.relay_number,
                "is_on": device.is_on,
                "turned_on_at": device.turned_on_at,
                "estimated_energy_kwh":
                    device.estimated_energy_kwh,
                "created_at":
                    device.created_at,
                "auto_mode_enabled": device.auto_mode_enabled,
                "auto_start_time": device.auto_start_time,
                "auto_end_time": device.auto_end_time
            }

            for device in devices
        ]
    }


# =====================================================
# GET SINGLE DEVICE
# =====================================================

@router.get("/{device_id}")
def get_device(
    device_id: int,
    db: Session = Depends(get_db)
):

    device = (
        db.query(Device)
        .filter(Device.id == device_id)
        .first()
    )

    if device is None:
        raise HTTPException(
            status_code=404,
            detail="Device not found"
        )

    return {
        "success": True,

        "device": {
            "id": device.id,
            "name": device.name,
            "device_type": device.device_type,
            "rated_power_w": device.rated_power_w,
            "relay_number": device.relay_number,
            "is_on": device.is_on,
            "turned_on_at": device.turned_on_at,
            "estimated_energy_kwh":
                device.estimated_energy_kwh,
            "created_at":
                device.created_at,
            "auto_mode_enabled": device.auto_mode_enabled,
            "auto_start_time": device.auto_start_time,
            "auto_end_time": device.auto_end_time
        }
    }


# =====================================================
# UPDATE DEVICE
# =====================================================

@router.put("/{device_id}")
def update_device(
    device_id: int,
    data: DeviceUpdate,
    db: Session = Depends(get_db)
):

    device = (
        db.query(Device)
        .filter(Device.id == device_id)
        .first()
    )

    if device is None:
        raise HTTPException(
            status_code=404,
            detail="Device not found"
        )

    # ---------------------------------------------
    # Update name
    # ---------------------------------------------

    if data.name is not None:
        device.name = data.name

    # ---------------------------------------------
    # Update type
    # ---------------------------------------------

    if data.device_type is not None:
        device.device_type = data.device_type

    # ---------------------------------------------
    # Update rated power
    # ---------------------------------------------

    if data.rated_power_w is not None:

        if data.rated_power_w < 0:
            raise HTTPException(
                status_code=400,
                detail="Rated power cannot be negative"
            )

        device.rated_power_w = data.rated_power_w

    # ---------------------------------------------
    # Update relay
    # ---------------------------------------------

    if data.relay_number is not None:
        device.relay_number = data.relay_number

    # ---------------------------------------------
    # Update auto mode schedule
    # ---------------------------------------------

    if data.auto_mode_enabled is not None:
        device.auto_mode_enabled = data.auto_mode_enabled
    if data.auto_start_time is not None:
        device.auto_start_time = data.auto_start_time
    if data.auto_end_time is not None:
        device.auto_end_time = data.auto_end_time

    db.commit()
    db.refresh(device)

    return {
        "success": True,
        "message": "Device updated successfully",

        "device": {
            "id": device.id,
            "name": device.name,
            "device_type": device.device_type,
            "rated_power_w": device.rated_power_w,
            "relay_number": device.relay_number,
            "is_on": device.is_on,
            "turned_on_at": device.turned_on_at,
            "estimated_energy_kwh":
                device.estimated_energy_kwh,
            "auto_mode_enabled": device.auto_mode_enabled,
            "auto_start_time": device.auto_start_time,
            "auto_end_time": device.auto_end_time
        }
    }


# =====================================================
# DELETE DEVICE
# =====================================================

@router.delete("/{device_id}")
def delete_device(
    device_id: int,
    db: Session = Depends(get_db)
):

    device = (
        db.query(Device)
        .filter(Device.id == device_id)
        .first()
    )

    if device is None:
        raise HTTPException(
            status_code=404,
            detail="Device not found"
        )

    # ---------------------------------------------
    # Safety: device must be OFF
    # ---------------------------------------------

    if device.is_on:
        raise HTTPException(
            status_code=400,
            detail="Turn the device OFF before deleting it"
        )

    db.delete(device)
    db.commit()

    return {
        "success": True,
        "message": "Device deleted successfully",
        "device_id": device_id
    }


# =====================================================
# CONTROL DEVICE
# =====================================================

@router.post("/{device_id}/control")
def control_device(
    device_id: int,
    data: DeviceControl,
    db: Session = Depends(get_db)
):

    # ---------------------------------------------
    # Find device
    # ---------------------------------------------

    device = (
        db.query(Device)
        .filter(Device.id == device_id)
        .first()
    )

    if device is None:
        raise HTTPException(
            status_code=404,
            detail="Device not found"
        )

    # =================================================
    # TURN ON
    # =================================================

    if data.state and not device.is_on:

        now = ist_now()

        device.is_on = True

        device.turned_on_at = now

        db.commit()
        db.refresh(device)

        return {
            "success": True,
            "message": "Device turned ON",
            "device_id": device.id,
            "is_on": True,
            "turned_on_at": device.turned_on_at
        }

    # =================================================
    # TURN OFF
    # =================================================

    elif not data.state and device.is_on:

        now = ist_now()

        # ---------------------------------------------
        # Safety check
        # ---------------------------------------------

        if device.turned_on_at is None:

            device.is_on = False

            db.commit()
            db.refresh(device)

            return {
                "success": True,
                "message": "Device turned OFF",
                "device_id": device.id,
                "is_on": False,
                "runtime_hours": 0.0,
                "estimated_energy_kwh": 0.0,
                "total_estimated_energy_kwh":
                    device.estimated_energy_kwh,
                "turned_off_at": now
            }

        # ---------------------------------------------
        # Calculate runtime
        # ---------------------------------------------

        runtime_seconds = (
            now - device.turned_on_at
        ).total_seconds()

        # Prevent negative runtime
        if runtime_seconds < 0:
            runtime_seconds = 0

        runtime_hours = (
            runtime_seconds / 3600
        )

        # ---------------------------------------------
        # Calculate estimated energy
        # ---------------------------------------------

        estimated_energy = (
            device.rated_power_w *
            runtime_hours /
            1000
        )

        usage = DeviceUsage(
            device_id=device.id,
            turned_on_at=device.turned_on_at,
            turned_off_at=now,
            runtime_hours=runtime_hours,
            estimated_energy_kwh=estimated_energy,
            rated_power_w=device.rated_power_w
        )

        db.add(usage)

        # ---------------------------------------------
        # Add to accumulated consumption
        # ---------------------------------------------

        device.estimated_energy_kwh += (
            estimated_energy
        )

        # ---------------------------------------------
        # Turn device OFF
        # ---------------------------------------------

        device.is_on = False

        device.turned_on_at = None

        db.commit()
        db.refresh(device)

        return {
            "success": True,
            "message": "Device turned OFF",

            "device_id": device.id,

            "is_on": False,

            "runtime_hours": round(
                runtime_hours,
                4
            ),

            "estimated_energy_kwh": round(
                estimated_energy,
                6
            ),

            "total_estimated_energy_kwh":
                round(
                    device.estimated_energy_kwh,
                    6
                ),

            "turned_off_at": now
        }

    # =================================================
    # SAME STATE
    # =================================================

    else:

        return {
            "success": True,

            "message": (
                "Device is already ON"
                if device.is_on
                else "Device is already OFF"
            ),

            "device_id": device.id,

            "is_on": device.is_on,

            "turned_on_at":
                device.turned_on_at,

            "estimated_energy_kwh":
                device.estimated_energy_kwh
        }

# =====================================================
# DEVICE USAGE HISTORY
# =====================================================

@router.get("/{device_id}/usage")
def get_device_usage(
    device_id: int,
    db: Session = Depends(get_db)
):
    # ---------------------------------------------
    # Check device
    # ---------------------------------------------

    device = (
        db.query(Device)
        .filter(Device.id == device_id)
        .first()
    )

    if device is None:
        raise HTTPException(
            status_code=404,
            detail="Device not found"
        )

    # ---------------------------------------------
    # Get usage records
    # ---------------------------------------------

    usage_records = (
        db.query(DeviceUsage)
        .filter(
            DeviceUsage.device_id == device_id
        )
        .order_by(
            DeviceUsage.turned_on_at.desc()
        )
        .all()
    )

    # ---------------------------------------------
    # Response
    # ---------------------------------------------

    return {
        "success": True,

        "device": {
            "id": device.id,
            "name": device.name,
            "device_type": device.device_type,
            "rated_power_w": device.rated_power_w
        },

        "total_estimated_energy_kwh": round(
            device.estimated_energy_kwh,
            6
        ),

        "usage_count": len(
            usage_records
        ),

        "usage_history": [
            {
                "id": usage.id,
                "turned_on_at":
                    usage.turned_on_at,
                "turned_off_at":
                    usage.turned_off_at,
                "runtime_hours":
                    round(
                        usage.runtime_hours,
                        4
                    ),
                "estimated_energy_kwh":
                    round(
                        usage.estimated_energy_kwh,
                        6
                    ),
                "rated_power_w":
                    usage.rated_power_w
            }

            for usage in usage_records
        ]
    }