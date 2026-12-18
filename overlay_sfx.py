"""Tiếng nền (sound effect) rải đều video.

Mỗi video bốc 1 âm trong các kho đã tích, lặp liền mạch đến hết video, trộn vào nhạc theo gain (dB).
"""
import random
from pathlib import Path
import sys

BANKS = (("Lửa cháy", "lua", 5),)
BANK_NAMES = tuple(b[0] for b in BANKS)
DEFAULT_GAIN_DB = -12.0
MIN_GAIN_DB = -40.0
MAX_GAIN_DB = 10.0


def asset_dir():
    base = getattr(sys, "_MEIPASS", None)
    return (Path(base) if base else Path(__file__).resolve().parent) / "assets" / "sfx"


def sound_file(bank, number):
    """Đường dẫn file âm thứ number (tính từ 0) của kho bank."""
    name = BANKS[bank][1]
    return asset_dir() / name / f"{name}{number + 1}.mp3"


def sound_name(bank, number):
    return f"{BANKS[bank][0]} {number + 1}"


def pick(banks_on, rng):
    """banks_on: danh sách bool theo BANKS. Trả (kho, số thứ tự) hoặc None."""
    pool = [
        (b, n)
        for b, on in enumerate(banks_on)
        if on
        for n in range(BANKS[b][2])
    ]
    if not pool:
        return None
    return rng.choice(pool)


def audio_graph(pick_result, gain_db, target, fade):
    """(input_args, filter_complex, map_label) để thay cho -af. Nhạc là input 0."""
    fade_part = f",afade=t=out:st={target - fade}:d={fade}" if fade else ""
    if pick_result is None:
        return [], f"[0:a]anull{fade_part}[a]", "[a]"
    path = sound_file(*pick_result)
    args = ["-stream_loop", "-1", "-i", str(path)]
    graph = (
        f"[1:a]aresample=48000,aformat=channel_layouts=stereo,volume={gain_db:g}dB[sfx];"
        f"[0:a]aresample=48000,aformat=channel_layouts=stereo[mus];"
        f"[mus][sfx]amix=inputs=2:duration=first:normalize=0:dropout_transition=0{fade_part}[a]"
    )
    return args, graph, "[a]"
