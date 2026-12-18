"""Khối Nút Kêu Gọi (Like / Share / Subscribe / Chuông / Follow).

Các bộ nút là clip nền trong suốt làm sẵn trong assets/cta. Mỗi clip được lặp vô hạn
trong FFmpeg và chỉ bật trong các cửa sổ thời gian ngắn rải đều video, nên video vài giờ
vẫn chỉ tốn tối đa 4 đầu vào nhỏ.
"""
import math
import sys
from pathlib import Path

from PIL import ImageFont

CTA_CLIPS = (
    ("Bộ nút 1 (giữa dưới)", "set_a.webm", 142),
    ("Bộ nút 2 (giữa dưới)", "set_b.webm", 238),
    ("Bộ nút 3 (phải dưới)", "set_c.webm", 484),
    ("Bộ nút 4 (phải dưới)", "set_e.webm", 672),
)
CTA_NAMES = tuple(c[0] for c in CTA_CLIPS)
# Mỗi bộ nút chỉ hợp một góc; người dùng vẫn chọn được góc khác nhưng chỉ có tác dụng
# với bộ nút không có góc cố định.
CTA_FIXED_CORNER = {
    "set_a.webm": "Giữa dưới",
    "set_b.webm": "Giữa dưới",
    "set_c.webm": "Phải dưới",
    "set_e.webm": "Phải dưới",
}
# Chiều cao bộ nút theo tỉ lệ chiều cao khung hình.
CTA_SIZE = {"set_a.webm": 0.085, "set_b.webm": 0.09, "set_c.webm": 0.2, "set_e.webm": 0.26}
CTA_CORNERS = ("Giữa dưới", "Phải dưới", "Trái dưới", "Phải trên", "Trái trên")
CTA_HEIGHT = 0.085
CTA_FPS = 30
CTA_DURATIONS = {"set_a.webm": 6.3, "set_b.webm": 11.875, "set_c.webm": 7.3, "set_e.webm": 7.334}
FONTS = ("C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf", "segoeuib.ttf", "arialbd.ttf")


def asset_dir():
    """Thư mục assets: cạnh mã nguồn khi chạy thử, hoặc trong _MEIPASS khi đã đóng gói."""
    base = getattr(sys, "_MEIPASS", None)
    return (Path(base) if base else Path(__file__).resolve().parent) / "assets"


def cta_slot(index):
    """Độ dài (giây) của clip bộ nút thứ index."""
    return CTA_DURATIONS[CTA_CLIPS[index][1]]


def cta_schedule(enabled, target, min_gap, max_gap, rng):
    """[(giây_bắt_đầu, số_bộ_nút)] — cứ cách min_gap..max_gap giây lại hiện một bộ nút.

    enabled: các số bộ nút được bật. Không lặp bộ vừa hiện nếu còn bộ khác.
    Mốc bắt đầu làm tròn lên bội số độ dài clip để clip lặp vô hạn luôn vào từ đầu clip.
    """
    enabled = list(enabled)
    result = []
    if not enabled:
        return result
    t, last = 0.0, None
    while True:
        t += rng.uniform(min_gap, max_gap)
        pool = [i for i in enabled if i != last] or enabled
        index = rng.choice(pool)
        slot = cta_slot(index)
        start = round(math.ceil(t / slot) * slot, 3)
        if start + slot > target:
            return result
        last = index
        result.append((start, index))
        t = start + slot


def _font(size):
    for name in FONTS:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def cta_margins(height, camera_on):
    """(lề ngang, lề trên, lề dưới) px. Lề dưới chừa thanh điều khiển YouTube (~11%);
    khi bật khung máy quay thì chừa thêm hàng REC/nhãn và hàng ISO/MENU."""
    if camera_on:
        return round(height * 0.06), round(height * 0.12), round(height * 0.15)
    return round(height * 0.04), round(height * 0.06), round(height * 0.11)


def cta_position(corner, margins):
    """Biểu thức x, y cho bộ lọc overlay (W,H khung nền; w,h clip)."""
    mx, mt, mb = margins
    left, right = f"{mx}", f"W-w-{mx}"
    top, bottom = f"{mt}", f"H-h-{mb}"
    table = {
        "Phải dưới": (right, bottom),
        "Trái dưới": (left, bottom),
        "Phải trên": (right, top),
        "Trái trên": (left, top),
        "Giữa dưới": ("(W-w)/2", bottom),
    }
    return table.get(corner, (right, bottom))


def cta_enable(windows, slot):
    """Biểu thức enable: các cửa sổ [bắt đầu, bắt đầu + độ dài clip)."""
    return "+".join(f"between(t,{start:g},{start + slot:g})" for start in windows)


def cta_scale_filter(index, height):
    """Bộ lọc đưa clip về cỡ nút hợp lý theo chiều cao video."""
    factor = height * CTA_SIZE.get(CTA_CLIPS[index][1], CTA_HEIGHT) / CTA_CLIPS[index][2]
    return f"scale=trunc(iw*{factor:.5f}/2)*2:-2:flags=lanczos"


def cta_corner_for(index, chosen):
    """Góc hiển thị: bộ nút có góc cố định, chosen chỉ dùng khi không có."""
    return CTA_FIXED_CORNER.get(CTA_CLIPS[index][1], chosen)
