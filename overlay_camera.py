"""Khối Khung Máy Quay Live: khung bo góc, REC nhấp nháy, đồng hồ timecode chạy thật,
nhãn, pin, ISO/F, MENU.

Phần tĩnh vẽ một lần bằng Pillow thành PNG; chấm REC là ảnh nhỏ bật/tắt theo thời gian;
đồng hồ do FFmpeg drawtext vẽ theo thời gian video (HH:MM:SS:FF, 30 fps).
"""
from pathlib import Path

from PIL import Image, ImageDraw

from overlay_blocks import _font, asset_dir

CAM_PARTS = ("Khung bo góc", "Chấm REC", "Đồng hồ", "Nhãn chất lượng", "Pin", "ISO / F", "MENU")
CAM_DEFAULTS = {"label": "", "iso": "400", "f": "2.8", "speed": "1/60", "awb": "AWB"}
CLOCK_FONTS = ("C:/Windows/Fonts/consolab.ttf", "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf")
CAM_CLIPS = (
    ("Kiểu 1 · REC, ISO, 5600K, đồng hồ (ưu tiên)", "cam2.webm"),
    ("Kiểu 2 · REC + đồng hồ", "cam1.webm"),
    ("Kiểu 3 · có thanh âm lượng", "cam3.webm"),
    ("Kiểu 4 · góc vuông + REC", "cam4.webm"),
    ("Kiểu 5 · HUD hiện đại", "cam5.webm"),
    ("Kiểu 6 · viewfinder 4K", "cam6.webm"),
    ("Kiểu 7 · camcorder VHS", "cam7.webm"),
    ("Kiểu 8 · camcorder + timer", "cam8.webm"),
)
CAM_STYLES = ("Tự vẽ (chỉnh được từng phần)",) + tuple(c[0] for c in CAM_CLIPS)
SCALE = 2


def cam_default_label(height):
    if height <= 1080:
        return "HD 30FPS"
    if height <= 1440:
        return "QHD 30FPS"
    return "4K 30FPS"


def _escape_font(path):
    return str(path).replace("\\", "/").replace(":", "\\:")


def _clock_font():
    for name in CLOCK_FONTS:
        if Path(name).is_file():
            return name
    return None


def _shadow_text(draw, xy, text, font, offset=2):
    x, y = xy
    draw.text((x + offset, y + offset), text, font=font, fill=(0, 0, 0, 150))
    draw.text((x, y), text, font=font, fill=(255, 255, 255, 255))


