from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from database import get_db
from device_models import Device
from device_usage import DeviceUsage
from models import EnergyReading, PowerOutage
from ai_helper import call_llm
from bill_prediction_routes import monthly_bill_prediction
import os
import json


router = APIRouter(
    prefix="/api/advisor",
    tags=["AI Energy Advisor"]
)


# =====================================================
# IST
# =====================================================

def ist_now():
    return datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).replace(tzinfo=None)


# =====================================================
# ADVISOR
# =====================================================

@router.get("/insights")
def energy_insights(
    db: Session = Depends(get_db)
):
    now = ist_now()

    today = now.date()

    start_of_day = datetime.combine(
        today,
        datetime.min.time()
    )

    # =================================================
    # DEVICES
    # =================================================

    devices = (
        db.query(Device)
        .order_by(Device.id)
        .all()
    )

    # =================================================
    # TODAY USAGE
    # =================================================

    usage = (
        db.query(DeviceUsage)
        .filter(
            DeviceUsage.turned_off_at >= start_of_day
        )
        .all()
    )

    # =================================================
    # BASIC METRICS
    # =================================================

    total_energy = sum(
        item.estimated_energy_kwh
        for item in usage
    )

    total_runtime = sum(
        item.runtime_hours
        for item in usage
    )
    
    # -------------------------------------------------
    # ADD ACTIVE SESSION USAGE
    # -------------------------------------------------
    
    active_devices = [d for d in devices if d.is_on]
    for device in active_devices:
        if device.turned_on_at:
            seconds_active = (now - device.turned_on_at).total_seconds()
            if seconds_active > 0:
                hours = seconds_active / 3600.0
                total_runtime += hours
                total_energy += (device.rated_power_w * hours) / 1000.0

    insights = []

    # =================================================
    # LIVE SENSOR DATA
    # =================================================
    latest_reading = db.query(EnergyReading).order_by(EnergyReading.timestamp.desc()).first()

    # =================================================
    # OUTAGES
    # =================================================
    thirty_days_ago = now - timedelta(days=30)
    outages = db.query(PowerOutage).filter(PowerOutage.start_time >= thirty_days_ago).all()
    outage_count = len(outages)
    total_downtime = sum(
        ((out.end_time or now) - out.start_time).total_seconds() / 60.0 
        for out in outages
    )

    # =================================================
    # BILLING PROJECTION
    # =================================================
    billing_data = monthly_bill_prediction(db)

    # =================================================
    # AI ENERGY ADVISOR INSIGHTS
    # =================================================
    gemini_api_key = os.getenv("GEMINI_API_KEY")
    
    if not gemini_api_key or gemini_api_key == "your_api_key_here":
        # Fallback to general tip if no API key
        insights = [{
            "category": "general",
            "priority": "low",
            "title": "AI Not Configured",
            "recommendation": "Please add GEMINI_API_KEY to backend/.env to unlock personalized AI insights!"
        }]
    else:
        # Build prompt context
        context_str = (
            f"You are a Smart Energy Advisor. Current Time: {now.strftime('%I:%M %p')}\n\n"
            f"--- OVERALL METRICS ---\n"
            f"Total energy used today: {total_energy:.2f} kWh. Total active runtime today: {total_runtime:.1f} hours.\n\n"
        )

        if latest_reading:
            context_str += (
                f"--- LIVE SENSOR DATA ---\n"
                f"Voltage: {latest_reading.voltage}V, Current: {latest_reading.current}A, "
                f"Power Draw: {latest_reading.power}W, Frequency: {latest_reading.frequency}Hz, "
                f"Power Factor: {latest_reading.power_factor}\n\n"
            )

        context_str += (
            f"--- GRID RELIABILITY (LAST 30 DAYS) ---\n"
            f"Power Outages: {outage_count} times, Total Downtime: {total_downtime:.1f} minutes.\n\n"
        )

        if billing_data.get("prediction_available"):
            context_str += (
                f"--- BILLING FORECAST (CURRENT MONTH) ---\n"
                f"Current Bill: ₹{billing_data.get('current_bill', 0)}, "
                f"Predicted Bill End-of-Month: ₹{billing_data.get('predicted_bill', 0)}\n\n"
            )

        context_str += "--- DEVICES STATUS ---\n"
        for d in devices:
            d_usage = sum(item.estimated_energy_kwh for item in usage if item.device_id == d.id)
            d_runtime = sum(item.runtime_hours for item in usage if item.device_id == d.id)
            state = "ON" if d.is_on else "OFF"
            context_str += f"- {d.name} ({d.device_type}): {state}, used {d_usage:.2f}kWh today ({d_runtime:.1f} hrs)\n"
            
        prompt = (
            f"{context_str}\n\n"
            "Based on this comprehensive real-time data, generate 2-4 personalized energy-saving insights, grid warnings, or billing tips. "
            "Return ONLY a valid JSON array of objects with keys: 'category' (string), 'priority' ('high', 'medium', or 'low'), 'title' (short string), 'recommendation' (detailed string)."
        )
        
        try:
            response_text = call_llm(prompt, json_mode=True)
            
            # Clean potential markdown formatting
            cleaned_text = response_text.strip()
            if cleaned_text.startswith("```json"):
                cleaned_text = cleaned_text[7:]
            elif cleaned_text.startswith("```"):
                cleaned_text = cleaned_text[3:]
            if cleaned_text.endswith("```"):
                cleaned_text = cleaned_text[:-3]
            cleaned_text = cleaned_text.strip()
            
            insights = json.loads(cleaned_text)
            if not isinstance(insights, list):
                # If the JSON returned is an object containing the list, try to extract it
                if isinstance(insights, dict) and "insights" in insights:
                    insights = insights["insights"]
                else:
                    insights = [insights]
        except Exception as e:
            insights = [{
                "category": "error",
                "priority": "high",
                "title": "AI Processing Failed",
                "recommendation": f"Error communicating with AI: {str(e)}"
            }]

    # =================================================
    # RESPONSE
    # =================================================

    return {
        "success": True,
        "generated_at": now,
        "summary": {
            "today_estimated_kwh": round(total_energy, 3),
            "total_runtime_hours": round(total_runtime, 2),
            "active_devices": len([d for d in devices if d.is_on]),
            "total_devices": len(devices)
        },
        "insight_count": len(insights),
        "insights": insights
    }