from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from database import get_db
from models import EnergyReading


router = APIRouter(
    prefix="/api/forecast",
    tags=["Forecast"]
)


# =====================================================
# IST TIME
# =====================================================

def ist_now():
    return datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).replace(tzinfo=None)


# =====================================================
# BILL CALCULATION
# =====================================================

TARIFF_SLABS = [
    (100, 4.00),
    (200, 5.00),
    (400, 6.50),
    (float("inf"), 7.50)
]


def calculate_bill(units: float) -> float:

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
# MONTHLY FORECAST
# =====================================================

@router.get("/summary")
def forecast_summary(
    db: Session = Depends(get_db)
):

    now = ist_now()

    # -------------------------------------------------
    # Month boundaries
    # -------------------------------------------------

    month_start = datetime(
        now.year,
        now.month,
        1
    )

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
    # Readings this month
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
    # No data
    # -------------------------------------------------

    if len(readings) < 2:

        return {
            "success": True,
            "message": "Not enough energy data for forecasting",
            "forecast_available": False
        }

    # -------------------------------------------------
    # Current measured consumption
    # -------------------------------------------------

    first_energy = readings[0].energy
    latest_energy = readings[-1].energy

    consumed_kwh = max(
        0.0,
        latest_energy - first_energy
    )

    # -------------------------------------------------
    # Days elapsed
    # -------------------------------------------------

    days_elapsed = (
        now.date() - month_start.date()
    ).days + 1

    # -------------------------------------------------
    # Days in month
    # -------------------------------------------------

    days_in_month = (
        next_month.date()
        - month_start.date()
    ).days

    days_remaining = max(
        0,
        days_in_month - days_elapsed
    )

    # -------------------------------------------------
    # Average daily consumption
    # -------------------------------------------------

    average_daily_kwh = (
        consumed_kwh / days_elapsed
    )

    # -------------------------------------------------
    # Projected monthly consumption
    # -------------------------------------------------

    projected_monthly_kwh = (
        average_daily_kwh *
        days_in_month
    )

    # -------------------------------------------------
    # Current estimated bill
    # -------------------------------------------------

    current_bill = calculate_bill(
        consumed_kwh
    )

    # -------------------------------------------------
    # Projected bill
    # -------------------------------------------------

    projected_bill = calculate_bill(
        projected_monthly_kwh
    )

    # -------------------------------------------------
    # Response
    # -------------------------------------------------

    return {
        "success": True,

        "forecast_available": True,

        "period": {
            "year": now.year,
            "month": now.month,
            "days_elapsed": days_elapsed,
            "days_remaining": days_remaining,
            "days_in_month": days_in_month
        },

        "consumption": {
            "current_kwh": round(
                consumed_kwh,
                3
            ),

            "average_daily_kwh": round(
                average_daily_kwh,
                3
            ),

            "projected_monthly_kwh": round(
                projected_monthly_kwh,
                3
            )
        },

        "billing": {
            "current_estimated_bill_inr":
                current_bill,

            "projected_monthly_bill_inr":
                projected_bill
        },

        "data_points": len(readings),

        "last_reading": readings[-1].timestamp
    }