def build_camera(parts, texts, width, height):
    """Trả về dict: static (RGBA toàn khung hoặc None), dot (ảnh chấm REC hoặc None),
    dot_xy, clock (x, y, cỡ chữ hoặc None)."""
    parts = list(parts) + [False] * (len(CAM_PARTS) - len(parts))
    frame_on, rec_on, clock_on, label_on, battery_on, info_on, menu_on = parts[:7]
    H, W, S = height, width, SCALE
    m, pad = int(H * 0.035), int(H * 0.03)
    fs = max(14, int(H * 0.036))
    font = _font(fs * S)
    small = _font(int(fs * 0.8) * S)
    canvas = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    drawn = False
    result = {"static": None, "dot": None, "dot_xy": (0, 0), "clock": None}
    line = max(2, int(H / 300)) * S

    if frame_on:
        draw.rounded_rectangle(
            (m * S, m * S, (W - m) * S, (H - m) * S),
            radius=int(H * 0.045) * S, outline=(255, 255, 255, 215), width=line,
        )
        drawn = True
    x0, y0 = m + pad, m + pad
    cursor = x0
    if rec_on:
        d = int(fs * 0.75)
        dot = Image.new("RGBA", (d * S, d * S), (0, 0, 0, 0))
        ImageDraw.Draw(dot).ellipse((0, 0, d * S - 1, d * S - 1), fill=(235, 30, 30, 255))
        result["dot"] = dot.resize((d, d), Image.Resampling.LANCZOS)
        result["dot_xy"] = (x0, y0 + int(fs * 0.22))
        text_x = x0 + d + int(fs * 0.35)
        _shadow_text(draw, (text_x * S, y0 * S), "REC", font)
        cursor = text_x + int(font.getlength("REC") / S) + int(fs * 0.7)
        drawn = True
    if clock_on:
        result["clock"] = (cursor, y0 + int(fs * 0.3), fs)
    right = W - m - pad
    if battery_on:
        bw, bh = int(fs * 1.6), int(fs * 0.8)
        bx = right - bw - int(fs * 0.15)
        by = y0 + int(fs * 0.2)
        draw.rounded_rectangle(
            (bx * S, by * S, (bx + bw) * S, (by + bh) * S),
            radius=int(bh * 0.2) * S, outline=(255, 255, 255, 255), width=max(2, fs // 12) * S,
        )
        draw.rectangle(
            ((bx + bw) * S, (by + bh * 0.3) * S,
             (bx + bw + fs * 0.15) * S, (by + bh * 0.7) * S),
            fill=(255, 255, 255, 255),
        )
        cell = (bw - fs * 0.26) / 3
        for k in range(3):
            left = bx + fs * 0.13 + k * cell
            draw.rectangle(
                (left * S, (by + fs * 0.13) * S,
                 (left + cell - fs * 0.07) * S, (by + bh - fs * 0.13) * S),
                fill=(120, 230, 150, 255),
            )
        right = bx - int(fs * 0.5)
        drawn = True
    if label_on:
        text = (texts.get("label") or "").strip() or cam_default_label(H)
        tw = int(font.getlength(text) / S)
        cx0 = right - tw - int(fs * 0.6)
        cy0 = y0 - int(fs * 0.08)
        draw.rounded_rectangle(
            (cx0 * S, cy0 * S, right * S, (cy0 + fs * 1.3) * S),
            radius=int(fs * 0.3) * S, fill=(0, 0, 0, 120), outline=(255, 255, 255, 220),
            width=max(2, fs // 14) * S,
        )
        draw.text((cx0 * S + int(fs * 0.3) * S, cy0 * S + int(fs * 0.12) * S), text,
                  font=font, fill=(255, 255, 255, 255))
        drawn = True
    bottom = H - m - pad - int(fs * 1.2)
    if info_on:
        iso = texts.get("iso", CAM_DEFAULTS["iso"])
        fnum = texts.get("f", CAM_DEFAULTS["f"])
        speed = texts.get("speed", CAM_DEFAULTS["speed"])
        awb = texts.get("awb", CAM_DEFAULTS["awb"])
        tx = x0 * S
        ty = (bottom - fs * 1.1) * S
        _shadow_text(draw, (tx, ty), f"ISO {iso}", small)
        _shadow_text(draw, (tx + int(small.getlength(f"ISO {iso} ") + fs * 0.5 * S), ty), f"F{fnum}", small)
        _shadow_text(draw, (tx, ty + int(fs * 1.05 * S)), speed, small)
        _shadow_text(draw, (tx, ty + int(fs * 2.1 * S)), f"5600K  {awb}", small)
        drawn = True
    if menu_on:
        _shadow_text(draw, ((right - small.getlength("MENU") / S) * S, (bottom - fs * 1.1) * S),
                     "MENU", small)
        drawn = True
    if drawn:
        result["static"] = canvas.resize((W, H), Image.Resampling.LANCZOS)
    return result


def style_file(index):
    return asset_dir() / "camera" / CAM_CLIPS[index - 1][1]


def camera_filters(first_input, current, cam, static_path, dot_path):
    """Đoạn filter_complex ghép khung máy quay. Trả (danh sách đoạn, nhãn, số đầu vào kế tiếp)."""
    graph = []
    nxt = first_input
    to_yuva = "scale=out_color_matrix=bt709:out_range=tv,format=yuva420p"
    if static_path:
        graph += [
            f"[{nxt}:v]{to_yuva}[camS]",
            f"[{current}][camS]overlay=0:0[camA]",
        ]
        current = "camA"
        nxt += 1
    if dot_path:
        x, y = cam["dot_xy"]
        graph += [
            f"[{nxt}:v]{to_yuva}[camD]",
            f"[{current}][camD]overlay=x={x}:y={y}:enable='lt(mod(t,1),0.65)'[camB]",
        ]
        current = "camB"
        nxt += 1
    if cam["clock"]:
        x, y, size = cam["clock"]
        font = _clock_font()
        face = f"fontfile='{_escape_font(font)}':" if font else ""
        graph.append(
            f"[{current}]drawtext={face}timecode='00\\:00\\:00\\:00':timecode_rate=30:x={x}:y={y}"
            f":fontsize={size}:fontcolor=white:shadowcolor=black@0.6:shadowx=2:shadowy=2[camC]"
        )
        current = "camC"
    return graph, current, nxt
