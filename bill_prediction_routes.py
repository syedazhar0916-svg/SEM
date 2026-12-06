from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from database import get_db
from models import EnergyReading


router = APIRouter(
    prefix="/api/bill-prediction",
    tags=["Bill Prediction"]
)


# =====================================================
# IST TIME
# =====================================================

def ist_now():
    return datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).replace(tzinfo=None)


# =====================================================
# TARIFF
# =====================================================

TARIFF_SLABS = [
    (100, 4.00),
    (200, 5.00),
    (400, 6.50),
    (float("inf"), 7.50)
]


def calculate_bill(units: float):

    if units <= 0:
        return 0.0

    remaining = units
    previous_limit = 0
    total = 0.0

    for limit, rate in TARIFF_SLABS:

        slab_units = min(
            remaining,
            limit - previous_limit
        )

        if slab_units <= 0:
            break

        total += slab_units * rate

        remaining -= slab_units
        previous_limit = limit

        if remaining <= 0:
            break

    return round(total, 2)


# =====================================================
# BILL PREDICTION
# =====================================================

@router.get("/monthly")
def monthly_bill_prediction(
    db: Session = Depends(get_db)
):

    now = ist_now()

    # -------------------------------------------------
    # Month start
    # -------------------------------------------------

    month_start = datetime(
        now.year,
        now.month,
        1
    )

    # -------------------------------------------------
    # Next month
    # -------------------------------------------------

    if now.month == 12:

        next_month = datetime(
            now.year + 1,
            1,
            1
        )

    else:

        next_month = datetime(
            now.year,
            now.month + 1,
            1
        )

    # -------------------------------------------------
    # Days
    # -------------------------------------------------

    days_elapsed = (
        now.date() -
        month_start.date()
    ).days + 1

    days_in_month = (
        next_month.date() -
        month_start.date()
    ).days

    days_remaining = max(
        0,
        days_in_month - days_elapsed
    )

    # -------------------------------------------------
    # Get PZEM readings
    # -------------------------------------------------

    readings = (
        db.query(EnergyReading)
        .filter(
            EnergyReading.timestamp >= month_start,
            EnergyReading.timestamp < next_month
        )
        .order_by(
            EnergyReading.timestamp.asc()
        )
        .all()
    )

    # -------------------------------------------------
    # Not enough data
    # -------------------------------------------------

    if len(readings) < 2:

        return {
            "success": True,
            "prediction_available": False,
            "message": (
                "Not enough PZEM history "
                "to predict the monthly bill."
            )
        }

    # -------------------------------------------------
    # Measured consumption
    # -------------------------------------------------

    first_energy = readings[0].energy

    latest_energy = readings[-1].energy

    consumed_kwh = max(
        0.0,
        latest_energy - first_energy
    )

    # -------------------------------------------------
    # Advanced Weighted Moving Average
    # -------------------------------------------------

    from collections import defaultdict
    daily_energy = defaultdict(list)
    for r in readings:
        daily_energy[r.timestamp.date()].append(r.energy)
    
    daily_consumptions = []
    for d, energies in sorted(daily_energy.items()):
        daily_consumptions.append(max(0.0, energies[-1] - energies[0]))

    if len(daily_consumptions) > 0:
        # Give higher weight to recent days (e.g., last 7 days)
        weights = []
        for i in range(len(daily_consumptions)):
            weights.append(1.0 + (i / len(daily_consumptions))) # Linear increasing weight
        
        weighted_sum = sum(c * w for c, w in zip(daily_consumptions, weights))
        average_daily_kwh = weighted_sum / sum(weights)
    else:
        average_daily_kwh = 0.0

    # -------------------------------------------------
    # Predicted monthly consumption
    # -------------------------------------------------

    predicted_kwh = (
        average_daily_kwh *
        days_in_month
    )

    # -------------------------------------------------
    # Remaining predicted consumption
    # -------------------------------------------------

    predicted_remaining_kwh = (
        average_daily_kwh *
        days_remaining
    )

    # -------------------------------------------------
    # Current bill
    # -------------------------------------------------

    current_bill = calculate_bill(
        consumed_kwh
    )

    # -------------------------------------------------
    # Predicted bill
    # -------------------------------------------------

    predicted_bill = calculate_bill(
        predicted_kwh
    )

    # -------------------------------------------------
    # Remaining bill
    # -------------------------------------------------

    remaining_bill = max(
        0,
        predicted_bill - current_bill
    )

    # -------------------------------------------------
    # Trend
    # -------------------------------------------------

    if predicted_kwh > 0:

        progress_percentage = (
            consumed_kwh /
            predicted_kwh
        ) * 100

    else:

        progress_percentage = 0

    # -------------------------------------------------
    # Response
    # -------------------------------------------------

    return {

        "success": True,

        "prediction_available": True,

        "period": {
            "year": now.year,
            "month": now.month,
            "days_elapsed": days_elapsed,
            "days_remaining": days_remaining,
            "days_in_month": days_in_month
        },

        "consumption": {

            "consumed_kwh": round(
                consumed_kwh,
                3
            ),

            "average_daily_kwh": round(
                average_daily_kwh,
                3
            ),

            "predicted_monthly_kwh": round(
                predicted_kwh,
                3
            ),

            "predicted_remaining_kwh": round(
                predicted_remaining_kwh,
                3
            )
        },

        "billing": {

            "current_estimated_bill_inr":
                current_bill,

            "predicted_monthly_bill_inr":
                predicted_bill,

            "predicted_remaining_bill_inr":
                round(
                    remaining_bill,
                    2
                )
        },

        "trend": {

            "consumption_progress_percent":
                round(
                    progress_percentage,
                    2
                )
        },

        "data_points": len(readings),

        "last_reading":
            readings[-1].timestamp
    }