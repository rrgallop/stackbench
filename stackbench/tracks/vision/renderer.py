from __future__ import annotations

import base64
import io
from typing import Any

try:
    from PIL import Image, ImageDraw, ImageFont

    PILLOW_AVAILABLE = True
except ImportError:  # pragma: no cover
    PILLOW_AVAILABLE = False
    Image = None  # type: ignore[assignment]
    ImageDraw = None  # type: ignore[assignment]
    ImageFont = None  # type: ignore[assignment]


def _load_font(size: int) -> Any:
    if not PILLOW_AVAILABLE:
        raise RuntimeError("Pillow is required for vision rendering (pip install stackbench[vision])")
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # pragma: no cover
        return ImageFont.load_default()


def _to_png_bytes(img: Any) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=False)
    return buf.getvalue()


def png_to_data_url(png_bytes: bytes) -> str:
    b64 = base64.b64encode(png_bytes).decode("ascii")
    return f"data:image/png;base64,{b64}"


def render_chart_axis_legend_trap() -> bytes:
    img = Image.new("RGB", (820, 480), "white")
    draw = ImageDraw.Draw(img)
    f_title = _load_font(20)
    f_lbl = _load_font(14)

    draw.text((220, 16), "Quarterly Throughput vs Latency (Dual Axis)", fill="#111111", font=f_title)

    # Legend intentionally puts orange first (Throughput, Left Axis) and blue second (Latency, Right Axis).
    draw.rectangle([230, 52, 248, 66], fill="#D95F02")
    draw.text((254, 50), "Throughput kreq/s (Left Axis: 50-100)", fill="#111111", font=f_lbl)
    draw.rectangle([520, 52, 538, 66], fill="#1F77B4")
    draw.text((544, 50), "Latency ms (Right Axis: 0-20)", fill="#111111", font=f_lbl)

    x0, y0, x1, y1 = 100, 95, 700, 405
    draw.rectangle([x0, y0, x1, y1], outline="#333333", width=2)

    # Left axis ticks (non-zero baseline 50..100).
    for val in (50, 60, 70, 80, 90, 100):
        y = y1 - int((val - 50) / 50.0 * (y1 - y0))
        draw.line([x0 - 6, y, x0, y], fill="#D95F02", width=2)
        draw.line([x0, y, x1, y], fill="#EEEEEE", width=1)
        draw.text((48, y - 8), str(val), fill="#D95F02", font=f_lbl)
    draw.text((16, 230), "kreq/s", fill="#D95F02", font=f_lbl)

    # Right axis ticks (0..20).
    for val in (0, 5, 10, 15, 20):
        y = y1 - int(val / 20.0 * (y1 - y0))
        draw.line([x1, y, x1 + 6, y], fill="#1F77B4", width=2)
        draw.text((x1 + 12, y - 8), str(val), fill="#1F77B4", font=f_lbl)
    draw.text((x1 + 48, 230), "ms", fill="#1F77B4", font=f_lbl)

    quarters = ["Q1", "Q2", "Q3", "Q4"]
    xs = [x0 + 75 + i * 150 for i in range(4)]
    for x, q in zip(xs, quarters, strict=True):
        draw.text((x - 10, y1 + 12), q, fill="#111111", font=f_lbl)

    # Throughput (orange, left axis 50..100): Q1=62, Q2=74, Q3=86, Q4=78
    tp_vals = [62, 74, 86, 78]
    tp_pts = [(x, y1 - int((v - 50) / 50.0 * (y1 - y0))) for x, v in zip(xs, tp_vals, strict=True)]
    draw.line(tp_pts, fill="#D95F02", width=4)
    for (px, py), v in zip(tp_pts, tp_vals, strict=True):
        draw.ellipse([px - 5, py - 5, px + 5, py + 5], fill="#D95F02")
        draw.text((px - 10, py - 24), str(v), fill="#D95F02", font=f_lbl)

    # Latency (blue, right axis 0..20): Q1=14, Q2=11, Q3=6, Q4=9
    lat_vals = [14, 11, 6, 9]
    lat_pts = [(x, y1 - int(v / 20.0 * (y1 - y0))) for x, v in zip(xs, lat_vals, strict=True)]
    draw.line(lat_pts, fill="#1F77B4", width=4)
    for (px, py), v in zip(lat_pts, lat_vals, strict=True):
        draw.rectangle([px - 5, py - 5, px + 5, py + 5], fill="#1F77B4")
        draw.text((px - 8, py + 10), str(v), fill="#1F77B4", font=f_lbl)

    return _to_png_bytes(img)


