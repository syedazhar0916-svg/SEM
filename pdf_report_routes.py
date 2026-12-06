from datetime import datetime, timedelta
from io import BytesIO
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from database import get_db
from models import EnergyReading
from device_models import Device
from device_usage import DeviceUsage


router = APIRouter(
    prefix="/api/pdf-reports",
    tags=["PDF Reports"]
)


def ist_now():
    return datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).replace(tzinfo=None)


def build_pdf_report(
    db: Session,
    start: datetime,
    end: datetime,
    report_name: str
):

    readings = (
        db.query(EnergyReading)
        .filter(
            EnergyReading.timestamp >= start,
            EnergyReading.timestamp < end
        )
        .order_by(EnergyReading.timestamp.asc())
        .all()
    )

    usage = (
        db.query(DeviceUsage)
        .filter(
            DeviceUsage.turned_off_at >= start,
            DeviceUsage.turned_off_at < end
        )
        .all()
    )

    if len(readings) >= 2:
        measured_energy = max(
            0.0,
            readings[-1].energy - readings[0].energy
        )
    else:
        measured_energy = 0.0

    estimated_energy = sum(
        item.estimated_energy_kwh
        for item in usage
    )

    total_runtime = sum(
        item.runtime_hours
        for item in usage
    )

    peak_power = 0.0
    peak_time = None

    for reading in readings:
        if reading.power > peak_power:
            peak_power = reading.power
            peak_time = reading.timestamp

    devices = (
        db.query(Device)
        .order_by(Device.id)
        .all()
    )

    device_data = []

    for device in devices:

        records = [
            item
            for item in usage
            if item.device_id == device.id
        ]

        if not records:
            continue

        runtime = sum(
            item.runtime_hours
            for item in records
        )

        energy = sum(
            item.estimated_energy_kwh
            for item in records
        )

        device_data.append({
            "name": device.name,
            "type": device.device_type,
            "power": device.rated_power_w,
            "runtime": runtime,
            "energy": energy
        })

    # =================================================
    # CREATE PDF
    # =================================================

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        SimpleDocTemplate,
        Paragraph,
        Spacer,
        Table,
        TableStyle
    )

    buffer = BytesIO()

    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm
    )

    styles = getSampleStyleSheet()

    title_style = styles["Title"]
    heading_style = styles["Heading2"]
    normal_style = styles["BodyText"]

    elements = []

    # =================================================
    # TITLE
    # =================================================

    elements.append(
        Paragraph(
            "Smart Energy Monitoring Report",
            title_style
        )
    )

    elements.append(
        Spacer(1, 8)
    )

    elements.append(
        Paragraph(
            f"<b>Report:</b> {report_name}",
            normal_style
        )
    )

    elements.append(
        Paragraph(
            f"<b>From:</b> {start}",
            normal_style
        )
    )

    elements.append(
        Paragraph(
            f"<b>To:</b> {end}",
            normal_style
        )
    )

    elements.append(
        Spacer(1, 15)
    )

    # =================================================
    # ENERGY SUMMARY
    # =================================================

    elements.append(
        Paragraph(
            "Energy Summary",
            heading_style
        )
    )

    summary_data = [
        ["Metric", "Value"],
        [
            "Measured PZEM Energy",
            f"{measured_energy:.3f} kWh"
        ],
        [
            "Estimated Device Energy",
            f"{estimated_energy:.3f} kWh"
        ],
        [
            "Total Device Runtime",
            f"{total_runtime:.2f} hours"
        ],
        [
            "Peak Power",
            f"{peak_power:.2f} W"
        ],
        [
            "Peak Time",
            str(peak_time)
            if peak_time else "N/A"
        ]
    ]

    summary_table = Table(
        summary_data,
        colWidths=[90 * mm, 80 * mm]
    )

    summary_table.setStyle(
        TableStyle([
            (
                "BACKGROUND",
                (0, 0),
                (-1, 0),
                colors.lightgrey
            ),
            (
                "GRID",
                (0, 0),
                (-1, -1),
                0.5,
                colors.grey
            ),
            (
                "FONTNAME",
                (0, 0),
                (-1, 0),
                "Helvetica-Bold"
            ),
            (
                "VALIGN",
                (0, 0),
                (-1, -1),
                "MIDDLE"
            )
        ])
    )

    elements.append(summary_table)

    elements.append(
        Spacer(1, 15)
    )

    # =================================================
    # DEVICE SUMMARY
    # =================================================

    elements.append(
        Paragraph(
            "Device-wise Consumption",
            heading_style
        )
    )

    device_table_data = [
        [
            "Device",
            "Type",
            "Power",
            "Runtime",
            "Energy"
        ]
    ]

    for device in device_data:

        device_table_data.append([
            device["name"],
            device["type"],
            f'{device["power"]:.1f} W',
            f'{device["runtime"]:.2f} h',
            f'{device["energy"]:.4f} kWh'
        ])

    if len(device_table_data) == 1:
        device_table_data.append([
            "No device usage",
            "-",
            "-",
            "-",
            "-"
        ])

    device_table = Table(
        device_table_data,
        colWidths=[
            40 * mm,
            30 * mm,
            30 * mm,
            30 * mm,
            40 * mm
        ]
    )

    device_table.setStyle(
        TableStyle([
            (
                "BACKGROUND",
                (0, 0),
                (-1, 0),
                colors.lightgrey
            ),
            (
                "GRID",
                (0, 0),
                (-1, -1),
                0.5,
                colors.grey
            ),
            (
                "FONTNAME",
                (0, 0),
                (-1, 0),
                "Helvetica-Bold"
            ),
            (
                "ALIGN",
                (2, 1),
                (-1, -1),
                "RIGHT"
            )
        ])
    )

    elements.append(device_table)

    elements.append(
        Spacer(1, 20)
    )

    # =================================================
    # FOOTER INFORMATION
    # =================================================

    elements.append(
        Paragraph(
            "Note: PZEM values represent measured total "
            "energy. Device-wise values are estimated "
            "using rated power and operating duration.",
            normal_style
        )
    )

    document.build(elements)

    buffer.seek(0)

    return buffer


# =====================================================
# DAILY PDF
# =====================================================

@router.get("/daily")
def daily_pdf(
    db: Session = Depends(get_db)
):

    now = ist_now()

    start = datetime.combine(
        now.date(),
        datetime.min.time()
    )

    end = start + timedelta(days=1)

    pdf = build_pdf_report(
        db,
        start,
        end,
        "Daily Energy Report"
    )

    return StreamingResponse(
        pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition":
                "attachment; filename=daily_energy_report.pdf"
        }
    )


# =====================================================
# WEEKLY PDF
# =====================================================

@router.get("/weekly")
def weekly_pdf(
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

    pdf = build_pdf_report(
        db,
        start,
        end,
        "Weekly Energy Report"
    )

    return StreamingResponse(
        pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition":
                "attachment; filename=weekly_energy_report.pdf"
        }
    )


# =====================================================
# MONTHLY PDF
# =====================================================

@router.get("/monthly")
def monthly_pdf(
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

    pdf = build_pdf_report(
        db,
        start,
        end,
        "Monthly Energy Report"
    )

    return StreamingResponse(
        pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition":
                "attachment; filename=monthly_energy_report.pdf"
        }
    )