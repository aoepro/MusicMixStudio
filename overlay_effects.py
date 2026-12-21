"""Khối Hiệu Ứng Nhạc: clip hiệu ứng CC0 (DAEDAL) nền đen, lặp liền mạch.

Ghép bằng blend `screen` lên khung hình. Chế độ ngẫu nhiên theo bài: đổi hiệu ứng ở đầu
mỗi bài (mờ 1 giây hai đầu mỗi đoạn); video quá dài thì gộp bớt đoạn để số đầu vào
FFmpeg không vượt MAX_SEGMENTS.
"""
from overlay_blocks import asset_dir

RANDOM_LABEL = "Ngẫu nhiên"
EFFECTS = (
    ("Bokeh ấm", "bokeh_01_warm.mp4"),
    ("Đèn cổ tích", "bokeh_02_fairy_lights.mp4"),
    ("Bokeh đêm lạnh", "bokeh_03_cool_night.mp4"),
    ("Bokeh lục giác", "bokeh_04_hexagon.mp4"),
    ("Bokeh trái tim", "bokeh_05_hearts.mp4"),
    ("Bokeh đèn vàng", "bokeh_09_tungsten.mp4"),
    ("Sương mơ", "bokeh_10_dream_haze.mp4"),
    ("Bụi bay", "particles_06_floating_dust.mp4"),
    ("Tuyết nhẹ", "particles_07_soft_snow.mp4"),
    ("Tàn lửa", "particles_08_rising_embers.mp4"),
    ("Tia sáng xanh quét", "flare_01_blue_sweep.mp4"),
    ("Tia sáng ấm quét", "flare_02_warm_sweep.mp4"),
    ("Quầng sáng ma", "flare_03_ghosts.mp4"),
    ("Xung sáng xanh", "flare_04_blue_pulse.mp4"),
    ("Nắng ấm góc khung", "flare_06_warm_sun.mp4"),
    ("Ánh hoàng hôn", "leak_03_golden_hour.mp4"),
    ("Ánh xanh ngọc", "leak_05_teal_chill.mp4"),
    ("Ánh đào nhạt", "leak_07_peach_soft.mp4"),
)
EFFECT_NAMES = tuple(e[0] for e in EFFECTS)
DEFAULT_OFF = (
    "Bokeh trái tim", "Tuyết nhẹ", "Tia sáng xanh quét", "Tia sáng ấm quét",
    "Quầng sáng ma", "Xung sáng xanh", "Nắng ấm góc khung", "Ánh hoàng hôn",
    "Ánh xanh ngọc", "Ánh đào nhạt",
)
# Clip ánh sáng (leak) rất chói, giảm độ đậm khi trộn.
OPACITY_SCALE = {
    "leak_03_golden_hour.mp4": 0.3,
    "leak_05_teal_chill.mp4": 0.3,
    "leak_07_peach_soft.mp4": 0.3,
}
MAX_SEGMENTS = 40
FADE = 1.0


def asset_file(index):
    return asset_dir() / "effects" / EFFECTS[index][1]


def plan_effects(pool, songs, target, per_song, rng):
    """[(bắt_đầu, kết_thúc, số_hiệu_ứng)] phủ kín 0..target.

    pool: các số hiệu ứng được dùng. songs: [(bắt_đầu, kết_thúc)] của từng bài.
    per_song: đổi hiệu ứng theo bài. Đoạn ngắn hơn 2*FADE bị gộp vào đoạn trước.
    """
    pool = list(pool)
    if not pool:
        return []
    if not per_song or len(pool) == 1 or len(songs) <= 1:
        return [(0.0, float(target), rng.choice(pool))]
    cuts = [0.0] + [s for s, _e in songs[1:] if 0 < s < target]
    merged = [cuts[0]]
    for c in cuts[1:]:
        if c - merged[-1] >= 2 * FADE:
            merged.append(c)
    if len(merged) > MAX_SEGMENTS:
        step = len(merged) / MAX_SEGMENTS
        merged = [merged[int(i * step)] for i in range(MAX_SEGMENTS)]
    plan = []
    last = None
    for k, start in enumerate(merged):
        end = merged[k + 1] if k + 1 < len(merged) else float(target)
        index = rng.choice([i for i in pool if i != last] or pool)
        plan.append((round(start, 3), round(end, 3), index))
        last = index
    return plan


def effect_filters(first_input, current, plan, width, height, opacity):
    """Đoạn filter_complex cho hiệu ứng. Trả (graph, nhãn, số đầu vào kế tiếp).

    Mỗi đoạn một đầu vào đã `-stream_loop -1`, nối bằng concat (hoặc tpad nếu 1 đoạn),
    đổi sang gbrp rồi blend screen lên `current`.
    """
    parts = []
    labels = []

    def k_opacity(index, base):
        return min(1.0, base * OPACITY_SCALE.get(EFFECTS[index][1], 1.0))

    def dim(k):
        if k >= 0.999:
            return ""
        return f",lutrgb=r='val*{k:.4f}':g='val*{k:.4f}':b='val*{k:.4f}'"

    for k, (start, end, _index) in enumerate(plan):
        frames = max(1, round(end * 30) - round(start * 30))
        length = frames / 30
        fade = min(FADE, length / 2)
        scale = f"scale={width}:{height}:flags=bicubic," if (width, height) != (1920, 1080) else ""
        parts.append(
            f"[{first_input + k}:v]fps=30,{scale}"
            f"trim=end_frame={frames},setpts=PTS-STARTPTS,"
            f"fade=t=in:st=0:d={fade:g},"
            f"fade=t=out:st={length - fade:.3f}:d={fade:g},"
            f"format=gbrp{dim(k_opacity(_index, opacity))}[fx{k}]"
        )
        labels.append(f"[fx{k}]")
    if len(plan) == 1:
        parts.append("[fx0]tpad=stop_mode=clone:stop_duration=1[fxmix]")
    else:
        parts.append("".join(labels) + f"concat=n={len(plan)}:v=1:a=0,tpad=stop_mode=clone:stop_duration=1[fxmix]")
    parts.append(f"[{current}]format=gbrp[fxbase]")
    parts.append("[fxbase][fxmix]blend=all_mode=screen:shortest=1[fxo]")
    return parts, "fxo", first_input + len(plan)