def render_dashboard_kpi_grid() -> bytes:
    img = Image.new("RGB", (820, 440), "#F7F8FA")
    draw = ImageDraw.Draw(img)
    f_h = _load_font(20)
    f_b = _load_font(15)

    draw.text((28, 20), "Service Health & KPI Overview", fill="#111111", font=f_h)
    rows = [
        ("ingest-api", "HEALTHY", "#1E8E3E", "42 ms", "0.10%", "16"),
        ("search-router", "DEGRADED", "#D97706", "185 ms", "1.80%", "12"),
        ("alert-relay", "DOWN", "#DC2626", "990 ms", "14.50%", "0"),
    ]
    headers = ["Service", "Status", "p99_ms", "error_rate", "workers"]
    col_x = [32, 220, 390, 530, 680]
    draw.rectangle([20, 64, 800, 102], fill="#1F2937")
    for hx, title in zip(col_x, headers, strict=True):
        draw.text((hx, 74), title, fill="white", font=f_b)

    y = 120
    for svc, status, color, p99, err, workers in rows:
        draw.rectangle([20, y - 8, 800, y + 66], fill="white", outline="#D1D5DB", width=1)
        draw.text((col_x[0], y + 18), svc, fill="#111111", font=f_b)
        draw.rectangle([col_x[1], y + 12, col_x[1] + 120, y + 44], fill=color)
        draw.text((col_x[1] + 12, y + 18), status, fill="white", font=f_b)
        draw.text((col_x[2], y + 18), p99, fill="#111111", font=f_b)
        draw.text((col_x[3], y + 18), err, fill="#111111", font=f_b)
        draw.text((col_x[4], y + 18), workers, fill="#111111", font=f_b)
        y += 92

    return _to_png_bytes(img)


def render_degraded_invoice_ocr() -> bytes:
    img = Image.new("RGB", (760, 520), "#ECEBE6")
    draw = ImageDraw.Draw(img)
    f_h = _load_font(22)
    f_b = _load_font(16)

    ink = "#4A4A4A"
    draw.text((40, 30), "INVOICE #INV-9042", fill=ink, font=f_h)
    draw.text((40, 65), "Vendor: Cascade Optics Supply", fill=ink, font=f_b)
    draw.text((40, 92), "Date: 2025-11-12", fill=ink, font=f_b)
    draw.line([40, 128, 700, 128], fill=ink, width=2)

    draw.text((40, 142), "Item", fill=ink, font=f_b)
    draw.text((380, 142), "Qty", fill=ink, font=f_b)
    draw.text((480, 142), "Unit", fill=ink, font=f_b)
    draw.text((600, 142), "Amount", fill=ink, font=f_b)

    items = [
        ("Fiber Patch Cable 10m", "5", "$40.00", "$200.00"),
        ("QSFP28 Transceiver 100G", "3", "$450.00", "$1,350.00"),
        ("Rack Mount Tray", "2", "$150.00", "$300.00"),
    ]
    y = 185
    for desc, qty, unit, amt in items:
        draw.text((40, y), desc, fill=ink, font=f_b)
        draw.text((380, y), qty, fill=ink, font=f_b)
        draw.text((480, y), unit, fill=ink, font=f_b)
        draw.text((600, y), amt, fill=ink, font=f_b)
        y += 45

    draw.line([40, 335, 700, 335], fill=ink, width=1)
    draw.text((450, 355), "Subtotal:", fill=ink, font=f_b)
    draw.text((600, 355), "$1,850.00", fill=ink, font=f_b)
    draw.text((450, 390), "Tax (8%):", fill=ink, font=f_b)
    draw.text((600, 390), "$148.00", fill=ink, font=f_b)
    draw.text((450, 428), "Total Due:", fill=ink, font=f_h)
    draw.text((600, 428), "$1,998.00", fill=ink, font=f_h)

    rotated = img.rotate(-1.8, resample=Image.Resampling.BICUBIC, expand=False, fillcolor="#ECEBE6")
    return _to_png_bytes(rotated)


