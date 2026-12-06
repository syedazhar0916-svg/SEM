from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import os

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel

from database import get_db
from device_models import Device
from device_usage import DeviceUsage
from models import EnergyReading
from ai_helper import call_llm


router = APIRouter(
    prefix="/api/ai",
    tags=["AI"]
)


# =====================================================
# IST TIME
# =====================================================

def ist_now():
    return datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).replace(tzinfo=None)


# =====================================================
# AI RECOMMENDATIONS
# =====================================================

@router.get("/recommendations")
def get_recommendations(
    db: Session = Depends(get_db)
):

    now = ist_now()

    today = now.date()

    start_of_day = datetime.combine(
        today,
        datetime.min.time()
    )

    yesterday_start = (
        start_of_day - timedelta(days=1)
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
    # TODAY'S USAGE
    # =================================================

    today_usage = (
        db.query(DeviceUsage)
        .filter(
            DeviceUsage.turned_off_at >= start_of_day
        )
        .all()
    )

    # =================================================
    # YESTERDAY'S USAGE
    # =================================================

    yesterday_usage = (
        db.query(DeviceUsage)
        .filter(
            DeviceUsage.turned_off_at >= yesterday_start,
            DeviceUsage.turned_off_at < start_of_day
        )
        .all()
    )

    # =================================================
    # TOTAL ENERGY
    # =================================================

    today_energy = sum(
        usage.estimated_energy_kwh
        for usage in today_usage
    )

    yesterday_energy = sum(
        usage.estimated_energy_kwh
        for usage in yesterday_usage
    )

    # =================================================
    # RECOMMENDATIONS
    # =================================================

    recommendations = []

    # =================================================
    # 1. HIGH DAILY CONSUMPTION
    # =================================================

    if today_energy > 5:

        recommendations.append({
            "type": "high_consumption",
            "priority": "high",
            "title": "High energy consumption",
            "message": (
                f"Today's estimated device consumption "
                f"is {today_energy:.2f} kWh. "
                "Consider reducing unnecessary device usage."
            )
        })

    elif today_energy > 3:

        recommendations.append({
            "type": "moderate_consumption",
            "priority": "medium",
            "title": "Moderate energy consumption",
            "message": (
                f"Today's estimated device consumption "
                f"is {today_energy:.2f} kWh. "
                "Monitor high-usage devices."
            )
        })

    # =================================================
    # 2. COMPARE WITH YESTERDAY
    # =================================================

    if yesterday_energy > 0:

        increase_percentage = (
            (
                today_energy -
                yesterday_energy
            )
            / yesterday_energy
        ) * 100

        if increase_percentage > 30:

            recommendations.append({
                "type": "consumption_increase",
                "priority": "high",
                "title": "Energy usage increased",
                "message": (
                    f"Today's estimated consumption "
                    f"is {increase_percentage:.1f}% "
                    "higher than yesterday."
                )
            })

    # =================================================
    # 3. DEVICE-WISE ANALYSIS
    # =================================================

    for device in devices:

        device_usage = [
            usage
            for usage in today_usage
            if usage.device_id == device.id
        ]

        if not device_usage:
            continue

        total_runtime = sum(
            usage.runtime_hours
            for usage in device_usage
        )

        total_energy = sum(
            usage.estimated_energy_kwh
            for usage in device_usage
        )

        # ---------------------------------------------
        # LONG RUNTIME
        # ---------------------------------------------

        if total_runtime >= 6:

            recommendations.append({
                "type": "long_runtime",
                "priority": "medium",
                "device_id": device.id,
                "device_name": device.name,
                "title": "Device running for long duration",
                "message": (
                    f"{device.name} has been used for "
                    f"{total_runtime:.1f} hours today "
                    f"and consumed approximately "
                    f"{total_energy:.2f} kWh."
                )
            })

        # ---------------------------------------------
        # HIGH DEVICE CONSUMPTION
        # ---------------------------------------------

        if total_energy >= 2:

            recommendations.append({
                "type": "high_device_consumption",
                "priority": "high",
                "device_id": device.id,
                "device_name": device.name,
                "title": "High device consumption",
                "message": (
                    f"{device.name} consumed approximately "
                    f"{total_energy:.2f} kWh today."
                )
            })

    # =================================================
    # 4. ACTIVE DEVICES
    # =================================================

    active_devices = [
        device
        for device in devices
        if device.is_on
    ]

    if len(active_devices) >= 3:

        names = ", ".join(
            device.name
            for device in active_devices
        )

        recommendations.append({
            "type": "multiple_devices_active",
            "priority": "medium",
            "title": "Multiple devices are active",
            "message": (
                f"The following devices are currently ON: "
                f"{names}. "
                "Turn off devices that are not required."
            )
        })

    # =================================================
    # 5. NO RECOMMENDATIONS
    # =================================================

    if not recommendations:

        recommendations.append({
            "type": "good_usage",
            "priority": "low",
            "title": "Energy usage looks normal",
            "message": (
                "No major energy-saving issues were "
                "detected from the available data."
            )
        })

    # =================================================
    # RESPONSE
    # =================================================

    return {
        "success": True,

        "generated_at": now,

        "analysis": {
            "today_energy_kwh": round(
                today_energy,
                3
            ),

            "yesterday_energy_kwh": round(
                yesterday_energy,
                3
            ),

            "active_devices": len(
                active_devices
            )
        },

        "recommendation_count":
            len(recommendations),

        "recommendations":
            recommendations
    }

# =====================================================
# AI CHAT
# =====================================================

class ChatRequest(BaseModel):
    message: str

@router.post("/chat")
def chat_with_ai(
    request: ChatRequest,
    db: Session = Depends(get_db)
):
    gemini_api_key = os.getenv("GEMINI_API_KEY")
    if not gemini_api_key or gemini_api_key == "your_api_key_here":
        raise HTTPException(
            status_code=500,
            detail="GEMINI_API_KEY is not configured. Please add it to your .env file."
        )

    # Gather Context
    now = ist_now()
    devices = db.query(Device).all()
    
    context_str = f"You are an intelligent Smart Energy Assistant. The current time is {now.strftime('%I:%M %p')}.\n"
    context_str += "Here is the real-time status of the devices in the house:\n"
    for d in devices:
        status = "ON" if d.is_on else "OFF"
        auto_mode = f"(Auto Mode: {d.auto_start_time} - {d.auto_end_time})" if d.auto_mode_enabled else ""
        context_str += f"- {d.name} ({d.device_type}): {status} {auto_mode} | Rated: {d.rated_power_w}W | Est Energy: {d.estimated_energy_kwh:.3f}kWh\n"

    context_str += "\nUsing this real-time data, briefly and conversationally answer the user's prompt. Keep your response short, helpful, and friendly (max 3 sentences)."
    
    prompt = f"{context_str}\n\nUser Message: {request.message}\nAssistant:"

    try:
        reply = call_llm(prompt, json_mode=False)
        return {"success": True, "reply": reply}
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to generate response: {str(e)}"
        )