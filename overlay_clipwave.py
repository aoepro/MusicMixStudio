"""Sóng nhạc từ clip: hoạt ảnh nền đen làm sẵn, trộn lên video bằng blend `screen`.

Vòng tròn đặt giữa màn hình, sóng ngang sát mép dưới (line-purple ở giữa, bars-white sát đáy).
Không phụ thuộc nhạc thật; mỗi lúc chỉ một clip, đổi ở đầu bài (đoạn dài chia nhỏ MAX_SPAN).
"""
import sys
from pathlib import Path

CLIPS = (
    ("ring-neon", "Vòng tia sáng xanh - hồng", "circle", 1.0018552875695732),
    ("ring-dots-bold", "Vòng chấm trắng đậm", "circle", 0.9007263922518159),
    ("ring-blue", "Vòng xanh dương mảnh", "circle", 1.0),
    ("ring-dots-thin", "Vòng chấm trắng mảnh", "circle", 0.9613636363636363),
    ("line-purple", "Sóng ngang tím", "line", 2.967032967032967),
    ("bars-white", "Cột trắng (equalizer)", "line", 2.3376623376623376),
)
NAMES = tuple(c[1] for c in CLIPS)
DEFAULT_CIRCLE_SIZE = 70
DEFAULT_LINE_SIZE = 60
DEFAULT_OPACITY = 100
CENTER_LINES = ("line-purple",)
CENTER_MARGIN = 0.055
BOTTOM_MARGIN = 0.012
MAX_SPAN = 120.0


def asset_file(index):
    base = getattr(sys, "_MEIPASS", None)
    root = Path(base) if base else Path(__file__).resolve().parent
    return root / "assets" / "wave" / (CLIPS[index][0] + ".mp4")


def _even(value, low=2):
    return max(low, int(value) // 2 * 2)


def placement(index, width, height, circle_size, line_size):
    """(w, h, x, y) của clip đã co dãn trong khung width x height."""
    kind, aspect = CLIPS[index][2], CLIPS[index][3]
    if kind == "circle":
        h = _even(height * circle_size / 100)
        w = _even(h * aspect)
        if w > width:
            w = _even(width)
            h = _even(w / aspect)
        return (w, h, _even((width - w) / 2, 0), _even((height - h) / 2, 0))
    w = _even(width * line_size / 100)
    h = _even(w / aspect)
    x = _even((width - w) / 2, 0)
    if CLIPS[index][0] in CENTER_LINES:
        return (w, h, x, _even(height - h / 2 - height * CENTER_MARGIN, 0))
    return (w, h, x, max(0, _even(height - h - height * BOTTOM_MARGIN, 0)))


def plan_waves(pool, songs, target, rng):
    """[(bắt_đầu, kết_thúc, số_clip)] phủ 0..target, mỗi lúc đúng một clip."""
    pool = list(pool)
    if not pool:
        return []
    cuts = [0.0] + [s for s, _e in songs[1:] if 0 < s < target]
    bounds = []
    for k, start in enumerate(cuts):
        end = cuts[k + 1] if k + 1 < len(cuts) else float(target)
        parts = max(1, int(-(-(end - start) // MAX_SPAN)))
        for j in range(parts):
            bounds.append(start + (end - start) * j / parts)
    bounds.append(float(target))
    plan = []
    last = None
    for k in range(len(bounds) - 1):
        if bounds[k + 1] - bounds[k] < 0.5 and plan:
            plan[-1] = (plan[-1][0], round(bounds[k + 1], 3), plan[-1][2])
            continue
        index = rng.choice([i for i in pool if i != last] or pool)
        plan.append((round(bounds[k], 3), round(bounds[k + 1], 3), index))
        last = index
    return plan


def used_clips(plan):
    return sorted({index for _a, _b, index in plan})


def wave_filters(first_input, current, plan, width, height, circle_size, line_size, opacity):
    """Đoạn filter_complex cho sóng nhạc. Trả (danh sách đoạn, nhãn đầu ra)."""
    graph = []
    alpha = min(1.0, max(0.05, opacity / 100))
    for k, index in enumerate(used_clips(plan)):
        n = first_input + k
        w, h, x, y = placement(index, width, height, circle_size, line_size)
        vh = max(2, min(h, height - y) // 2 * 2)
        when = "+".join(
            f"gte(t,{a:.3f})*lt(t,{b:.3f})" for a, b, i in plan if i == index
        )
        graph += [
            f"[{n}:v]fps=30,scale={w}:{h}:flags=bicubic,crop={w}:{vh}:0:0,format=gbrp,setpts=N/(30*TB)[wv{k}]",
            f"[{current}]split[wa{k}][wb{k}]",
            f"[wb{k}]crop={w}:{vh}:{x}:{y},format=gbrp[wc{k}]",
            f"[wc{k}][wv{k}]blend=all_mode=screen:all_opacity={alpha:.3f}:shortest=1,format=yuv420p[wd{k}]",
            f"[wa{k}][wd{k}]overlay={x}:{y}:shortest=1:format=auto:enable='{when}'[wo{k}]",
        ]
        current = f"wo{k}"
    graph.append(f"[{current}]format=yuv420p[wout]")
    return graph, "wout"
