import os
from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from datetime import datetime
from zoneinfo import ZoneInfo
from fastapi import Depends
from sqlalchemy.orm import Session

from database import engine, get_db
from models import Base, EnergyReading, PowerOutage
from device_models import Device
from device_routes import router as device_router
from device_usage import DeviceUsage
from analytics_routes import router as analytics_router
from dashboard_routes import router as dashboard_router
from billing_routes import router as billing_router
from forecast_routes import router as forecast_router
from bill_prediction_routes import router as bill_prediction_router
from ai_routes import router as ai_router
from advisor_routes import router as advisor_router
from report_routes import router as report_router
from pdf_report_routes import router as pdf_report_router


Base.metadata.create_all(bind=engine)

app = FastAPI(title="Smart Energy Monitoring API",
    version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(device_router)
app.include_router(analytics_router)
app.include_router(dashboard_router)
app.include_router(billing_router)
app.include_router(forecast_router)
app.include_router(
    bill_prediction_router
)
app.include_router(ai_router)
app.include_router(advisor_router)
app.include_router(report_router)
app.include_router(pdf_report_router)


class EnergyData(BaseModel):
    voltage: float
    current: float
    power: float
    energy: float
    frequency: float
    power_factor: float
    bulb: bool
    fan: bool
    socket: bool


latest_data = None


@app.get("/")
def root():
    return {
        "status": "Smart Energy Monitor API running"
    }


@app.post("/api/energy")
def receive_energy(
    data: EnergyData,
    db: Session = Depends(get_db)
):
    # =================================================
    # CREATE DATABASE RECORD
    # =================================================

    reading = EnergyReading(
        voltage=data.voltage,
        current=data.current,
        power=data.power,
        energy=data.energy,
        frequency=data.frequency,
        power_factor=data.power_factor,
        bulb=data.bulb,
        fan=data.fan,
        socket=data.socket
    )

    # =================================================
    # SAVE TO DATABASE
    # =================================================

    db.add(reading)
    db.commit()
    db.refresh(reading)

    global latest_data
    latest_data = data.dict()

    # =================================================
    # TERMINAL OUTPUT
    # =================================================

    print()
    print("========== ENERGY DATA ==========")

    print("ID          :", reading.id)
    print("Voltage     :", reading.voltage)
    print("Current     :", reading.current)
    print("Power       :", reading.power)
    print("Energy      :", reading.energy)
    print("Frequency   :", reading.frequency)
    print("Power Factor:", reading.power_factor)

    print("Bulb        :", reading.bulb)
    print("Fan         :", reading.fan)
    print("Socket      :", reading.socket)

    print("Timestamp   :", reading.timestamp)

    print("=================================")
    print()

    # =================================================
    # GRID OUTAGE TRACKING
    # =================================================
    now_ist_dt = datetime.now(ZoneInfo("Asia/Kolkata")).replace(tzinfo=None)
    
    active_outage = db.query(PowerOutage).filter(PowerOutage.end_time == None).first()
    
    if data.voltage < 100:
        if not active_outage:
            # Grid just went down!
            new_outage = PowerOutage(start_time=now_ist_dt)
            db.add(new_outage)
            
            # FORCE ALL DEVICES OFF
            active_devices = db.query(Device).filter(Device.is_on == True).all()
            for d in active_devices:
                if d.turned_on_at:
                    runtime_seconds = (now_ist_dt - d.turned_on_at).total_seconds()
                    if runtime_seconds < 0: runtime_seconds = 0
                    runtime_hours = runtime_seconds / 3600
                    estimated_energy = d.rated_power_w * runtime_hours / 1000
                    usage = DeviceUsage(
                        device_id=d.id,
                        turned_on_at=d.turned_on_at,
                        turned_off_at=now_ist_dt,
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
        if active_outage:
            # Grid came back!
            active_outage.end_time = now_ist_dt
            db.commit()

    # =================================================
    # FETCH TARGET RELAY STATES & PROCESS AUTO MODE
    # =================================================

    target_bulb = False
    target_fan = False
    target_socket = False

    now_ist = datetime.now(ZoneInfo("Asia/Kolkata"))
    current_time_str = now_ist.strftime("%H:%M")

    devices = db.query(Device).filter(Device.relay_number.in_([1, 2, 3])).all()
    
    for d in devices:
        # Enforce Auto Mode Schedule ONLY if power is available
        if data.voltage >= 100 and d.auto_mode_enabled and d.auto_start_time and d.auto_end_time:
            # Check if current_time is within bounds
            start = d.auto_start_time
            end = d.auto_end_time
            
            should_be_on = False
            if start <= end:
                if start <= current_time_str <= end:
                    should_be_on = True
            else:
                # Wraps around midnight (e.g. 22:00 to 06:00)
                if current_time_str >= start or current_time_str <= end:
                    should_be_on = True
                    
            if d.is_on != should_be_on:
                d.is_on = should_be_on
                if should_be_on:
                    d.turned_on_at = now_ist.replace(tzinfo=None)
                else:
                    # Normally we should log usage here too, but for simplicity in auto-mode we just turn it off
                    # In a full implementation we would compute DeviceUsage here.
                    d.turned_on_at = None
                db.commit()
                db.refresh(d)

        # Set physical relay state
        if d.relay_number == 1:
            target_bulb = d.is_on
        elif d.relay_number == 2:
            target_fan = d.is_on
        elif d.relay_number == 3:
            target_socket = d.is_on

    return {
        "success": True,
        "message": "Energy data stored successfully",
        "id": reading.id,
        "bulb": target_bulb,
        "fan": target_fan,
        "socket": target_socket
    }

class ClearDataRequest(BaseModel):
    start_date: str
    end_date: str

@app.delete("/api/energy/clear")
def clear_energy_data(
    req: ClearDataRequest,
    db: Session = Depends(get_db)
):
    try:
        start_dt = datetime.fromisoformat(req.start_date.replace('Z', '+00:00'))
        end_dt = datetime.fromisoformat(req.end_date.replace('Z', '+00:00'))
        
        # Add timezone info to naive datetimes if needed
        if start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=ZoneInfo("UTC"))
        if end_dt.tzinfo is None:
            end_dt = end_dt.replace(tzinfo=ZoneInfo("UTC"))
            
        # The frontend sends UTC ISO strings. The database stores naive IST timestamps.
        # So we convert the parsed UTC datetime to IST, then strip the tzinfo.
        start_dt_ist = start_dt.astimezone(ZoneInfo("Asia/Kolkata")).replace(tzinfo=None)
        end_dt_ist = end_dt.astimezone(ZoneInfo("Asia/Kolkata")).replace(tzinfo=None)

        deleted_count = db.query(EnergyReading).filter(
            EnergyReading.timestamp >= start_dt_ist,
            EnergyReading.timestamp <= end_dt_ist
        ).delete(synchronize_session=False)
        db.commit()
        return {"success": True, "deleted_count": deleted_count, "message": f"Deleted {deleted_count} readings successfully."}
    except Exception as e:
        return {"success": False, "message": str(e)}

@app.delete("/api/energy/clear-device-usage")
def clear_device_usage_data(
    req: ClearDataRequest,
    db: Session = Depends(get_db)
):
    try:
        start_dt = datetime.fromisoformat(req.start_date.replace('Z', '+00:00'))
        end_dt = datetime.fromisoformat(req.end_date.replace('Z', '+00:00'))
        
        if start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=ZoneInfo("UTC"))
        if end_dt.tzinfo is None:
            end_dt = end_dt.replace(tzinfo=ZoneInfo("UTC"))
            
        start_dt_ist = start_dt.astimezone(ZoneInfo("Asia/Kolkata")).replace(tzinfo=None)
        end_dt_ist = end_dt.astimezone(ZoneInfo("Asia/Kolkata")).replace(tzinfo=None)

        deleted_count = db.query(DeviceUsage).filter(
            DeviceUsage.turned_on_at >= start_dt_ist,
            DeviceUsage.turned_on_at <= end_dt_ist
        ).delete(synchronize_session=False)
        db.commit()
        return {"success": True, "deleted_count": deleted_count, "message": f"Deleted {deleted_count} device usage records successfully."}
    except Exception as e:
        return {"success": False, "message": str(e)}

