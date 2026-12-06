from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

from stackbench.tracks.vision.renderer import PILLOW_AVAILABLE

if PILLOW_AVAILABLE:
    from PIL import Image, ImageDraw, ImageEnhance, ImageFont


PROPERTIES_FIXTURES_DIR = (
    Path(__file__).resolve().parent.parent.parent.parent / "fixtures" / "vision" / "properties"
)


def load_properties_manifest(root: Path = PROPERTIES_FIXTURES_DIR) -> dict[str, Any] | None:
    manifest_path = root / "MANIFEST.json"
    if not manifest_path.is_file():
        return None
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not data.get("properties"):
        return None
    return data


def _load_font(size: int) -> Any:
    for path in (
        "/System/Library/Fonts/Helvetica.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _fit_tile(img: Any, width: int, height: int) -> Any:
    src = img.convert("RGB")
    sw, sh = src.size
    target_ratio = width / float(height)
    src_ratio = sw / float(sh)
    if src_ratio > target_ratio:
        new_w = int(round(sh * target_ratio))
        left = (sw - new_w) // 2
        src = src.crop((left, 0, left + new_w, sh))
    else:
        new_h = int(round(sw / target_ratio))
        top = (sh - new_h) // 2
        src = src.crop((0, top, sw, top + new_h))
    return src.resize((width, height), Image.Resampling.LANCZOS)


def _draw_badge(draw: Any, x: int, y: int, label: str, font: Any) -> None:
    pad_x, pad_y = 10, 5
    bbox = draw.textbbox((0, 0), label, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.rectangle([x, y, x + tw + 2 * pad_x, y + th + 2 * pad_y], fill=(15, 23, 42))
    draw.text((x + pad_x, y + pad_y - 1), label, fill=(255, 255, 255), font=font)


def compose_contact_sheet(
    image_paths: list[Path],
    *,
    cols: int,
    rows: int,
    header_label: str,
    tile_size: tuple[int, int] = (360, 270),
    transforms: dict[int, str] | None = None,
    phone_degrade: bool = False,
) -> bytes:
    """Compose a blinded numbered contact sheet as PNG bytes (zero price/tier spoilers)."""
    if not PILLOW_AVAILABLE:
        raise RuntimeError("Pillow is required to compose contact sheets")

    tw, th = tile_size
    gap = 10
    header_h = 44
    canvas_w = cols * tw + (cols + 1) * gap
    canvas_h = header_h + rows * th + (rows + 1) * gap

    canvas = Image.new("RGB", (canvas_w, canvas_h), (244, 246, 249))
    draw = ImageDraw.Draw(canvas)
    header_font = _load_font(20)
    badge_font = _load_font(16)

    draw.rectangle([0, 0, canvas_w, header_h], fill=(15, 23, 42))
    draw.text((16, 10), header_label, fill=(248, 250, 252), font=header_font)

    tmap = transforms or {}
    for idx, img_path in enumerate(image_paths[: cols * rows]):
        r = idx // cols
        c = idx % cols
        x0 = gap + c * (tw + gap)
        y0 = header_h + gap + r * (th + gap)
        with Image.open(img_path) as im:
            raw = im.convert("RGB")
            mode = tmap.get(idx)
            if mode == "crop_warm":
                w, h = raw.size
                raw = raw.crop((int(w * 0.08), int(h * 0.06), int(w * 0.90), int(h * 0.92)))
                raw = ImageEnhance.Color(raw).enhance(1.18)
                raw = ImageEnhance.Brightness(raw).enhance(0.93)
            elif mode == "crop_cool":
                w, h = raw.size
                raw = raw.crop((int(w * 0.10), int(h * 0.08), int(w * 0.94), int(h * 0.94)))
                raw = ImageEnhance.Contrast(raw).enhance(1.15)
                raw = ImageEnhance.Brightness(raw).enhance(1.06)

            if phone_degrade:
                # Simulate vertical phone snapshot: dark letterboxed sidebars, dim uneven warm cast, slight tilt.
                w, h = raw.size
                center_w = int(w * 0.56)
                left = (w - center_w) // 2
                narrow = raw.crop((left, int(h * 0.06), left + center_w, int(h * 0.96)))
                narrow = ImageEnhance.Brightness(narrow).enhance(0.68)
                narrow = ImageEnhance.Contrast(narrow).enhance(0.84)
                narrow = ImageEnhance.Color(narrow).enhance(0.82)
                narrow = narrow.rotate(2.2, resample=Image.Resampling.BICUBIC, fillcolor=(24, 24, 26))
                tile = Image.new("RGB", (tw, th), (24, 24, 26))
                nw = int(tw * 0.58)
                resized = narrow.resize((nw, th), Image.Resampling.LANCZOS)
                tile.paste(resized, ((tw - nw) // 2, 0))
            else:
                tile = _fit_tile(raw, tw, th)

        canvas.paste(tile, (x0, y0))
        _draw_badge(draw, x0 + 8, y0 + 8, str(idx + 1), badge_font)

    buf = io.BytesIO()
    canvas.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def spearman_rank_correlation(rank_a: list[int], rank_b: list[int]) -> float:
    if len(rank_a) != len(rank_b) or len(rank_a) < 2:
        return 0.0
    n = len(rank_a)
    d2 = sum((a - b) ** 2 for a, b in zip(rank_a, rank_b, strict=True))
    return 1.0 - (6.0 * d2) / (n * (n * n - 1))
