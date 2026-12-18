"""Chuyển cảnh giữa các clip nền (kiểu CapCut).

Chỉ phần nối hai clip bị xử lý lại: đuôi clip trước và đầu clip sau trộn bằng xfade,
phần còn lại đi thẳng vào bộ mã hoá. Tổng số khung giữ nguyên: mỗi chỗ nối trộn n khung
của clip trước với n khung đầu clip sau (ra n khung).
"""
import math

TRANSITIONS = (
    ("Mờ chồng", "fade"),
    ("Hòa tan", "dissolve"),
    ("Mờ qua đen", "fadeblack"),
    ("Mờ nhòe", "hblur"),
    ("Zoom vào", "zoomin"),
    ("Mờ qua trắng", "fadewhite"),
    ("Xoay tròn mở", "circleopen"),
    ("Trượt trái", "slideleft"),
    ("Trượt phải", "slideright"),
    ("Pixel", "pixelize"),
)
NAMES = tuple(t[0] for t in TRANSITIONS)
MIX_LABEL = "Kết hợp (ngẫu nhiên)"
MIX_POOL = ("fade", "dissolve", "fadeblack", "hblur", "zoomin")
DEFAULT_SECONDS = 0.8
MIN_SECONDS = 0.3
MAX_SECONDS = 1.5
FPS = 30


def frames_for(seconds):
    """Số khung của một lần chuyển cảnh."""
    seconds = min(MAX_SECONDS, max(MIN_SECONDS, float(seconds)))
    return max(2, int(round(seconds * FPS)))


def pick(style, rng, previous):
    """Tên bộ lọc xfade cho một chỗ nối; chế độ Kết hợp không lặp kiểu liền trước."""
    for label, name in TRANSITIONS:
        if label == style:
            return name
    pool = [n for n in MIX_POOL if n != previous] or list(MIX_POOL)
    return rng.choice(pool)


def min_clip_frames(n):
    """Clip phải dài ít nhất 3n khung mới được trộn ở cả hai đầu."""
    return 3 * n


def plan_clips(choose, durations, total_frames, n, style, rng):
    """[(clip, giây, tên_xfade|None, số_khung)] đủ total_frames khung đầu ra.

    choose() trả clip kế tiếp; durations(clip) là số khung nguồn.
    Tổng đầu ra = Σ(khung - n nếu clip đó có trộn đầu).
    """
    result = []
    produced = 0
    previous_name = None
    while produced < total_frames:
        clip = choose()
        full = max(1, int(math.ceil(durations(clip))))
        can_blend = (
            bool(result)
            and result[-1][3] >= min_clip_frames(n)
            and full >= min_clip_frames(n)
        )
        overlap = n if can_blend else 0
        want = total_frames - produced
        frames = want + overlap if full - overlap >= want else full
        name = pick(style, rng, previous_name) if can_blend else None
        if name:
            previous_name = name
        result.append((clip, frames / FPS, name, frames))
        produced += frames - overlap
    return result