@app.delete("/api/energy/clear-outages")
def clear_outages_data(
    req: ClearDataRequest,
    db: Session = Depends(get_db)
):
    try:
        start_dt = datetime.fromisoformat(req.start_date.replace('Z', '+00:00'))
        end_dt = datetime.fromisoformat(req.end_date.replace('Z', '+00:00'))
        
        if start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=ZoneInfo("UTC"))
        if end_dt.tzinfo is None:
            end_dt = end_dt.replace(tzinfo=ZoneInfo("UTC"))
            
        start_dt_ist = start_dt.astimezone(ZoneInfo("Asia/Kolkata")).replace(tzinfo=None)
        end_dt_ist = end_dt.astimezone(ZoneInfo("Asia/Kolkata")).replace(tzinfo=None)

        deleted_count = db.query(PowerOutage).filter(
            PowerOutage.start_time >= start_dt_ist,
            PowerOutage.start_time <= end_dt_ist
        ).delete(synchronize_session=False)
        db.commit()
        return {"success": True, "deleted_count": deleted_count, "message": f"Deleted {deleted_count} power outage records successfully."}
    except Exception as e:
        return {"success": False, "message": str(e)}

@app.get("/api/energy")
def get_energy():
    return {
        "success": True,
        "data": latest_data
    }

@app.get("/health")
def health_check():
    return {
        "success": True,
        "status": "online",
        "service": "Smart Energy Monitoring Backend"
    }

@app.get("/")
def root():
    return {
        "success": True,
        "message": "Smart Energy Monitoring API is running",
        "docs": "/docs"
    }