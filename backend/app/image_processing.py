"""Image conversion to webp and watermark compositing (SVG or PNG) with Pillow + cairosvg."""
import io
from dataclasses import dataclass

import cairosvg
from PIL import Image

Image.MAX_IMAGE_PIXELS = 200_000_000  # large scans OK, but refuse decompression bombs

POSITIONS = {"center", "top-left", "top-right", "bottom-left", "bottom-right", "tile"}


@dataclass
class WatermarkSpec:
    data: bytes
    kind: str  # "svg" | "png"
    opacity: float = 0.25
    position: str = "center"
    scale: float = 0.6  # watermark width as a fraction of the page width


def to_webp(image: Image.Image, quality: int = 92) -> bytes:
    rgb = image.convert("RGB")
    buf = io.BytesIO()
    rgb.save(buf, format="WEBP", quality=quality, method=6)
    return buf.getvalue()


def to_jpeg(image: Image.Image, max_side: int = 1600, quality: int = 85) -> bytes:
    """Small JPEG copy for the OpenAI vision call (cheaper tokens, less memory)."""
    img = image.convert("RGB")
    w, h = img.size
    longest = max(w, h)
    if longest > max_side:
        s = max_side / longest
        img = img.resize((max(1, int(w * s)), max(1, int(h * s))), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality, optimize=True)
    return buf.getvalue()


def load_image_from_bytes(data: bytes) -> Image.Image:
    img = Image.open(io.BytesIO(data))
    img.load()
    return img


def _render_watermark(spec: WatermarkSpec, target_width: int) -> Image.Image:
    """Rasterize the watermark at `target_width`, preserving its aspect ratio."""
    target_width = max(8, int(target_width))
    if spec.kind == "svg":
        png = cairosvg.svg2png(bytestring=spec.data, output_width=target_width)
        wm = Image.open(io.BytesIO(png)).convert("RGBA")
    else:
        wm = Image.open(io.BytesIO(spec.data)).convert("RGBA")
        ratio = target_width / wm.width
        wm = wm.resize((target_width, max(1, int(wm.height * ratio))), Image.LANCZOS)
    return wm


def _apply_opacity(layer: Image.Image, opacity: float) -> Image.Image:
    opacity = max(0.0, min(1.0, opacity))
    a = layer.getchannel("A").point(lambda px: int(px * opacity))
    layer.putalpha(a)
    return layer


def _position_box(position: str, base_size, wm_size, margin: int):
    bw, bh = base_size
    ww, wh = wm_size
    return {
        "center": ((bw - ww) // 2, (bh - wh) // 2),
        "top-left": (margin, margin),
        "top-right": (bw - ww - margin, margin),
        "bottom-left": (margin, bh - wh - margin),
        "bottom-right": (bw - ww - margin, bh - wh - margin),
    }.get(position, ((bw - ww) // 2, (bh - wh) // 2))


def composite_watermark(base_webp_bytes: bytes, spec: WatermarkSpec) -> bytes:
    """Overlay the watermark on a base webp image; return webp bytes."""
    base = Image.open(io.BytesIO(base_webp_bytes)).convert("RGBA")
    bw, bh = base.size
    position = (spec.position or "center").lower()
    if position not in POSITIONS:
        position = "center"
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))

    if position == "tile":
        tile_w = max(16, int(bw * min(spec.scale, 0.5)))
        wm = _apply_opacity(_render_watermark(spec, tile_w), spec.opacity)
        gap_x, gap_y = int(wm.width * 0.35), int(wm.height * 1.2)
        row = 0
        for y in range(-wm.height // 2, bh, wm.height + gap_y):
            offset = (wm.width + gap_x) // 2 if row % 2 else 0
            for x in range(-offset, bw, wm.width + gap_x):
                overlay.alpha_composite(wm, (max(x, 0), max(y, 0)), (max(-x, 0), max(-y, 0)))
            row += 1
    else:
        wm = _apply_opacity(_render_watermark(spec, bw * spec.scale), spec.opacity)
        if wm.height > bh:  # very wide page vs tall mark: fit height instead
            ratio = bh / wm.height
            wm = wm.resize((max(1, int(wm.width * ratio)), bh), Image.LANCZOS)
        margin = int(min(bw, bh) * 0.04)
        overlay.alpha_composite(wm, _position_box(position, base.size, wm.size, margin))

    result = Image.alpha_composite(base, overlay)
    buf = io.BytesIO()
    result.convert("RGB").save(buf, format="WEBP", quality=92, method=6)
    return buf.getvalue()


def sample_page(width: int = 850, height: int = 1100) -> Image.Image:
    """A synthetic COA-like page for the Settings watermark preview."""
    from PIL import ImageDraw

    img = Image.new("RGB", (width, height), "white")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, width, 90], fill=(17, 17, 17))
    d.text((40, 35), "CERTIFICATE OF ANALYSIS", fill="white")
    y = 140
    for i in range(16):
        d.rectangle([40, y, width - 40, y + 1], fill=(225, 225, 225))
        d.rectangle([40, y + 14, 40 + (i * 37 % 300) + 180, y + 24], fill=(200, 200, 200))
        d.rectangle([width - 220, y + 14, width - 60, y + 24], fill=(215, 215, 215))
        y += 52
    d.rectangle([40, height - 160, 360, height - 60], outline=(190, 190, 190), width=2)
    return img