def render_ui_form_error_state() -> bytes:
    img = Image.new("RGB", (760, 460), "#F3F4F6")
    draw = ImageDraw.Draw(img)
    f_h = _load_font(18)
    f_b = _load_font(15)

    # Tabs: General (inactive), Security (active), Billing (inactive).
    tabs = [("General", False), ("Security", True), ("Billing", False)]
    tx = 40
    for label, active in tabs:
        fill = "#1D4ED8" if active else "#E5E7EB"
        txt_fill = "white" if active else "#374151"
        draw.rectangle([tx, 30, tx + 140, 70], fill=fill)
        draw.text((tx + 28, 42), label, fill=txt_fill, font=f_b)
        tx += 155

    draw.rectangle([40, 70, 720, 420], fill="white", outline="#D1D5DB", width=2)
    draw.text((70, 100), "Account Security Settings", fill="#111111", font=f_h)

    draw.text((70, 150), "New Password", fill="#374151", font=f_b)
    draw.rectangle([70, 178, 520, 218], fill="white", outline="#DC2626", width=2)
    draw.text((85, 190), "********", fill="#111111", font=f_b)
    draw.text((70, 228), "Error: Password must be at least 12 characters", fill="#DC2626", font=f_b)

    # Disabled Save Changes button.
    draw.rectangle([70, 310, 240, 356], fill="#9CA3AF", outline="#6B7280", width=1)
    draw.text((95, 324), "Save Changes", fill="#E5E7EB", font=f_b)
    draw.text((255, 326), "(Disabled)", fill="#6B7280", font=f_b)

    return _to_png_bytes(img)


def render_two_screenshot_diff() -> tuple[bytes, bytes]:
    def _draw_state(title: str, workers: str, autoscale: str, queue: str, cache_hit: str) -> bytes:
        img = Image.new("RGB", (680, 360), "white")
        draw = ImageDraw.Draw(img)
        f_h = _load_font(20)
        f_b = _load_font(16)
        draw.rectangle([0, 0, 680, 56], fill="#111827")
        draw.text((24, 16), title, fill="white", font=f_h)

        cards = [
            ("Workers", workers),
            ("Auto-Scale", autoscale),
            ("Queue Depth", queue),
            ("Cache Hit Rate", cache_hit),
        ]
        positions = [(32, 90), (356, 90), (32, 220), (356, 220)]
        for (x, y), (lbl, val) in zip(positions, cards, strict=True):
            draw.rectangle([x, y, x + 290, y + 100], fill="#F9FAFB", outline="#D1D5DB", width=2)
            draw.text((x + 18, y + 18), lbl, fill="#4B5563", font=f_b)
            draw.text((x + 18, y + 52), val, fill="#111111", font=f_h)
        return _to_png_bytes(img)

    before = _draw_state("Cluster Snapshot A (Before)", "12", "OFF", "42", "94.2%")
    after = _draw_state("Cluster Snapshot B (After)", "16", "ON", "19", "94.2%")
    return before, after


def render_architecture_topology_trace() -> bytes:
    img = Image.new("RGB", (880, 360), "white")
    draw = ImageDraw.Draw(img)
    f_h = _load_font(18)
    f_b = _load_font(14)

    draw.text((24, 18), "Production Request Topology", fill="#111111", font=f_h)
    nodes = [
        (40, 140, "Gateway", ":443", "#DBEAFE", "#1D4ED8"),
        (250, 140, "Auth", ":8443", "#DBEAFE", "#1D4ED8"),
        (470, 140, "Ledger", ":9090", "#FEE2E2", "#DC2626"),
        (690, 140, "Postgres", ":5432", "#DCFCE7", "#15803D"),
    ]
    for x, y, name, port, fill, outline in nodes:
        draw.rectangle([x, y, x + 150, y + 86], fill=fill, outline=outline, width=3)
        draw.text((x + 24, y + 18), name, fill="#111111", font=f_h)
        draw.text((x + 24, y + 48), port, fill="#374151", font=f_b)

    # Healthy arrows Gateway -> Auth and Ledger -> Postgres.
    draw.line([190, 183, 250, 183], fill="#15803D", width=4)
    draw.text((200, 158), "OK", fill="#15803D", font=f_b)

    # Degraded dashed red link Auth -> Ledger.
    for seg_x in range(400, 466, 12):
        draw.line([seg_x, 183, min(seg_x + 7, 470), 183], fill="#DC2626", width=4)
    draw.text((396, 120), "DEGRADED (503)", fill="#DC2626", font=f_b)

    draw.line([620, 183, 690, 183], fill="#15803D", width=4)
    draw.text((638, 158), "OK", fill="#15803D", font=f_b)

    return _to_png_bytes(img)
