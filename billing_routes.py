from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from database import get_db
from models import EnergyReading


router = APIRouter(
    prefix="/api/billing",
    tags=["Billing"]
)


# =====================================================
# IST TIME
# =====================================================

def ist_now():
    return datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).replace(tzinfo=None)


# =====================================================
# TARIFF CONFIGURATION
# =====================================================
#
# These are configurable prototype values.
# Change them according to the tariff you want
# to use for your deployment.
#
# Example slab:
#
# 0 - 100 units      -> ₹4.00
# 101 - 200 units    -> ₹5.00
# 201 - 400 units    -> ₹6.50
# Above 400          -> ₹7.50
#
# =====================================================

TARIFF_SLABS = [
    (100, 4.00),
    (200, 5.00),
    (400, 6.50),
    (float("inf"), 7.50)
]


# =====================================================
# CALCULATE SLAB BILL
# =====================================================

def calculate_bill(units: float) -> float:

    if units <= 0:
        return 0.0

    remaining_units = units
    previous_limit = 0
    total_bill = 0.0

    for limit, rate in TARIFF_SLABS:

        slab_units = min(
            remaining_units,
            limit - previous_limit
        )

        if slab_units <= 0:
            break

        total_bill += (
            slab_units * rate
        )

        remaining_units -= slab_units

        previous_limit = limit

        if remaining_units <= 0:
            break

    return round(total_bill, 2)


# =====================================================
# CURRENT MONTH CONSUMPTION
# =====================================================

@router.get("/current")
def current_bill(
    db: Session = Depends(get_db)
):

    now = ist_now()

    month_start = datetime(
        now.year,
        now.month,
        1
    )

    # First day of next month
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
    # Latest PZEM reading
    # -------------------------------------------------

    latest = (
        db.query(EnergyReading)
        .order_by(
            EnergyReading.timestamp.desc()
        )
        .first()
    )

    # -------------------------------------------------
    # Get first and latest readings of this month
    # -------------------------------------------------

    first_reading = (
        db.query(EnergyReading)
        .filter(
            EnergyReading.timestamp >= month_start,
            EnergyReading.timestamp < next_month
        )
        .order_by(
            EnergyReading.timestamp.asc()
        )
        .first()
    )

    latest_month_reading = (
        db.query(EnergyReading)
        .filter(
            EnergyReading.timestamp >= month_start,
            EnergyReading.timestamp < next_month
        )
        .order_by(
            EnergyReading.timestamp.desc()
        )
        .first()
    )

    # -------------------------------------------------
    # Calculate consumption
    # -------------------------------------------------

    if (
        first_reading is not None
        and latest_month_reading is not None
    ):

        current_energy = max(
            0.0,
            latest_month_reading.energy
            - first_reading.energy
        )

    else:

        current_energy = 0.0

    # -------------------------------------------------
    # Calculate bill
    # -------------------------------------------------

    estimated_bill = calculate_bill(
        current_energy
    )

    return {
        "success": True,

        "period": {
            "year": now.year,
            "month": now.month
        },

        "consumption": {
            "units_kwh": round(
                current_energy,
                3
            )
        },

        "billing": {
            "estimated_bill_inr":
                estimated_bill
        },

        "tariff_slabs": [
            {
                "up_to_units": (
                    None
                    if limit == float("inf")
                    else limit
                ),
                "rate_per_kwh": rate
            }
            for limit, rate in TARIFF_SLABS
        ],

        "latest_reading": (
            latest.timestamp
            if latest
            else None
        )
    }


# =====================================================
# BILL CALCULATION TEST ENDPOINT
# =====================================================

@router.get("/calculate")
def calculate_bill_preview(
    units: float
):
    """
    Example:
    /api/billing/calculate?units=150
    """

    if units < 0:

        return {
            "success": False,
            "message": "Units cannot be negative"
        }

    bill = calculate_bill(units)

    return {
        "success": True,
        "units_kwh": round(
            units,
            3
        ),
        "estimated_bill_inr": bill
    }