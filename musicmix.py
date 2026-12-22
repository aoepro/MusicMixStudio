"""MusicMix Studio — trộn nhạc + kho video nền thành video YouTube (MP4) hoặc file MP3.

Kiến trúc:
  * Renderer: dựng filter_complex 1 lượt bằng FFmpeg (nền + chuyển cảnh + lớp phủ + tiếng).
  * App: Tkinter 3 tab (Nguồn + xuất / Hiệu ứng / Lyric), lưu cấu hình ở %LOCALAPPDATA%\\MusicMixStudio.
"""
import copy
import json
import math
import os
import queue
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from datetime import datetime
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, colorchooser, ttk

import licensing
import overlay_blocks as ob
import overlay_camera as oc
import overlay_clipwave as ocw
import overlay_effects as oe
import overlay_lyrics as oly
import overlay_sfx as osf
import overlay_transitions as ot
from licensing import require_license, verify
from ui_icons import create_icons

APP = "MusicMix Studio"
VERSION = "1.4.16"
UPDATE_REPO = "aoepro/MusicMixStudio"
SETUP_NAME = "MusicMix-Studio-Setup.exe"

SPEED_MODES = ("Chuẩn", "Nhanh", "Siêu nhanh")
X264_PRESETS = {"Chuẩn": "veryfast", "Nhanh": "superfast", "Siêu nhanh": "ultrafast"}
NVENC_PRESETS = {"Chuẩn": "p4", "Nhanh": "p3", "Siêu nhanh": "p1"}

QUALITY = {
    "720p30": {"width": 1280, "height": 720, "bitrate": 6, "level": "4.0", "level_code": 40},
    "1080p30": {"width": 1920, "height": 1080, "bitrate": 10, "level": "4.1", "level_code": 41},
    "1440p30": {"width": 2560, "height": 1440, "bitrate": 20, "level": "5.0", "level_code": 50},
    "4K30": {"width": 3840, "height": 2160, "bitrate": 35, "level": "5.1", "level_code": 51},
}
DEFAULT_QUALITY = "1080p30"
HOME = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "MusicMixStudio"
MUSIC = frozenset({".m4a", ".aac", ".ogg", ".opus", ".mp3", ".flac", ".wav", ".wma"})
VIDEO = frozenset({".m4v", ".mp4", ".avi", ".mov", ".webm", ".mkv", ".mts"})
FORMAT_MP4 = "Video MP4"
FORMAT_MP3 = "Chỉ nhạc MP3"
FORMATS = (FORMAT_MP4, FORMAT_MP3)
MP3_BITRATE = "320k"
GROUPS = ("Siêu hay", "Hay", "Kho nhạc", "Kho")
MODES = {"1 tổ hợp": [0], "2 tổ hợp": [0, 1], "3 tổ hợp": [0, 1, 2], "4 tổ hợp": [0, 1, 2, 3]}

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
FLAGS = CREATE_NO_WINDOW

WORKSPACE = "#1c1c1e"
PANEL = "#232325"
CARD = "#232325"
CARD_BORDER = "#303032"
FIELD = "#191919"
INPUT_BORDER = "#3c3c3c"
BTN_BG = "#252525"
BTN_BORDER = "#4a4a4a"
TEXT = "#e6e6e6"
LABEL_TEXT = "#cfcfcf"
MUTED = "#9a9a9a"
HINT_TEXT = "#8a8a8a"
ACCENT = "#6ee7b7"
PRIMARY_BG = "#7fe3c4"
PRIMARY_FG = "#10352b"
ERROR = "#ff9a8c"
BORDER = "#303032"
CONTROL_BORDER = "#4a4a4a"


# --------------------------------------------------------------------------- helpers
def quality_spec(cfg):
    return QUALITY.get(cfg.get("quality"), QUALITY[DEFAULT_QUALITY])


def media_tool(name):
    if getattr(sys, "frozen", False):
        p = Path(sys.executable).parent / "tools" / (name + (".exe" if os.name == "nt" else ""))
        if p.is_file():
            return str(p)
    found = shutil.which(name)
    return found or name


def video_bitrate(cfg):
    raw = str(cfg.get("video_bitrate", "")).strip()
    if raw == "":
        return int(quality_spec(cfg)["bitrate"] * 1_000_000)
    try:
        mbps = float(raw.replace(",", "."))
    except (TypeError, ValueError):
        raise ValueError("Bitrate video phải là số, đơn vị Mbps.")
    if not math.isfinite(mbps) or not (0.1 <= mbps <= 62.5):
        raise ValueError("Bitrate video phải từ 0.1 đến 62.5 Mbps để giữ H.264 High/4.1.")
    return int(round(mbps * 1_000_000))


def video_encoding(cfg, gpu):
    bitrate = video_bitrate(cfg)
    speed = cfg.get("speed_mode") or SPEED_MODES[0]
    common = [
        "-profile:v", "high", "-level:v", quality_spec(cfg)["level"], "-pix_fmt", "yuv420p",
        "-b:v", str(bitrate), "-minrate", str(bitrate), "-maxrate", str(bitrate),
        "-bufsize", str(min(bitrate * 2, 62_500_000)),
        "-g", "15", "-bf", "0", "-force_key_frames", "expr:gte(t,n_forced*0.5)",
        "-flags", "+cgop", "-r", "30", "-fps_mode", "cfr", "-enc_time_base", "1:30",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
        "-color_range", "tv", "-field_order", "progressive",
    ]
    if gpu:
        return [
            "-c:v", "h264_nvenc", "-preset", NVENC_PRESETS.get(speed, "p4"), "-tune", "hq", "-rc", "cbr",
            "-multipass", "qres", "-spatial-aq", "1", "-temporal-aq", "0",
            "-rc-lookahead", "20", "-no-scenecut", "1", "-strict_gop", "1", "-forced-idr", "1",
        ] + common
    return [
        "-c:v", "libx264", "-preset", X264_PRESETS.get(speed, "veryfast"), "-refs", "2",
        "-x264-params",
        "nal-hrd=cbr:filler=1:force-cfr=1:keyint=15:min-keyint=15:scenecut=0:open-gop=0",
    ] + common


def machine_summary():
    parts = [f"Hệ điều hành: {os.name} {sys.platform}"]
    cpu = os.environ.get("PROCESSOR_IDENTIFIER", "")
    if cpu:
        parts.append(f"CPU: {cpu}")
    parts.append(f"Số luồng: {os.cpu_count() or 1}")
    return " | ".join(parts)


def sfx_gain(text):
    try:
        value = float(str(text).replace(",", "."))
    except ValueError:
        raise ValueError("Sound effect: gain phải là số (dB).")
    if not (osf.MIN_GAIN_DB <= value <= osf.MAX_GAIN_DB):
        raise ValueError(f"Sound effect: gain phải từ {osf.MIN_GAIN_DB:g} đến {osf.MAX_GAIN_DB:g} dB.")
    return value


def fx_percent(text):
    try:
        value = float(str(text).replace(",", "."))
    except ValueError:
        raise ValueError("Hiệu ứng nhạc: độ đậm phải là số từ 5 đến 100.")
    if not (5 <= value <= 100):
        raise ValueError("Hiệu ứng nhạc: độ đậm phải là số từ 5 đến 100.")
    return value


def viz_number(text, low, high, message):
    try:
        value = int(str(text).strip())
    except ValueError:
        raise ValueError(message)
    if not (low <= value <= high):
        raise ValueError(message)
    return value


def cta_minutes(text):
    try:
        value = float(str(text).replace(",", "."))
    except ValueError:
        raise ValueError("Nút kêu gọi: khoảng thời gian phải là số phút.")
    if value <= 0:
        raise ValueError("Nút kêu gọi: khoảng thời gian phải là số phút.")
    return value


def read_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return copy.deepcopy(default)


def save_json(path, value):
    path = Path(path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def scan(folder, extensions):
    folder = Path(folder)
    if not folder.is_dir():
        return []
    return sorted(
        (p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in extensions),
        key=lambda p: p.name.casefold(),
    )


def transition_seconds(text):
    try:
        value = float(str(text).replace(",", "."))
    except ValueError:
        raise ValueError("Chuyển cảnh: thời lượng phải là số giây.")
    if not (ot.MIN_SECONDS <= value <= ot.MAX_SECONDS):
        raise ValueError(f"Chuyển cảnh: thời lượng từ {ot.MIN_SECONDS:g} đến {ot.MAX_SECONDS:g} giây.")
    return value


def video_sources(folder, loop_single_video):
    files = scan(folder, VIDEO)
    return files


def loop_shortage(available, requested):
    return max(0, requested - available)


def balanced(files, count, history, excluded=()):
    """Chọn `count` file, ưu tiên file ít dùng / lâu chưa dùng theo history."""
    skip = {str(p).casefold() for p in excluded}
    pool = [p for p in files if str(p).casefold() not in skip]
    pool.sort(key=lambda p: (history.get(_key(p)) if isinstance(history.get(_key(p)), int) else 0,
                             str(p).casefold()))
    return pool[:max(0, min(count, len(pool)))]


def _key(path):
    return str(Path(path)).casefold()


def mark(files, history):
    for p in files:
        current = history.get(_key(p))
        history[_key(p)] = (current if isinstance(current, int) else 0) + 1


def stamp(seconds):
    seconds = max(0, int(round(seconds)))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def version_tuple(text):
    return tuple(int(x) for x in re.findall(r"\d+", str(text))[:3])


def license_title(claims):
    if not claims:
        return APP
    if claims.get("is_lifetime"):
        return f"{APP} • Vĩnh viễn"
    return f"{APP} • {claims.get('customer') or 'Bản quyền'}"



QT_FONT_CANDIDATES = ("Segoe UI", "Tahoma", "Arial", "Noto Sans", "DejaVu Sans", "Microsoft Sans Serif")


def pick_font_family():
    """Chọn họ font có đủ dấu tiếng Việt: ưu tiên font hệ thống Windows, rồi tới font có sẵn."""
    try:
        import tkinter.font as tkfont
        available = {f.casefold(): f for f in tkfont.families()}
    except Exception:
        available = {}
    for name in QT_FONT_CANDIDATES:
        if name.casefold() in available:
            return available[name.casefold()]
    return "TkDefaultFont" if not available else next(iter(available.values()))


class Cancelled(Exception):
    pass


# --------------------------------------------------------------------------- Renderer
class Renderer:
    def __init__(self, emit=None, cancel=None):
        self.emit = emit or (lambda **kw: None)
        self.cancel = cancel or threading.Event()
        self.streams = {}
        self.loop_prepared = {}
        self.cache_dir = Path(tempfile.gettempdir()) / "MusicMixStudio-cache"
        self.width = 1920
        self.height = 1080
        self.ffmpeg_exe = media_tool("ffmpeg")
        self.ffprobe_exe = media_tool("ffprobe")

    # --- tiện ích
    def legacy_ffmpeg(self):
        """FFmpeg < 5 không có -fps_mode/-enc_time_base (máy test cũ); bản phát hành dùng FFmpeg mới."""
        if getattr(self, "_legacy", None) is None:
            try:
                out = subprocess.run([self.ffmpeg_exe, "-version"], capture_output=True,
                                     creationflags=FLAGS, timeout=20).stdout.decode("utf-8", "replace")
                found = re.search(r"ffmpeg version (\d+)", out)
                self._legacy = bool(found) and int(found.group(1)) < 5
            except (OSError, subprocess.TimeoutExpired):
                self._legacy = False
        return self._legacy

    def check_cancel(self):
        if self.cancel.is_set():
            raise Cancelled()

    def run(self, args, timeout=90):
        result = subprocess.run(args, capture_output=True, creationflags=FLAGS, timeout=timeout)
        return result

    def ffmpeg(self, args, timeout=None):
        return self.run([self.ffmpeg_exe, "-hide_banner", "-loglevel", "error", "-nostdin", "-y"] + args,
                        timeout=timeout)

    def duration(self, path):
        try:
            out = subprocess.run(
                [self.ffprobe_exe, "-v", "error", "-show_entries", "format=duration",
                 "-of", "default=nw=1:nk=1", str(path)],
                capture_output=True, creationflags=FLAGS, timeout=30,
            )
            return float(out.stdout.decode("utf-8", "replace").strip() or 0)
        except (ValueError, OSError, subprocess.TimeoutExpired):
            return 0.0

    def stream(self, path):
        key = str(path)
        if key not in self.streams:
            result = subprocess.run(
                [self.ffprobe_exe, "-v", "error", "-select_streams", "v:0", "-show_streams",
                 "-of", "json", key],
                capture_output=True, creationflags=FLAGS, timeout=30,
            )
            try:
                self.streams[key] = json.loads(result.stdout)["streams"][0]
            except (ValueError, KeyError, IndexError):
                raise ValueError("Không đọc được thông tin video: " + Path(path).name)
        return self.streams[key]

    def video_filter(self, path):
        """Chuỗi lọc đưa clip nền về 1920x1080@30, xử lý HDR/Rec.601 và giải nén xen kẽ."""
        key = str(path)
        if key not in self.streams:
            result = subprocess.run(
                [self.ffprobe_exe, "-v", "error", "-select_streams", "v:0", "-show_streams",
                 "-of", "json", key],
                capture_output=True, creationflags=FLAGS, timeout=30,
            )
            try:
                self.streams[key] = json.loads(result.stdout)["streams"][0]
            except (ValueError, KeyError, IndexError):
                raise ValueError("Không đọc được thông tin video: " + Path(path).name)
        stream = self.streams[key]
        sd = int(stream.get("height", 1080)) <= 576
        hdr = stream.get("color_transfer") in ("smpte2084", "arib-std-b67")
        primaries = stream.get("color_primaries", "")
        transfer = stream.get("color_transfer", "")
        matrix = stream.get("color_space", "")
        valid_p = {"bt470m", "smpte431", "smpte432", "bt709", "smpte170m", "smpte240m", "bt2020", "bt470bg", "film"}
        valid_t = {"bt709", "smpte2084", "smpte170m", "iec61966-2-1", "smpte240m", "arib-std-b67", "linear"}
        matrices = {"bt709": "bt709", "smpte170m": "smpte170m", "bt470bg": "bt470bg", "smpte240m": "smpte240m",
                    "bt2020nc": "2020_ncl", "bt2020c": "2020_cl", "gbr": "gbr"}
        p = primaries if primaries in valid_p else ("bt2020" if hdr else ("smpte170m" if sd else "bt709"))
        t = transfer if transfer in valid_t else ("smpte170m" if sd else "bt709")
        m = matrices.get(matrix) or ("2020_ncl" if hdr else ("smpte170m" if sd else "bt709"))
        r = "full" if stream.get("color_range") == "pc" else "limited"
        progressive = stream.get("field_order") == "progressive"

        def untagged_or(value, fallback):
            return value in (None, "", "unknown", "unspecified") or value == fallback

        plain = (
            stream.get("pix_fmt") == "yuv420p" and not hdr and not sd
            and stream.get("color_range") in (None, "", "unknown", "tv")
            and untagged_or(stream.get("color_space"), "bt709")
            and untagged_or(stream.get("color_primaries"), "bt709")
            and untagged_or(stream.get("color_transfer"), "bt709")
        )
        down = int(stream.get("width", 0)) > self.width or int(stream.get("height", 0)) > self.height
        flags = ":flags=lanczos" if down else ""
        deint = "" if progressive else "bwdif=mode=send_frame:parity=auto:deint=interlaced,"
        base = (
            f"{deint}scale={self.width}:{self.height}:force_original_aspect_ratio=decrease:"
            f"force_divisible_by=2{flags},pad={self.width}:{self.height}:(ow-iw)/2:(oh-ih)/2,"
            f"setsar=1,fps=30,"
        )
        if plain:
            return base + "format=yuv420p,setfield=prog,setpts=N/(30*TB)"
        color = f"zscale=pin={p}:tin={t}:min={m}:rin={r}:"
        if hdr:
            color += ("t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=hable:desat=2,"
                      "zscale=t=bt709:m=bt709:r=limited:dither=error_diffusion")
        else:
            color += "p=bt709:t=bt709:m=bt709:r=limited:dither=error_diffusion"
        return base + color + ",format=yuv420p,setfield=prog,setpts=N/(30*TB)"

    # --- kiểm tra đầu ra
    def verify_output(self, path, target):
        result = subprocess.run(
            [self.ffprobe_exe, "-v", "error", "-show_entries",
             "stream=codec_name,width,height,pix_fmt,r_frame_rate:format=duration",
             "-of", "json", str(path)],
            capture_output=True, creationflags=FLAGS, timeout=60,
        )
        data = json.loads(result.stdout)
        streams = data.get("streams", [])
        video = next((s for s in streams if s.get("width")), None)
        if not video:
            raise ValueError("File đầu ra không có khung hình video.")
        if int(video.get("width")) != self.width or int(video.get("height")) != self.height:
            raise ValueError(f"Kích thước đầu ra sai: {video.get('width')}x{video.get('height')}.")
        if video.get("codec_name") != "h264":
            raise ValueError("Codec video đầu ra không phải H.264.")
        if video.get("pix_fmt") != "yuv420p":
            raise ValueError("Định dạng màu đầu ra không phải yuv420p.")
        duration = float(data.get("format", {}).get("duration", 0))
        if target and abs(duration - target) > max(1.0, target * 0.01):
            raise ValueError(f"Thời lượng đầu ra lệch: {duration:.2f}s / {target:.2f}s.")
        return True

    def verify_mp3(self, path, target):
        result = subprocess.run(
            [self.ffprobe_exe, "-v", "error", "-show_entries", "format=duration:stream=codec_name",
             "-of", "json", str(path)],
            capture_output=True, creationflags=FLAGS, timeout=60,
        )
        data = json.loads(result.stdout)
        duration = float(data.get("format", {}).get("duration", 0))
        if target and abs(duration - target) > max(1.0, target * 0.01):
            raise ValueError(f"Thời lượng MP3 lệch: {duration:.2f}s / {target:.2f}s.")
        return True

    # --- chọn nhạc / video
    def collect_groups(self, cfg):
        folders = cfg.get("folders", [])
        counts = cfg.get("counts", [])
        chosen = []
        for gi, (folder, count) in enumerate(zip(folders, counts)):
            if not folder or not count:
                continue
            files = scan(folder, MUSIC)
            if not files:
                raise ValueError(f"Thư mục {GROUPS[gi]} không có file nhạc nào.")
            if int(count) > len(files):
                raise ValueError(f"Thư mục {GROUPS[gi]} chỉ có {len(files)} file.")
            chosen.append((list(files), int(count)))
        if not chosen:
            raise ValueError("Hãy chọn ít nhất một bài nhạc.")
        return chosen

    def pick_playlist_songs(self, groups, cfg, rng):
        """Chọn bài cho một playlist theo đúng quy tắc: xáo trong nhóm, giữ thứ tự nhóm."""
        lists = []
        for files, _count in groups:
            pool = list(files)
            rng.shuffle(pool)
            lists.append(pool)
        if cfg.get("duration_mode") == "time":
            target = rng.uniform(float(cfg["minimum"]), float(cfg["maximum"]))
            picked, idx, total = [], [0] * len(lists), 0.0
            while total < target:
                progressed = False
                for gi, pool in enumerate(lists):
                    if idx[gi] >= len(pool):
                        continue
                    path = pool[idx[gi]]
                    idx[gi] += 1
                    picked.append(path)
                    total += self.duration(path)
                    progressed = True
                    if total >= target:
                        break
                if not progressed:
                    break
            if total < target - 0.5:
                raise ValueError(
                    f"Nhạc dài {stamp(total)}, chưa đủ {stamp(target)}. "
                    "Hãy tăng số bài hoặc giảm thời lượng đầu ra."
                )
            return picked, target
        picked = []
        for pool, (_files, count) in zip(lists, groups):
            picked.extend(pool[:count])
        total = sum(self.duration(p) for p in picked)
        if total <= 0:
            raise ValueError("Các bài đã chọn không có thời lượng hợp lệ.")
        return picked, total

    # --- dựng video
    def plan_timeline(self, videos, cfg, total_frames, rng):
        """[(clip, số_khung, tên_xfade|None)] + số_khung mỗi chỗ nối."""
        style = cfg.get("trans_style") or ot.MIX_LABEL
        seconds = cfg.get("trans_seconds", ot.DEFAULT_SECONDS)
        n = ot.frames_for(seconds) if cfg.get("trans_enabled") else 0
        if cfg.get("loop_single_video"):
            clip = videos[0]
            return [(clip, total_frames, None, total_frames)], 0
        pool = list(videos)
        rng.shuffle(pool)
        state = {"i": 0}

        def choose():
            if state["i"] >= len(pool):
                rng.shuffle(pool)
                state["i"] = 0
            clip = pool[state["i"]]
            state["i"] += 1
            return clip

        def durations(clip):
            stream = self.stream(clip)
            rate = stream.get("avg_frame_rate") or stream.get("r_frame_rate") or "30/1"
            try:
                num, den = rate.split("/")
                fps = float(num) / float(den) if float(den) else 30.0
            except (ValueError, ZeroDivisionError):
                fps = 30.0
            return self.duration(clip) * fps

        plan = ot.plan_clips(choose, durations, total_frames, n, style, rng)
        return [(p[0], p[3], p[2], p[3]) for p in plan], n

    def build_video_chain(self, timeline, n, parts, first_input):
        """Thêm input args + filter_complex cho nền + chuyển cảnh. Trả (args, label, next_input, info)."""
        args = []
        idx = first_input
        for k, (clip, frames, name, _f) in enumerate(timeline):
            args += ["-stream_loop", "-1", "-i", str(clip)]
            parts.append(
                f"[{idx}:v]{self.video_filter(clip)},trim=end_frame={frames},"
                f"setpts=PTS-STARTPTS[bg{k}]"
            )
            idx += 1
        current = "bg0"
        acc = timeline[0][1]
        for k in range(1, len(timeline)):
            frames, name = timeline[k][1], timeline[k][2]
            if name:
                d = n / 30.0
                offset = (acc - n) / 30.0
                parts.append(
                    f"[{current}][bg{k}]xfade=transition={name}:duration={d:.3f}:"
                    f"offset={offset:.3f}[vx{k}]"
                )
                acc = acc + frames - n
            else:
                parts.append(f"[{current}][bg{k}]concat=n=2:v=1:a=0[vx{k}]")
                acc += frames
            current = f"vx{k}"
        return args, current, idx

    # --- các lớp phủ
    def add_effects(self, cfg, songs, target, parts, current, idx, rng, args):
        if not cfg.get("fx_enabled"):
            return current, idx
        if cfg.get("fx_choice") and cfg.get("fx_choice") != oe.RANDOM_LABEL:
            pool = [oe.EFFECT_NAMES.index(cfg["fx_choice"])]
        else:
            pool = [i for i, name in enumerate(oe.EFFECT_NAMES) if name in (cfg.get("fx_pool") or [])]
        if not pool:
            raise ValueError("Hiệu ứng nhạc: hãy tích ít nhất một hiệu ứng (hoặc chọn một hiệu ứng cụ thể).")
        plan = oe.plan_effects(pool, songs, target, bool(cfg.get("fx_per_song")), rng)
        for start, end, index in plan:
            path = oe.asset_file(index)
            if not Path(path).is_file():
                raise ValueError("Thiếu file hiệu ứng nhạc trong bản cài: " + Path(path).name)
            args += ["-stream_loop", "-1", "-i", str(path)]
        graph, out_label, nxt = oe.effect_filters(
            idx, current, plan, self.width, self.height, float(cfg.get("fx_opacity", 100)) / 100,
        )
        parts.extend(graph)
        return out_label, nxt

    def add_waves(self, cfg, songs, target, parts, current, idx, rng, args):
        if not cfg.get("cw_enabled"):
            return current, idx
        pool = [i for i, name in enumerate(ocw.NAMES) if name in (cfg.get("cw_items") or [])]
        if not pool:
            raise ValueError("Sóng nhạc từ clip: hãy tích ít nhất một kiểu.")
        if cfg.get("cw_fixed"):
            plan = [(0.0, float(target), rng.choice(pool))]
        else:
            plan = ocw.plan_waves(pool, songs, target, rng)
        for clip_index in ocw.used_clips(plan):
            path = ocw.asset_file(clip_index)
            if not Path(path).is_file():
                raise ValueError("Thiếu file sóng nhạc từ clip trong bản cài: " + Path(path).name)
            args += ["-stream_loop", "-1", "-i", str(path)]
        graph, out_label = ocw.wave_filters(
            idx, current, plan, self.width, self.height,
            int(cfg.get("cw_circle", ocw.DEFAULT_CIRCLE_SIZE)),
            int(cfg.get("cw_line", ocw.DEFAULT_LINE_SIZE)),
            int(cfg.get("cw_opacity", ocw.DEFAULT_OPACITY)),
        )
        parts.extend(graph)
        return out_label, idx + len(ocw.used_clips(plan))

    def add_camera(self, cfg, temp, parts, current, idx, args):
        if not cfg.get("cam_enabled"):
            return current, idx
        style = cfg.get("cam_style") or oc.CAM_STYLES[0]
        if style == oc.CAM_STYLES[0]:
            parts_on = [p for p in oc.CAM_PARTS if p in (cfg.get("cam_parts") or list(oc.CAM_PARTS))]
            texts = {k: str(cfg.get("cam_" + k, oc.CAM_DEFAULTS[k])) for k in ("label", "iso", "f", "speed", "awb")}
            cam = oc.build_camera(parts_on, texts, self.width, self.height)
            static_path = dot_path = None
            if cam["static"] is not None:
                static_path = temp / "cam-frame.png"
                cam["static"].save(static_path)
                args += ["-i", str(static_path)]
            if cam["dot"] is not None:
                dot_path = temp / "cam-dot.png"
                cam["dot"].save(dot_path)
                args += ["-i", str(dot_path)]
            graph, out_label, nxt = oc.camera_filters(idx, current, cam,
                                                      static_path if static_path else None,
                                                      dot_path if dot_path else None)
            parts.extend(graph)
            return out_label, nxt
        clip = oc.style_file(oc.CAM_STYLES.index(style))
        if not Path(clip).is_file():
            raise ValueError("Thiếu file khung máy quay trong bản cài: " + Path(clip).name)
        args += ["-stream_loop", "-1", "-i", str(clip)]
        parts.append(
            f"[{idx}:v]fps=30,scale={self.width}:{self.height}:flags=bicubic,format=yuva420p,"
            f"setpts=N/(30*TB)[camV]"
        )
        parts.append(f"[{current}][camV]overlay=0:0:shortest=1[camX]")
        return "camX", idx + 1

    def add_cta(self, cfg, target, parts, current, idx, rng, args):
        if not cfg.get("cta_enabled"):
            return current, idx
        enabled = [i for i, name in enumerate(ob.CTA_NAMES) if name in (cfg.get("cta_buttons") or [])]
        if not enabled:
            raise ValueError("Nút kêu gọi: hãy tích ít nhất một nút.")
        lo = cta_minutes(cfg.get("cta_min", 5)) * 60
        hi = cta_minutes(cfg.get("cta_max", 10)) * 60
        if hi < lo:
            lo, hi = hi, lo
        schedule = ob.cta_schedule(enabled, target, lo, hi, rng)
        margins = ob.cta_margins(self.height, bool(cfg.get("cam_enabled")))
        for k, index in enumerate(ob.used_cta(schedule) if hasattr(ob, "used_cta") else sorted({i for _s, i in schedule})):
            clip = ob.asset_dir() / "cta" / ob.CTA_CLIPS[index][1]
            if not Path(clip).is_file():
                raise ValueError("Thiếu file nút kêu gọi trong bản cài: " + Path(clip).name)
            args += ["-stream_loop", "-1", "-i", str(clip)]
            windows = [s for s, i in schedule if i == index]
            corner = ob.cta_corner_for(index, cfg.get("cta_corner") or ob.CTA_CORNERS[0])
            x, y = ob.cta_position(corner, margins)
            parts.append(
                f"[{idx}:v]fps=30,{ob.cta_scale_filter(index, self.height)},format=yuva420p,"
                f"setpts=N/(30*TB)[c{k}]"
            )
            parts.append(
                f"[{current}][c{k}]overlay=x={x}:y={y}:shortest=1:"
                f"enable='{ob.cta_enable(windows, ob.cta_slot(index))}'[o{k}]"
            )
            current = f"o{k}"
            idx += 1
        return current, idx

    def add_lyrics(self, cfg, songs, target, temp, parts, current, idx, info):
        if not cfg.get("lyr_enabled"):
            return current, idx
        folder = cfg.get("lyr_folder") or ""
        if not folder:
            raise ValueError("Lyric: hãy chọn thư mục chứa file lyric.")
        events, missing, empty = oly.build_events(songs, folder, target)
        if not events:
            if missing and len(missing) == len(songs):
                raise ValueError(
                    "Lyric: không tìm thấy file lyric (.lrc/.srt) của bài nào trong thư mục đã chọn. "
                    "Tên file lyric phải trùng tên bài. Bài thiếu: " + ", ".join(missing)
                )
            raise ValueError("Lyric không có dòng nào trong phạm vi video: " + ", ".join(empty + missing))
        family, fonts_dir = oly.prepare_fonts(cfg.get("lyr_font") or "Segoe UI",
                                             (cfg.get("lyr_font_file") or "").strip() or None, temp)
        size_pct = oly.size_percent(cfg.get("lyr_size") or oly.DEFAULT_SIZE,
                                    cfg.get("lyr_custom") or "")
        position = cfg.get("lyr_pos") or oly.POSITIONS[0]
        x_pct, y_pct = (float(cfg.get("lyr_x", oly.DEFAULT_X)), float(cfg.get("lyr_y", oly.DEFAULT_Y)))
        ass_path = temp / "lyric.ass"
        ass_path.write_text(
            oly.build_ass(events, self.width, self.height, family, size_pct, position,
                          cfg.get("lyr_color") or oly.DEFAULT_COLOR,
                          cfg.get("lyr_style") or oly.DEFAULT_STYLE, x_pct, y_pct),
            encoding="utf-8",
        )
        parts.append(f"[{current}]{oly.ass_filter(ass_path, fonts_dir)}[lyr]")
        info.append(f"LYRIC: {len(events)} dòng, font {family}, cỡ {size_pct:g}%, vị trí {position}")
        return "lyr", idx

    def ffmpeg_progress(self, args, total_seconds, label, base_progress):
        """Chạy FFmpeg, đọc -progress pipe:1 để cập nhật tiến độ, kiểm tra lỗi."""
        proc = subprocess.Popen(
            [self.ffmpeg_exe, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
             "-progress", "pipe:1"] + args,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
            creationflags=FLAGS, text=True, encoding="utf-8", errors="replace",
        )
        error_text = []
        try:
            for line in proc.stdout:
                if self.cancel.is_set():
                    proc.kill()
                    raise Cancelled()
                if line.startswith("out_time_us="):
                    try:
                        seconds = int(line.split("=", 1)[1]) / 1_000_000
                    except ValueError:
                        continue
                    fraction = min(1.0, seconds / total_seconds) if total_seconds else 0
                    self.emit(progress=base_progress + fraction * 0.9, status=label)
            proc.wait()
            error_text.append(proc.stderr.read() if proc.stderr else "")
        finally:
            if proc.poll() is None:
                proc.kill()
        if proc.returncode != 0:
            lines = [ln for ln in "".join(error_text).splitlines() if ln.strip() and len(ln) < 300]
            raise RuntimeError("FFmpeg lỗi: " + (" | ".join(lines)[-900:] or "không rõ"))

    # --- vòng render chính
    def render(self, cfg):
        if cfg.get("output_format") == FORMAT_MP3:
            return self.render_mp3(cfg)
        return self._render(cfg)

    def gpu_available(self):
        try:
            result = subprocess.run(
                [self.ffmpeg_exe, "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                 "-i", "color=black:s=256x256:d=0.1", "-c:v", "h264_nvenc", "-f", "null", "-"],
                capture_output=True, creationflags=FLAGS, timeout=30,
            )
            return result.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False

    def use_gpu(self, cfg):
        option = cfg.get("acceleration") or "CPU + GPU"
        if option == "CPU":
            return False
        return self.gpu_available()

    def _paths(self, out, number, cfg):
        """Tên file như bản gốc: '<STT> - <tên>', STT không đệm số 0."""
        start = int(cfg.get("start") or 1)
        name = (cfg.get("name") or "").strip()
        return f"{start + number} - {name}"

    def _render(self, cfg):
        for tool in ("ffmpeg", "ffprobe"):
            exe = media_tool(tool)
            if not exe or (os.path.sep in exe and not Path(exe).is_file()) or (os.path.sep not in exe and not shutil.which(exe)):
                raise ValueError(f"Chưa tìm thấy {tool}. Hãy cài FFmpeg và thêm vào PATH.")
        self.ffmpeg_exe, self.ffprobe_exe = media_tool("ffmpeg"), media_tool("ffprobe")
        out = Path(cfg.get("output") or "")
        if not str(cfg.get("output") or "").strip():
            raise ValueError("Hãy chọn thư mục xuất.")
        out.mkdir(parents=True, exist_ok=True)
        q = quality_spec(cfg)
        self.width, self.height = q["width"], q["height"]
        playlists = int(cfg.get("playlists") or 1)
        start = int(cfg.get("start") or 1)
        groups = self.collect_groups(cfg)
        videos = video_sources(cfg.get("video") or "", cfg.get("loop_single_video"))
        if not videos:
            raise ValueError("Kho video chưa có file video được hỗ trợ.")
        need = loop_shortage(len(videos), playlists) if cfg.get("loop_single_video") else 0
        if need:
            raise ValueError(
                f"Kho video chỉ có {len(videos)} video, không đủ cho {playlists} playlist "
                "(chế độ Loop 1 video cần mỗi playlist 1 video riêng, không dùng lại)."
            )
        history = read_json(HOME / "history.json", {})
        gpu = self.use_gpu(cfg)
        self.emit(status="Đang kiểm tra nhạc…", progress=0.0)
        def run_one(pi):
            self.check_cancel()
            if cfg.get("loop_single_video"):
                base = Path(videos[pi]).stem
            else:
                base = self._paths(out, pi, cfg)
            out_path = out / (base + ".mp4")
            if out_path.exists():
                raise ValueError(f"Tên đầu ra đã tồn tại: {out_path.name}. Hãy đổi STT hoặc tên playlist.")
            rng = random.Random()
            songs, target = self.pick_playlist_songs(groups, cfg, rng)
            total_frames = max(1, int(round(target * 30)))
            temp = Path(tempfile.mkdtemp(prefix=".musicmix-", dir=str(out)))
            try:
                self.emit(status=f"Playlist {pi + 1}/{playlists} • {base}", progress=pi / playlists)
                self.build_and_encode(cfg, songs, target, total_frames, base, out_path, temp, pi,
                                      playlists, rng, gpu, videos, pi)
            finally:
                shutil.rmtree(temp, ignore_errors=True)
            mark(songs, history)
            save_json(HOME / "history.json", history)

        if playlists > 1 and (os.cpu_count() or 1) >= 4:
            # nhiều playlist: 2 tiến trình song song (ffmpeg chỉ dùng ~2,75/4 core)
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=min(2, playlists)) as pool_ex:
                futures = [pool_ex.submit(run_one, pi) for pi in range(playlists)]
                for fut in futures:
                    fut.result()
        else:
            for pi in range(playlists):
                run_one(pi)
        self.emit(status="Xong.", progress=1.0)
        return True

    def encode_args(self, cfg, gpu):
        enc = video_encoding(cfg, gpu)
        if self.legacy_ffmpeg():
            enc = [("-vsync" if a == "-fps_mode" else a) for a in enc]
            out_enc = []
            skip = False
            for a in enc:
                if skip:
                    skip = False
                    continue
                if a == "-enc_time_base":
                    skip = True
                    continue
                out_enc.append(a)
            enc = out_enc
        return enc

    def prepare_loop(self, path):
        """Clip nặng (lớn hơn khung đầu ra, HEVC/AV1/VP9, hoặc phải đổi màu) dựng 1 lần
        thành bản 30fps mỗi khung là khung khóa (giải mã nhanh); clip nhẹ giữ nguyên."""
        key = str(path)
        if key in self.loop_prepared:
            return self.loop_prepared[key]
        stream = self.stream(path)
        codec = str(stream.get("codec_name") or "").lower()
        vf = self.video_filter(path)
        heavy = (int(stream.get("width") or 0) > self.width
                 or int(stream.get("height") or 0) > self.height
                 or codec in ("hevc", "av1", "vp9")
                 or "zscale" in vf)
        if not heavy:
            self.loop_prepared[key] = Path(path)
            return Path(path)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        out = self.cache_dir / ("loop-" + Path(path).stem + ".mp4")
        self.emit(status="Đang dựng sẵn đoạn loop: " + Path(path).name)
        self.ffmpeg(["-i", str(path), "-map", "0:v:0", "-an", "-vf", vf,
                     "-c:v", "libx264", "-preset", "ultrafast", "-crf", "12", "-g", "1",
                     "-pix_fmt", "yuv420p", "-r", "30", "-fps_mode", "cfr",
                     "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                     "-color_range", "tv", "-field_order", "progressive", str(out)])
        self.loop_prepared[key] = out
        return out

    def fast_loop_video(self, clip, total, n, style, encoding, video_only, on_progress=None):
        """Loop 1 video không lớp phủ: dựng MỘT đoạn loop (trộn chuyển cảnh ở mối nối, dài bội
        số 15 khung) rồi nối gói dữ liệu lặp đến đủ `total` khung, không mã hóa lại.
        Trả về False nếu clip quá ngắn / không dùng được (khi đó chạy đường thường)."""
        frames_total = int(math.ceil(self.duration(clip) * 30 - 1e-06))
        if n and frames_total < ot.min_clip_frames(n):
            return False
        period = ((frames_total - n) // 15) * 15 if n else (frames_total // 15) * 15
        if period < 15 or (n and period - n < 15) or total < period:
            return False
        src = self.prepare_loop(clip)
        vf = self.video_filter(src) + ",tpad=stop_mode=clone:stop=-1"
        tail_fix = ("setpts=N/(30*TB),setfield=prog,setparams=range=limited:color_primaries=bt709:"
                    "color_trc=bt709:colorspace=bt709,format=yuv420p")
        if n:
            name = ot.pick(style, random.Random(), None)
            cut = period + n
            graph = (f"[0:v]{vf},split=3[a][b][c];"
                     f"[a]trim=start_frame={n}:end_frame={cut - n},setpts=N/(30*TB),setsar=1[m];"
                     f"[b]trim=start_frame={cut - n}:end_frame={cut},setpts=N/(30*TB),setsar=1[t];"
                     f"[c]trim=start_frame=0:end_frame={n},setpts=N/(30*TB),setsar=1[h];"
                     f"[t][h]xfade=transition={name}:duration={n / 30:.4f}:offset=0,format=yuv420p,"
                     f"tpad=stop_mode=clone:stop=1,trim=end_frame={n},setpts=N/(30*TB),setsar=1[x];"
                     f"[m][x]concat=n=2:v=1:a=0,{tail_fix}[v]")
        else:
            graph = f"[0:v]{vf},trim=end_frame={period},{tail_fix}[v]"

        self.cache_dir.mkdir(parents=True, exist_ok=True)
        unit_file = self.cache_dir / "unit.mp4"
        tail_file = self.cache_dir / "unit-tail.mp4"
        repeats, rest = divmod(total, period)
        self.emit(status="Đang dựng đoạn loop: " + clip.name)
        for target_file, frames in ((unit_file, period), (tail_file, rest)):
            if not frames:
                continue
            r = self.ffmpeg(["-i", str(src), "-filter_complex", graph, "-map", "[v]"] + list(encoding)
                            + ["-frames:v", str(frames), "-an", "-video_track_timescale", "90000",
                               str(target_file)])
            if r.returncode != 0:
                return False
        listing = self.cache_dir / "loop-list.txt"
        entries = [f"file '{unit_file.name}'"] * repeats + ([f"file '{tail_file.name}'"] if rest else [])
        listing.write_text("ffconcat version 1.0\n" + "\n".join(entries) + "\n", encoding="utf-8")
        if on_progress:
            on_progress(0.1)
        self.emit(status="Đang nối đoạn loop thành video…")
        r = self.ffmpeg(["-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy",
                         "-video_track_timescale", "90000", str(video_only)])
        if r.returncode != 0:
            return False
        for leftover in (unit_file, tail_file, listing):
            Path(leftover).unlink(missing_ok=True)
        return True

    def try_fast_loop(self, cfg, videos, video_index, total_frames, target, spans, temp, number,
                      playlists, gpu, base, out_path, audio_args, audio_graph, audio_label):
        """Đường nhanh cho Loop 1 video khi không bật lớp phủ nào."""
        if not videos:
            return False
        clip = Path(videos[video_index % len(videos)])
        n = ot.frames_for(cfg.get("trans_seconds")) if cfg.get("trans_enabled") else 0
        style = cfg.get("trans_style") or ot.MIX_LABEL
        video_only = temp / "video.mp4"
        self.emit(status="Loop 1 video: dựng 1 đoạn loop rồi nối lặp (không mã hóa lại cả video).",
                  progress=number / playlists)
        try:
            ok = self.fast_loop_video(clip, total_frames, n, style, self.encode_args(cfg, gpu),
                                      str(video_only))
        except Exception:  # noqa: BLE001 - lỗi thì quay về đường thường
            ok = False
        if not ok:
            return False
        audio_file = temp / "audio.m4a"
        self.emit(status="Đang mã hóa âm thanh…", progress=(number + 0.6) / playlists)
        r = self.ffmpeg(["-f", "concat", "-safe", "0", "-i", str(temp / "audio.txt")] + list(audio_args)
                        + ["-filter_complex", audio_graph, "-map", audio_label,
                           "-c:a", "aac", "-aac_coder", "fast", "-profile:a", "aac_low", "-b:a", "384k",
                           "-ar", "48000", "-ac", "2", "-t", f"{target:.3f}", str(audio_file)])
        if r.returncode != 0:
            return False
        self.emit(status="Đang ghép hình và tiếng…", progress=(number + 0.9) / playlists)
        r = self.ffmpeg(["-i", str(video_only), "-i", str(audio_file), "-map", "0:v:0", "-map", "1:a:0",
                         "-c", "copy", "-movflags", "+faststart", str(out_path)])
        if r.returncode != 0:
            return False
        self.emit(status="Đang kiểm tra chuẩn file đầu ra…", progress=(number + 0.95) / playlists)
        self.verify_output(out_path, target)
        info = ["Loop 1 video: dựng 1 đoạn loop rồi nối lặp (không mã hóa lại cả video)."]
        self.write_note(out_path.with_suffix(".txt"), base, spans, cfg, target, info)
        self.emit(status=f"Đã xuất: {out_path.name}", progress=(number + 1) / playlists)
        return True

    def has_audio(self, path):
        key = "a:" + str(path)
        if key not in self.streams:
            try:
                out = subprocess.run(
                    [self.ffprobe_exe, "-v", "error", "-select_streams", "a:0",
                     "-show_entries", "stream=index", "-of", "csv=p=0", str(path)],
                    capture_output=True, creationflags=FLAGS, timeout=30,
                ).stdout.decode("utf-8", "replace").strip()
            except (OSError, subprocess.TimeoutExpired):
                out = ""
            self.streams[key] = bool(out)
        return self.streams[key]

    def mix_video_audio(self, timeline, n, target, parts, audio_label, first_idx):
        """Trộn tiếng gốc của video nền vào bản âm thanh (cùng vị trí, cùng chuyển cảnh)."""
        labels = []
        for k, (clip, frames, _name, _f) in enumerate(timeline):
            dur = frames / 30.0
            if self.has_audio(clip):
                parts.append(
                    f"[{first_idx + k}:a]atrim=0:{dur:.3f},asetpts=PTS-STARTPTS,"
                    f"aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[va{k}]"
                )
            else:
                parts.append(
                    f"anullsrc=r=48000:cl=stereo,atrim=0:{dur:.3f},"
                    f"aformat=sample_fmts=fltp:channel_layouts=stereo[va{k}]"
                )
            labels.append(f"va{k}")
        cur = labels[0]
        for k in range(1, len(labels)):
            if n:
                parts.append(f"[{cur}][{labels[k]}]acrossfade=d={n / 30:.3f}:c1=tri:c2=tri[vax{k}]")
            else:
                parts.append(f"[{cur}][{labels[k]}]concat=n=2:v=0:a=1[vax{k}]")
            cur = f"vax{k}"
        parts.append(f"[{cur}]atrim=0:{target:.3f},asetpts=PTS-STARTPTS[vidA]")
        parts.append(f"{audio_label}[vidA]amix=inputs=2:duration=first:normalize=0[aout2]")
        return "[aout2]"

    def build_and_encode(self, cfg, songs, target, total_frames, base, out_path, temp, number,
                         playlists, rng, gpu, videos, video_index):
        spans = []
        cursor = 0.0
        for path in songs:
            d = self.duration(path)
            if d <= 0:
                continue
            spans.append((path, cursor, min(d, target - cursor), cursor + d > target))
            cursor += d
            if cursor >= target:
                break
        listfile = temp / "audio.txt"
        lines = []
        for path, _s, _l, _cut in spans:
            safe = str(path).replace("'", "'\\''")
            lines.append(f"file '{safe}'\n")
        listfile.write_text("".join(lines), encoding="utf-8")

        args = ["-f", "concat", "-safe", "0", "-i", str(listfile)]
        parts = []
        idx = 1

        sfx_pick = None
        if cfg.get("sfx_enabled"):
            banks = [b for i, b in enumerate(osf.BANK_NAMES) if b in (cfg.get("sfx_banks") or [])]
            sfx_pick = osf.pick([False] * 0 + [bool(b in banks) for b in osf.BANK_NAMES], rng)
            if sfx_pick is not None and not osf.sound_file(*sfx_pick).is_file():
                raise ValueError("Thiếu file sound effect trong bản cài: " + osf.sound_file(*sfx_pick).name)
        audio_args, audio_graph, audio_label = osf.audio_graph(
            sfx_pick, sfx_gain(cfg.get("sfx_gain", osf.DEFAULT_GAIN_DB)),
            target, float(cfg.get("fade") or 0),
        )
        args += audio_args
        idx += 1 if audio_args else 0
        parts.append(audio_graph)

        if cfg.get("loop_single_video") and not cfg.get("video_audio") and not any(
                cfg.get(k) for k in ("fx_enabled", "cw_enabled", "cta_enabled", "cam_enabled", "lyr_enabled")):
            if self.try_fast_loop(cfg, videos, video_index, total_frames, target, spans, temp,
                                  number, playlists, gpu, base, out_path,
                                  audio_args, audio_graph, audio_label):
                return

        timeline, n = self.plan_timeline(videos if len(videos) == 1 or not cfg.get("loop_single_video") else videos,
                                         cfg, total_frames, rng)
        if cfg.get("loop_single_video"):
            clip = videos[video_index % len(videos)]
            timeline, n = [(clip, total_frames, None, total_frames)], 0
        video_first_idx = idx
        video_args, current, idx = self.build_video_chain(timeline, n, parts, idx)
        args += video_args
        if cfg.get("video_audio"):
            audio_label = self.mix_video_audio(timeline, n, target, parts, audio_label, video_first_idx)

        bounds = [(s, s + l) for _p, s, l, _c in spans]  # plan_effects/plan_waves cần [(bắt đầu, kết thúc)]
        info = []
        current, idx = self.add_effects(cfg, bounds, target, parts, current, idx, rng, args)
        current, idx = self.add_waves(cfg, bounds, target, parts, current, idx, rng, args)
        current, idx = self.add_cta(cfg, target, parts, current, idx, rng, args)
        current, idx = self.add_camera(cfg, temp, parts, current, idx, args)
        current, idx = self.add_lyrics(cfg, spans, target, temp, parts, current, idx, info)
        parts.append(
            f"[{current}]setfield=prog,setparams=range=limited:color_primaries=bt709:"
            f"color_trc=bt709:colorspace=bt709,format=yuv420p[v]"
        )

        cmd = ["-filter_complex_threads", str(os.cpu_count() or 4),
               "-filter_complex", ";".join(parts), "-map", "[v]", "-map", audio_label]
        cmd += self.encode_args(cfg, gpu)
        cmd += ["-c:a", "aac", "-aac_coder", "fast", "-profile:a", "aac_low", "-b:a", "384k", "-ar", "48000", "-ac", "2"]
        cmd += ["-t", f"{target:.3f}", "-movflags", "+faststart", str(out_path)]
        self.emit(status="Ghép và xuất MP4…", progress=number / playlists)
        self.ffmpeg_progress(args + cmd, target, f"Playlist {number + 1}/{playlists} • {base}", number / playlists)
        self.emit(status="Đang kiểm tra chuẩn file đầu ra…", progress=(number + 0.95) / playlists)
        self.verify_output(out_path, target)
        self.write_note(out_path.with_suffix(".txt"), base, spans, cfg, target, info)
        self.emit(status=f"Đã xuất: {out_path.name}", progress=(number + 1) / playlists)

    def write_note(self, path, base, spans, cfg, target, info):
        lines = [f"{APP} {VERSION}", f"Thời lượng: {stamp(target)}"]
        lines.append("NHẠC:")
        for p, start, length, cut in spans:
            lines.append(f"  {stamp(start)}  {Path(p).name} ({length:.2f}s)" + (" [CẮT CUỐI]" if cut else ""))
        lines.append("VIDEO (đã bỏ tiếng):")
        lines.append(f"  {cfg.get('video')}")
        if cfg.get("trans_enabled"):
            lines.append(f"CHUYỂN CẢNH: {cfg.get('trans_style')} • {cfg.get('trans_seconds')} giây mỗi chỗ nối")
        if cfg.get("cw_enabled"):
            lines.append("SÓNG NHẠC TỪ CLIP: " + ", ".join(cfg.get("cw_items") or [])
                         + (" (cố định 1 kiểu cả video)" if cfg.get("cw_fixed") else ""))
        if cfg.get("video_audio"):
            lines.append("GIỮ TIẾNG GỐC VIDEO NỀN: có")
        if cfg.get("fx_enabled"):
            lines.append("HIỆU ỨNG NHẠC: " + (cfg.get("fx_choice") or ", ".join(cfg.get("fx_pool") or [])))
        if cfg.get("cam_enabled"):
            lines.append("KHUNG MÁY QUAY LIVE: " + str(cfg.get("cam_style")))
        if cfg.get("sfx_enabled"):
            lines.append(f"SOUND EFFECT: {cfg.get('sfx_gain')} dB")
        if cfg.get("cta_enabled"):
            lines.append("NÚT KÊU GỌI: " + ", ".join(cfg.get("cta_buttons") or []))
        lines.extend(info)
        try:
            path.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
        except OSError:
            pass

    # --- xuất MP3
    def render_mp3(self, cfg):
        for tool in ("ffmpeg", "ffprobe"):
            exe = media_tool(tool)
            if not exe or (os.path.sep in exe and not Path(exe).is_file()):
                raise ValueError(f"Chưa tìm thấy {tool}. Hãy cài FFmpeg và thêm vào PATH.")
        self.ffmpeg_exe, self.ffprobe_exe = media_tool("ffmpeg"), media_tool("ffprobe")
        out = Path(cfg.get("output") or "")
        if not str(cfg.get("output") or "").strip():
            raise ValueError("Hãy chọn thư mục xuất.")
        out.mkdir(parents=True, exist_ok=True)
        playlists = int(cfg.get("playlists") or 1)
        groups = self.collect_groups(cfg)
        self.emit(status="Đang kiểm tra nhạc…", progress=0.0)
        for pi in range(playlists):
            self.check_cancel()
            base = self._paths(out, pi, cfg)
            out_path = out / (base + ".mp3")
            if out_path.exists():
                raise ValueError(f"Tên đầu ra đã tồn tại: {out_path.name}. Hãy đổi STT hoặc tên playlist.")
            rng = random.Random()
            songs, target = self.pick_playlist_songs(groups, cfg, rng)
            temp = Path(tempfile.mkdtemp(prefix=".musicmix-", dir=str(out)))
            try:
                lines = []
                for p in songs:
                    lines.append("file '" + str(p).replace("'", "'\\''") + "'\n")
                listfile = temp / "audio.txt"
                listfile.write_text("".join(lines), encoding="utf-8")
                fade = float(cfg.get("fade") or 0)
                sfx_pick = None
                if cfg.get("sfx_enabled"):
                    banks = cfg.get("sfx_banks") or []
                    sfx_pick = osf.pick([b in banks for b in osf.BANK_NAMES], rng)
                audio_args, graph, label = osf.audio_graph(
                    sfx_pick, sfx_gain(cfg.get("sfx_gain", osf.DEFAULT_GAIN_DB)), target, fade,
                )
                args = ["-f", "concat", "-safe", "0", "-i", str(listfile)] + audio_args
                args += ["-filter_complex", graph, "-map", label,
                         "-c:a", "libmp3lame", "-b:a", MP3_BITRATE, "-ar", "48000", "-ac", "2",
                         "-t", f"{target:.3f}", str(out_path)]
                self.emit(status=f"Đang xuất MP3 {pi + 1}/{playlists}…", progress=pi / playlists)
                self.ffmpeg_progress(args, target, f"Playlist {pi + 1}/{playlists} • {base}", pi / playlists)
                self.verify_mp3(out_path, target)
            finally:
                shutil.rmtree(temp, ignore_errors=True)
            self.emit(status=f"Đã xuất: {out_path.name}", progress=(pi + 1) / playlists)
        self.emit(status="Xong.", progress=1.0)
        return True


# --------------------------------------------------------------------------- App (Tkinter)
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP)
        self.configure(bg=WORKSPACE)
        self.geometry("1220x860")
        self.minsize(1080, 760)
        self.home = HOME
        self.home.mkdir(parents=True, exist_ok=True)
        self.authorized = False
        self.license_monitor_enabled = False
        self.queue = queue.Queue()
        self.worker = None
        self.cancel_event = threading.Event()
        self.render_clock = None
        self.record_history = read_json(self.home / "history.json", {})
        self.font_family = pick_font_family()
        self._style()
        self.icons = create_icons(self, ACCENT)
        self.v = {}
        self._make_vars()
        self._build()
        self.load_settings()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(120, self.poll)

    # --- biến cấu hình
    DEFAULTS = {
        "folders": ["", "", "", ""], "counts": [0, 0, 0, 0], "unlimited_duration": False,
        "video": "", "output": "", "output_format": FORMAT_MP4, "mode": "1 tổ hợp",
        "loop_single_video": False, "video_audio": False, "trans_enabled": False,
        "trans_seconds": str(ot.DEFAULT_SECONDS), "trans_style": ot.MIX_LABEL,
        "playlists": 1, "start": 1, "name": "Playlist", "duration_mode": "Khoảng thời gian",
        "minimum": "600", "maximum": "900", "fade": "2", "quality": DEFAULT_QUALITY,
        "video_bitrate": "", "acceleration": "CPU + GPU", "speed_mode": SPEED_MODES[0],
        "fx_enabled": False, "fx_choice": oe.RANDOM_LABEL, "fx_pool": list(oe.EFFECT_NAMES),
        "fx_per_song": True, "fx_opacity": "100",
        "lyr_enabled": False, "lyr_folder": "", "lyr_font": "Segoe UI", "lyr_font_file": "",
        "lyr_size": oly.DEFAULT_SIZE, "lyr_custom": "", "lyr_pos": oly.POSITIONS[0],
        "lyr_x": str(oly.DEFAULT_X), "lyr_y": str(oly.DEFAULT_Y), "lyr_color": "Trắng",
        "lyr_style": oly.DEFAULT_STYLE,
        "sfx_enabled": False, "sfx_banks": [], "sfx_gain": str(osf.DEFAULT_GAIN_DB),
        "cw_enabled": False, "cw_fixed": False, "cw_choice": "Ngẫu nhiên", "cw_items": list(ocw.NAMES),
        "cw_circle": str(ocw.DEFAULT_CIRCLE_SIZE), "cw_line": str(ocw.DEFAULT_LINE_SIZE),
        "cw_opacity": str(ocw.DEFAULT_OPACITY),
        "cam_style": oc.CAM_STYLES[0], "cam_enabled": False, "cam_parts": list(oc.CAM_PARTS),
        "cam_label": "", "cam_iso": oc.CAM_DEFAULTS["iso"], "cam_f": oc.CAM_DEFAULTS["f"],
        "cam_speed": oc.CAM_DEFAULTS["speed"], "cam_awb": oc.CAM_DEFAULTS["awb"],
        "cta_enabled": False, "cta_buttons": [ob.CTA_NAMES[0]], "cta_corner": ob.CTA_CORNERS[0],
        "cta_min": "5", "cta_max": "10",
    }

    def _make_vars(self):
        for key, value in self.DEFAULTS.items():
            if isinstance(value, bool):
                self.v[key] = tk.BooleanVar(value=value)
            elif isinstance(value, int):
                self.v[key] = tk.IntVar(value=value)
            else:
                self.v[key] = tk.StringVar(value=str(value))
        for i in range(4):
            self.v[f"folder{i}"] = tk.StringVar(value="")
            self.v[f"count{i}"] = tk.IntVar(value=0)
        self.tmin = [tk.StringVar(value="0"), tk.StringVar(value="10"), tk.StringVar(value="0")]
        self.tmax = [tk.StringVar(value="0"), tk.StringVar(value="15"), tk.StringVar(value="0")]
        for key, group in (("minimum", self.tmin), ("maximum", self.tmax)):
            try:
                seconds = int(float(self.DEFAULTS[key]))
            except ValueError:
                seconds = 0
            group[0].set(str(seconds // 3600))
            group[1].set(str(seconds % 3600 // 60))
            group[2].set(str(seconds % 60))
        self.var_log = tk.StringVar(value="")
        self.var_status = tk.StringVar(value="Sẵn sàng.")
        self.var_progress = tk.DoubleVar(value=0.0)

    def _style(self):
        import tkinter.font as tkfont
        family = self.font_family
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
            try:
                tkfont.nametofont(name).configure(family=family, size=10)
            except tk.TclError:
                pass
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TCombobox", fieldbackground=FIELD, background=FIELD, foreground=TEXT,
                        arrowcolor=MUTED, bordercolor=INPUT_BORDER, lightcolor=FIELD,
                        darkcolor=FIELD, padding=4)
        style.map("TCombobox",
                  fieldbackground=[("readonly", FIELD), ("disabled", CARD)],
                  foreground=[("readonly", TEXT), ("disabled", HINT_TEXT)],
                  selectbackground=[("readonly", FIELD)],
                  selectforeground=[("readonly", TEXT)],
                  bordercolor=[("focus", ACCENT)])
        style.configure("Horizontal.TProgressbar", troughcolor="#2a2c31", background=ACCENT,
                        bordercolor=CARD_BORDER, lightcolor=ACCENT, darkcolor=ACCENT)
        # style cho hộp thoại kích hoạt
        style.configure("Title.TLabel", background=WORKSPACE, foreground=TEXT, font=(family, 14, "bold"))
        style.configure("Hint.TLabel", background=WORKSPACE, foreground=HINT_TEXT, font=(family, 9))
        style.configure("Primary.TButton", background=PRIMARY_BG, foreground=PRIMARY_FG,
                        font=(family, 10, "bold"), padding=(14, 6), borderwidth=0)
        style.map("Primary.TButton", background=[("active", ACCENT)])
        style.configure("TButton", background=BTN_BG, foreground=TEXT, padding=(12, 5), bordercolor=BTN_BORDER)
        style.configure("TEntry", fieldbackground=FIELD, foreground=TEXT, bordercolor=INPUT_BORDER)
        style.configure("TFrame", background=WORKSPACE)
        style.configure("TLabelframe", background=WORKSPACE)
        style.configure("TLabelframe.Label", background=WORKSPACE, foreground=TEXT)
        self.option_add("*TCombobox*Listbox.background", FIELD)
        self.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
        self.option_add("*TCombobox*Listbox.selectForeground", PRIMARY_FG)

    # --- khối giao diện
    def card(self, parent, title, icon=None):
        box = tk.Frame(parent, bg=CARD, highlightbackground=CARD_BORDER, highlightthickness=1)
        box.pack(fill="x", pady=(0, 12))
        head = tk.Frame(box, bg=CARD)
        head.pack(fill="x", padx=14, pady=(10, 6))
        if icon and icon in self.icons:
            tk.Label(head, image=self.icons[icon], bg=CARD).pack(side="left", padx=(0, 6))
        tk.Label(head, text=title, bg=CARD, fg=TEXT, font=(self.font_family, 10, "bold")).pack(side="left")
        body = tk.Frame(box, bg=CARD)
        body.pack(fill="x", padx=14, pady=(0, 12))
        body.head = head
        return body

    def lbl(self, parent, text, fg=None, width=None):
        lab = tk.Label(parent, text=text, bg=CARD, fg=fg or LABEL_TEXT, font=(self.font_family, 9))
        if width:
            lab.configure(width=width, anchor="w")
        return lab

    def entry(self, parent, var, width=18):
        return tk.Entry(parent, textvariable=var, width=width, bg=FIELD, fg=TEXT, insertbackground=TEXT,
                        relief="flat", highlightthickness=1, highlightbackground=INPUT_BORDER,
                        highlightcolor=ACCENT, font=(self.font_family, 10))

    def button(self, parent, text, command, primary=False, width=None, small=False):
        bg = PRIMARY_BG if primary else BTN_BG
        fg = PRIMARY_FG if primary else TEXT
        btn = tk.Button(parent, text=text, command=command, bg=bg, fg=fg,
                        activebackground=("#6fd3b4" if primary else "#303032"),
                        activeforeground=fg, relief="flat", bd=0, highlightthickness=1,
                        highlightbackground=(PRIMARY_BG if primary else BTN_BORDER),
                        font=(self.font_family, 9, "bold" if primary else "normal"),
                        padx=(14 if primary else 10), pady=(7 if primary else 4))
        if width:
            btn.configure(width=width)
        return btn

    def check(self, parent, var, text):
        return tk.Checkbutton(parent, text=text, variable=var, bg=CARD, fg=LABEL_TEXT,
                              activebackground=CARD, activeforeground=TEXT, selectcolor=FIELD,
                              highlightthickness=0, bd=0, font=(self.font_family, 9))

    def radio(self, parent, var, value, text):
        return tk.Radiobutton(parent, text=text, variable=var, value=value, bg=CARD, fg=LABEL_TEXT,
                              activebackground=CARD, activeforeground=TEXT, selectcolor=FIELD,
                              highlightthickness=0, bd=0, font=(self.font_family, 9))

    def combo(self, parent, var, values, width=18):
        return ttk.Combobox(parent, textvariable=var, values=list(values), state="readonly", width=width,
                            font=(self.font_family, 10))

    def spin(self, parent, var, lo=0, hi=9999, width=5):
        return tk.Spinbox(parent, from_=lo, to=hi, textvariable=var, width=width, bg=FIELD, fg=TEXT,
                          buttonbackground="#2a2c31", insertbackground=TEXT, relief="flat",
                          highlightthickness=1, highlightbackground=INPUT_BORDER, highlightcolor=ACCENT,
                          font=(self.font_family, 10))

    def field_row(self, parent, label, builder, label_width=30, pady=3):
        row = tk.Frame(parent, bg=CARD)
        row.pack(fill="x", pady=pady)
        self.lbl(row, label, width=label_width).pack(side="left")
        widget = builder(row)
        widget.pack(side="left")
        return row, widget

    def _build(self):
        # --- header
        header = tk.Frame(self, bg="#1f1f1f")
        header.pack(fill="x")
        tk.Label(header, text=APP, bg="#1f1f1f", fg=TEXT, font=(self.font_family, 11, "bold")).pack(
            side="left", padx=(18, 8), pady=10)
        self.var_version = tk.StringVar(value=f"v{VERSION}")
        tk.Label(header, textvariable=self.var_version, bg="#1f1f1f", fg=MUTED,
                 font=(self.font_family, 9)).pack(side="left")
        self.button(header, "Bản quyền", self.show_license).pack(side="right", padx=(0, 18), pady=8)

        # --- tab bar
        tabs = tk.Frame(self, bg=WORKSPACE)
        tabs.pack(fill="x", padx=18, pady=(6, 0))
        self.tab_buttons = []
        self.tab_frames = []
        bar = tk.Frame(tabs, bg=WORKSPACE)
        bar.pack(fill="x")
        for i, name in enumerate(("1. Nguồn + xuất", "2. Hiệu ứng", "3. Lyric")):
            btn = tk.Button(bar, text=name, bd=0, relief="flat", bg=WORKSPACE, fg=MUTED,
                            activebackground=WORKSPACE, activeforeground=ACCENT,
                            highlightthickness=0, font=(self.font_family, 10), padx=14, pady=6,
                            command=lambda idx=i: self.show_tab(idx))
            btn.pack(side="left", padx=(0, 4))
            self.tab_buttons.append(btn)
        tk.Frame(tabs, bg=CARD_BORDER, height=1).pack(fill="x")

        # --- nội dung
        content = tk.Frame(self, bg=WORKSPACE)
        content.pack(fill="both", expand=True, padx=18, pady=(10, 0))
        for _ in range(3):
            frame = tk.Frame(content, bg=WORKSPACE)
            self.tab_frames.append(frame)
        self._build_source_tab(self.tab_frames[0])
        self._build_effects_tab(self.tab_frames[1])
        self._build_lyric_tab(self.tab_frames[2])

        # --- footer
        footer = tk.Frame(self, bg=WORKSPACE)
        footer.pack(side="bottom", fill="x")
        tk.Frame(footer, bg=CARD_BORDER, height=1).pack(fill="x")
        self.var_summary = tk.StringVar(value="Tóm tắt: chưa chọn nguồn nhạc.")
        tk.Label(footer, textvariable=self.var_summary, bg=WORKSPACE, fg=MUTED,
                 font=(self.font_family, 9), anchor="w").pack(fill="x", padx=18, pady=(6, 0))
        row = tk.Frame(footer, bg=WORKSPACE)
        row.pack(fill="x", padx=18, pady=(4, 0))
        ttk.Progressbar(row, variable=self.var_progress, maximum=1.0,
                        style="Horizontal.TProgressbar").pack(fill="x", pady=(0, 6))
        status_line = tk.Frame(footer, bg=WORKSPACE)
        status_line.pack(fill="x", padx=18, pady=(0, 6))
        tk.Label(status_line, textvariable=self.var_status, bg=WORKSPACE, fg=TEXT,
                 font=(self.font_family, 9)).pack(side="left")
        self.var_clock = tk.StringVar(value="Đã chạy: 00:00:00  ·  Còn khoảng: --:--:--")
        tk.Label(status_line, textvariable=self.var_clock, bg=WORKSPACE, fg=MUTED,
                 font=(self.font_family, 9)).pack(side="right")

        line = tk.Frame(footer, bg=WORKSPACE)
        line.pack(fill="x", padx=18, pady=(0, 10))
        self.btn_start = self.button(line, "Tạo video", self.begin, primary=True)
        self.btn_start.pack(side="left")
        self.btn_cancel = self.button(line, "Hủy", self.cancel)
        self.btn_cancel.pack(side="left", padx=(8, 0))
        self.btn_cancel.configure(state="disabled")
        self.button(line, "Mở thư mục xuất", self.open_output).pack(side="right", padx=(8, 0))
        self.button(line, "Kiểm tra cập nhật", self.check_update).pack(side="right")
        self.show_tab(0)
        for key, var in self.v.items():
            var.trace_add("write", lambda *_: self.refresh_summary())
        for i in range(4):
            self.v[f"folder{i}"].trace_add("write", lambda *_: self.refresh_available())
        self.v["video"].trace_add("write", lambda *_: self.refresh_available())

    def show_tab(self, index):
        for i, frame in enumerate(self.tab_frames):
            if i == index:
                frame.pack(fill="both", expand=True)
            else:
                frame.pack_forget()
        for i, btn in enumerate(self.tab_buttons):
            btn.configure(fg=(ACCENT if i == index else MUTED),
                          font=(self.font_family, 10, "bold" if i == index else "normal"),
                          highlightthickness=(1 if i == index else 0),
                          highlightbackground=ACCENT)

    # --- tab 1: nguồn + xuất
    def _build_source_tab(self, tab):
        left = tk.Frame(tab, bg=WORKSPACE)
        left.pack(side="left", fill="both", expand=True)
        right = tk.Frame(tab, bg=WORKSPACE)
        right.pack(side="left", fill="both", expand=True, padx=(14, 0))

        # Kho nhạc
        body = self.card(left, "Kho nhạc", "source")
        self.button(body.head, "Quét lại", self.refresh_available, small=True).pack(side="right")
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x", pady=(0, 6))
        self.lbl(row, "Chế độ tổ hợp", width=18).pack(side="left")
        self.combo(row, self.v["mode"], list(MODES), width=16).pack(side="left")
        head_row = tk.Frame(body, bg=CARD)
        head_row.pack(fill="x")
        self.lbl(head_row, "Nhóm", fg=HINT_TEXT, width=10).pack(side="left")
        self.lbl(head_row, "Thư mục", fg=HINT_TEXT, width=30).pack(side="left")
        self.lbl(head_row, "Có sẵn", fg=HINT_TEXT, width=6).pack(side="left", padx=(4, 0))
        self.lbl(head_row, "Số bài", fg=HINT_TEXT).pack(side="left", padx=(6, 0))
        self.avail_labels = []
        for i, name in enumerate(GROUPS):
            row = tk.Frame(body, bg=CARD)
            row.pack(fill="x", pady=2)
            self.lbl(row, name, width=10).pack(side="left")
            self.entry(row, self.v[f"folder{i}"], width=30).pack(side="left", fill="x", expand=True)

            def pick(idx=i):
                chosen = filedialog.askdirectory(title="Chọn thư mục nhạc")
                if chosen:
                    self.v[f"folder{idx}"].set(chosen)
                    self.refresh_available()
            self.button(row, "Chọn…", pick).pack(side="left", padx=(4, 0))
            avail = tk.Label(row, text="0", bg=CARD, fg=MUTED, width=6, font=(self.font_family, 9))
            avail.pack(side="left")
            self.avail_labels.append(avail)
            self.spin(row, self.v[f"count{i}"], 0, 9999, width=5).pack(side="left", padx=(6, 0))

        # Video nền
        body = self.card(left, "Video nền", "video")
        self.var_video_count = tk.StringVar(value="0 video")
        tk.Label(body.head, textvariable=self.var_video_count, bg=CARD, fg=ACCENT,
                 font=(self.font_family, 9)).pack(side="right")
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x", pady=2)
        self.lbl(row, "Kho video", width=12).pack(side="left")
        self.entry(row, self.v["video"], width=40).pack(side="left", fill="x", expand=True)

        def pick_video():
            chosen = filedialog.askdirectory(title="Chọn kho video")
            if chosen:
                self.v["video"].set(chosen)
                self.refresh_available()
        self.button(row, "Chọn…", pick_video).pack(side="left", padx=(4, 0))
        self.check(body, self.v["loop_single_video"], "Loop 1 video").pack(anchor="w", pady=(4, 0))
        self.check(body, self.v["video_audio"], "Giữ tiếng gốc video nền").pack(anchor="w", pady=(2, 0))
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x", pady=(2, 0))
        self.check(row, self.v["trans_enabled"], "Chuyển cảnh giữa các clip").pack(side="left")
        self.combo(row, self.v["trans_style"], list(ot.NAMES) + [ot.MIX_LABEL], width=18).pack(
            side="left", padx=(8, 0))
        self.spin(row, self.v["trans_seconds"], 0.3, 1.5, width=5).pack(side="left", padx=(6, 0))
        self.lbl(row, "giây").pack(side="left", padx=(4, 0))
        self.lbl(body, "Ghép nhiều clip để đủ thời lượng nhạc.", fg=HINT_TEXT).pack(anchor="w", pady=(4, 0))

        # Playlist
        body = self.card(left, "Playlist", "playlist")
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x", pady=2)
        col = tk.Frame(row, bg=CARD)
        col.pack(side="left", fill="x", expand=True)
        self.lbl(col, "Tên playlist", fg=HINT_TEXT).pack(anchor="w")
        self.entry(col, self.v["name"], width=28).pack(fill="x")
        col2 = tk.Frame(row, bg=CARD)
        col2.pack(side="left", padx=(10, 0))
        self.lbl(col2, "Số playlist", fg=HINT_TEXT).pack(anchor="w")
        self.spin(col2, self.v["playlists"], 1, 999, width=6).pack()
        col3 = tk.Frame(row, bg=CARD)
        col3.pack(side="left", padx=(10, 0))
        self.lbl(col3, "STT bắt đầu", fg=HINT_TEXT).pack(anchor="w")
        self.spin(col3, self.v["start"], 0, 9999, width=6).pack()

        # Thời lượng và âm thanh
        body = self.card(right, "Thời lượng và âm thanh", "time")
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x")
        self.radio(row, self.v["duration_mode"], "Khoảng thời gian", "Khoảng thời gian").pack(side="left")
        self.radio(row, self.v["duration_mode"], "Theo số bài", "Theo số bài").pack(side="left", padx=(12, 0))
        self.check(body, self.v["unlimited_duration"], "Tắt giới hạn thời lượng").pack(anchor="w", pady=(4, 6))
        grid = tk.Frame(body, bg=CARD)
        grid.pack(fill="x")
        for c, text in enumerate(("Giờ", "Phút", "Giây")):
            self.lbl(grid, text, fg=HINT_TEXT).grid(row=0, column=c + 1, padx=4, pady=(0, 2))
        for r, (tag, prefix) in enumerate((("Từ", "min"), ("Đến", "max")), start=1):
            self.lbl(grid, tag).grid(row=r, column=0, sticky="w", padx=(0, 8))
            for c, var in enumerate(self.tmin if prefix == "min" else self.tmax):
                self.spin(grid, var, 0, (99 if c == 0 else 59), width=4).grid(
                    row=r, column=c + 1, padx=4, pady=2)
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x", pady=(8, 0))
        self.lbl(row, "Fade-out", width=12).pack(side="left")
        self.spin(row, self.v["fade"], 0, 600, width=5).pack(side="left")
        self.lbl(row, "giây").pack(side="left", padx=(4, 0))

        # Xuất video
        body = self.card(right, "Xuất video", "export")
        self.var_quality_info = tk.StringVar(value="")
        tk.Label(body, textvariable=self.var_quality_info, bg=CARD, fg=HINT_TEXT,
                 font=(self.font_family, 9)).pack(anchor="w", pady=(0, 4))
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x", pady=2)
        self.lbl(row, "Thư mục xuất", width=12).pack(side="left")
        self.entry(row, self.v["output"], width=40).pack(side="left", fill="x", expand=True)

        def pick_out():
            chosen = filedialog.askdirectory(title="Chọn thư mục xuất")
            if chosen:
                self.v["output"].set(chosen)
        self.button(row, "Chọn…", pick_out).pack(side="left", padx=(4, 0))
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x", pady=2)
        self.lbl(row, "Định dạng", width=12).pack(side="left")
        self.combo(row, self.v["output_format"], FORMATS, width=15).pack(side="left")
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x", pady=2)
        self.lbl(row, "Xử lý", width=12).pack(side="left")
        self.combo(row, self.v["acceleration"], ("CPU + GPU", "CPU"), width=12).pack(side="left")
        self.lbl(row, "Chất lượng", width=10).pack(side="left", padx=(8, 0))
        self.combo(row, self.v["quality"], list(QUALITY), width=10).pack(side="left")
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x", pady=2)
        self.lbl(row, "Tốc độ xuất", width=12).pack(side="left")
        self.combo(row, self.v["speed_mode"], SPEED_MODES, width=12).pack(side="left")
        self.lbl(row, "Nhanh hơn = nén kém hơn chút", fg=HINT_TEXT).pack(side="left", padx=(6, 0))
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x", pady=2)
        self.lbl(row, "Bitrate (Mbps)", width=16).pack(side="left")
        self.entry(row, self.v["video_bitrate"], width=8).pack(side="left")
        self.lbl(row, "trống = theo chất lượng", fg=HINT_TEXT).pack(side="left", padx=(6, 0))

    # --- tab 2: hiệu ứng
    def _build_effects_tab(self, tab):
        left = tk.Frame(tab, bg=WORKSPACE)
        left.pack(side="left", fill="both", expand=True)
        right = tk.Frame(tab, bg=WORKSPACE)
        right.pack(side="left", fill="both", expand=True, padx=(14, 0))

        body = self.card(left, "Hiệu ứng nhạc", "effect")
        self.check(body, self.v["fx_enabled"], "Bật hiệu ứng nhạc").pack(anchor="w", pady=2)
        self.field_row(body, "Chọn hiệu ứng", lambda r: self.combo(r, self.v["fx_choice"],
                       [oe.RANDOM_LABEL] + list(oe.EFFECT_NAMES), width=22))
        self.check(body, self.v["fx_per_song"], "Đổi hiệu ứng theo từng bài").pack(anchor="w", pady=2)
        self.field_row(body, "Độ đậm (5–100)", lambda r: self.spin(r, self.v["fx_opacity"], 5, 100, width=5))

        body = self.card(left, "Khung máy quay live", "video")
        self.check(body, self.v["cam_enabled"], "Bật khung máy quay").pack(anchor="w", pady=2)
        self.field_row(body, "Kiểu khung", lambda r: self.combo(r, self.v["cam_style"],
                       oc.CAM_STYLES, width=30))
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x", pady=4)
        self.lbl(row, "Thành phần", width=18).pack(side="left", anchor="n")
        parts = tk.Frame(row, bg=CARD)
        parts.pack(side="left")
        self.cam_part_vars = {}
        for k, part in enumerate(oc.CAM_PARTS):
            var = tk.BooleanVar(value=True)
            self.cam_part_vars[part] = var
            self.check(parts, var, part).grid(row=k // 2, column=k % 2, sticky="w", padx=(0, 18), pady=1)
        self.field_row(body, "Nội dung nhãn", lambda r: self.entry(r, self.v["cam_label"], width=20))
        self.field_row(body, "ISO", lambda r: self.entry(r, self.v["cam_iso"], width=8))
        self.field_row(body, "Khẩu độ F", lambda r: self.entry(r, self.v["cam_f"], width=8))
        self.field_row(body, "Tốc độ màn trập", lambda r: self.entry(r, self.v["cam_speed"], width=8))
        self.field_row(body, "Cân bằng trắng", lambda r: self.entry(r, self.v["cam_awb"], width=8))

        body = self.card(right, "Sóng nhạc từ clip", "effect")
        self.check(body, self.v["cw_enabled"], "Bật sóng nhạc từ clip").pack(anchor="w", pady=2)
        self.check(body, self.v["cw_fixed"], "Cố định 1 kiểu cả video").pack(anchor="w", pady=(0, 2))
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x", pady=2)
        self.lbl(row, "Kiểu sóng", width=14).pack(side="left")
        self.combo(row, self.v["cw_choice"], ("Ngẫu nhiên",) + ocw.NAMES, width=24).pack(side="left")
        self.field_row(body, "Cỡ vòng tròn (15–90 %)", lambda r: self.spin(r, self.v["cw_circle"], 15, 90))
        self.field_row(body, "Cỡ sóng ngang (20–100 %)", lambda r: self.spin(r, self.v["cw_line"], 20, 100))
        self.field_row(body, "Độ đậm (5–100)", lambda r: self.spin(r, self.v["cw_opacity"], 5, 100))

        body = self.card(right, "Sound effect", "effect")
        self.check(body, self.v["sfx_enabled"], "Bật sound effect").pack(anchor="w", pady=2)
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x", pady=2)
        self.lbl(row, "Kho âm thanh", width=18).pack(side="left")
        self.v["sfx_bank0"] = tk.BooleanVar(value=False)
        self.check(row, self.v["sfx_bank0"], osf.BANK_NAMES[0]).pack(side="left")
        self.field_row(body, "Gain (dB, -40..10)", lambda r: self.spin(r, self.v["sfx_gain"], -40, 10))

        body = self.card(right, "Nút kêu gọi", "playlist")
        self.check(body, self.v["cta_enabled"], "Bật nút kêu gọi").pack(anchor="w", pady=2)
        self.cta_btn_vars = {}
        for name in ob.CTA_NAMES:
            var = tk.BooleanVar(value=name == ob.CTA_NAMES[0])
            self.cta_btn_vars[name] = var
            self.check(body, var, name).pack(anchor="w")
        self.field_row(body, "Góc hiển thị", lambda r: self.combo(r, self.v["cta_corner"],
                       ob.CTA_CORNERS, width=16))
        self.field_row(body, "Cách nhau tối thiểu (phút)", lambda r: self.spin(r, self.v["cta_min"], 0.05, 600))
        self.field_row(body, "Cách nhau tối đa (phút)", lambda r: self.spin(r, self.v["cta_max"], 0.05, 600))

    # --- tab 3: lyric
    def _build_lyric_tab(self, tab):
        left = tk.Frame(tab, bg=WORKSPACE)
        left.pack(side="left", fill="both", expand=True)
        right = tk.Frame(tab, bg=WORKSPACE)
        right.pack(side="left", fill="both", expand=True, padx=(14, 0))

        body = self.card(left, "Lyric (.lrc / .srt, tên file trùng tên bài)", "playlist")
        self.check(body, self.v["lyr_enabled"], "Bật lyric").pack(anchor="w", pady=2)
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x", pady=2)
        self.lbl(row, "Thư mục lyric", width=16).pack(side="left")
        self.entry(row, self.v["lyr_folder"], width=30).pack(side="left", fill="x", expand=True)

        def pick_lyric():
            chosen = filedialog.askdirectory(title="Chọn thư mục lyric")
            if chosen:
                self.v["lyr_folder"].set(chosen)
        self.button(row, "Chọn…", pick_lyric).pack(side="left", padx=(4, 0))
        self.field_row(body, "Font (tên họ font)", lambda r: self.entry(r, self.v["lyr_font"], width=20))
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x", pady=2)
        self.lbl(row, "Hoặc file font .ttf", width=16).pack(side="left")
        self.entry(row, self.v["lyr_font_file"], width=30).pack(side="left", fill="x", expand=True)

        def pick_font():
            chosen = filedialog.askopenfilename(title="Chọn file font",
                                                filetypes=[("Font", "*.ttf *.otf"), ("Tất cả", "*.*")])
            if chosen:
                self.v["lyr_font_file"].set(chosen)
        self.button(row, "Chọn…", pick_font).pack(side="left", padx=(4, 0))
        self.field_row(body, "Cỡ chữ", lambda r: self.combo(r, self.v["lyr_size"], oly.SIZE_NAMES, width=12))
        self.field_row(body, "Cỡ tự nhập (% chiều cao)", lambda r: self.entry(r, self.v["lyr_custom"], width=8))
        self.field_row(body, "Vị trí", lambda r: self.combo(r, self.v["lyr_pos"], list(oly.POSITIONS), width=12))
        self.field_row(body, "X (%)", lambda r: self.entry(r, self.v["lyr_x"], width=8))
        self.field_row(body, "Y (%)", lambda r: self.entry(r, self.v["lyr_y"], width=8))
        self.field_row(body, "Màu chữ", lambda r: self.combo(r, self.v["lyr_color"],
                       [c[0] for c in oly.COLORS], width=14))
        self.field_row(body, "Kiểu chữ", lambda r: self.combo(r, self.v["lyr_style"], oly.STYLE_NAMES, width=14))

        body = self.card(right, "Xem trước 16:9", "video")
        self.preview = tk.Canvas(body, width=520, height=292, bg="#303444", highlightthickness=0)
        self.preview.pack()
        self.preview.bind("<Button-1>", self._preview_click)
        self.preview.bind("<B1-Motion>", self._preview_drag)
        tk.Label(body, text="Bấm hoặc kéo vào khung để đặt vị trí chữ (chế độ Tự chọn).", bg=CARD,
                 fg=HINT_TEXT, font=(self.font_family, 9), wraplength=520, justify="left").pack(
            anchor="w", pady=(6, 0))
        self._preview_photo = None

    # --- tiện ích giao diện
    def refresh_available(self):
        for i in range(4):
            folder = self.v[f"folder{i}"].get().strip()
            self.avail_labels[i].configure(text=str(len(scan(folder, MUSIC)) if folder else 0))
        video = self.v["video"].get().strip()
        count = len(scan(video, VIDEO)) if video else 0
        self.var_video_count.set(f"{count} video")
        self.refresh_summary()

    def refresh_summary(self):
        try:
            cfg = self.config_values()
            parts = [f"Tóm tắt: {cfg['output_format']} {cfg['quality']}"]
            if cfg["loop_single_video"]:
                parts.append("Loop 1 video")
            if cfg["trans_enabled"]:
                parts.append("chuyển cảnh")
            overlays = [n for n, on in (("hiệu ứng nhạc", cfg["fx_enabled"]), ("sóng nhạc", cfg["cw_enabled"]),
                                        ("khung máy quay", cfg["cam_enabled"]), ("nút kêu gọi", cfg["cta_enabled"]),
                                        ("lyric", cfg["lyr_enabled"]), ("sound effect", cfg["sfx_enabled"])) if on]
            if cfg.get("video_audio"):
                overlays.append("tiếng video gốc")
            parts.append(("lớp phủ: " + ", ".join(overlays)) if overlays else "chưa bật lớp phủ")
            self.var_summary.set("  ·  ".join(parts))
            q = quality_spec(cfg)
            self.var_quality_info.set(f"{q['width']}x{q['height']} · 30 fps · H.264 High/{q['level']} · CBR")
        except (ValueError, KeyError, tk.TclError):
            pass

    def show_license(self):
        claims = require_license(self, HOME)
        if claims:
            self.title(license_title(claims))
            messagebox.showinfo(APP, "Bản quyền hợp lệ.")

    # --- lyric preview
    def _preview_click(self, event):
        self._preview_move(event)

    def _preview_drag(self, event):
        self._preview_move(event)

    def _preview_move(self, event):
        width, height = 520, 292
        self.v["lyr_pos"].set(oly.CUSTOM)
        self.v["lyr_x"].set(f"{max(0, min(100, event.x / width * 100)):.1f}")
        self.v["lyr_y"].set(f"{max(0, min(100, event.y / height * 100)):.1f}")
        self.refresh_preview()

    def refresh_preview(self):
        try:
            from PIL import ImageTk
            size_pct = oly.size_percent(self.v["lyr_size"].get(), self.v["lyr_custom"].get())
            color = dict(oly.COLORS).get(self.v["lyr_color"].get(), oly.DEFAULT_COLOR)
            font_file = (self.v["lyr_font_file"].get() or "").strip()
            if not font_file:
                try:
                    font_file = oly.regular_font_file(self.v["lyr_font"].get().strip()) or ""
                except Exception:  # noqa: BLE001
                    font_file = ""
            layer = oly.preview_layer(
                520, 292, font_file or None, color,
                self.v["lyr_style"].get(), size_pct, self.v["lyr_pos"].get(),
                float(self.v["lyr_x"].get() or 50), float(self.v["lyr_y"].get() or 90),
                oly.PREVIEW_TEXT,
            )
            self._preview_photo = ImageTk.PhotoImage(layer)
            self.preview.delete("all")
            self.preview.create_image(0, 0, anchor="nw", image=self._preview_photo)
        except Exception:
            pass

    # --- cấu hình
    @staticmethod
    def _hms(group):
        try:
            h, m, sec = (int(float(g.get() or 0)) for g in group)
        except ValueError:
            raise ValueError("Thời lượng: giờ/phút/giây phải là số.")
        if h < 0 or not (0 <= m <= 59) or not (0 <= sec <= 59):
            raise ValueError("Giờ phải ≥ 0; phút và giây phải từ 0 đến 59.")
        return h * 3600 + m * 60 + sec

    def config_values(self):
        folders = [self.v[f"folder{i}"].get().strip() for i in range(4)]
        counts = [int(self.v[f"count{i}"].get() or 0) for i in range(4)]
        cfg = dict(
            folders=folders, counts=counts,
            unlimited_duration=bool(self.v["unlimited_duration"].get()),
            video=self.v["video"].get().strip(), output=self.v["output"].get().strip(),
            output_format=self.v["output_format"].get(), mode=self.v["mode"].get(),
            loop_single_video=bool(self.v["loop_single_video"].get()),
            video_audio=bool(self.v["video_audio"].get()),
            trans_enabled=bool(self.v["trans_enabled"].get()),
            trans_seconds=transition_seconds(self.v["trans_seconds"].get()),
            trans_style=self.v["trans_style"].get(),
            playlists=int(self.v["playlists"].get() or 1),
            start=int(self.v["start"].get() or 1),
            name=self.v["name"].get().strip(),
            duration_mode="time" if self.v["duration_mode"].get() == "Khoảng thời gian" else "songs",
            minimum=float(self._hms(self.tmin)),
            maximum=float(self._hms(self.tmax)),
            fade=float(str(self.v["fade"].get() or 0).replace(",", ".")),
            quality=self.v["quality"].get(), video_bitrate=self.v["video_bitrate"].get().strip(),
            acceleration=self.v["acceleration"].get(),
            speed_mode=self.v["speed_mode"].get(),
            fx_enabled=bool(self.v["fx_enabled"].get()), fx_choice=self.v["fx_choice"].get(),
            fx_pool=list(oe.EFFECT_NAMES), fx_per_song=bool(self.v["fx_per_song"].get()),
            fx_opacity=fx_percent(self.v["fx_opacity"].get()),
            lyr_enabled=bool(self.v["lyr_enabled"].get()), lyr_folder=self.v["lyr_folder"].get().strip(),
            lyr_font=self.v["lyr_font"].get().strip() or "Segoe UI",
            lyr_font_file=self.v["lyr_font_file"].get().strip(),
            lyr_size=self.v["lyr_size"].get(), lyr_custom=self.v["lyr_custom"].get(),
            lyr_pos=self.v["lyr_pos"].get(),
            lyr_x=oly.parse_xy(self.v["lyr_x"].get(), self.v["lyr_y"].get())[0],
            lyr_y=oly.parse_xy(self.v["lyr_x"].get(), self.v["lyr_y"].get())[1],
            lyr_color=dict(oly.COLORS).get(self.v["lyr_color"].get(), oly.DEFAULT_COLOR),
            lyr_style=self.v["lyr_style"].get(),
            sfx_enabled=bool(self.v["sfx_enabled"].get()),
            sfx_banks=[osf.BANK_NAMES[0]] if self.v["sfx_bank0"].get() else [],
            sfx_gain=sfx_gain(self.v["sfx_gain"].get()),
            cw_enabled=bool(self.v["cw_enabled"].get()), cw_fixed=bool(self.v["cw_fixed"].get()),
            cw_items=([self.v["cw_choice"].get()] if self.v["cw_choice"].get() in ocw.NAMES
                      else list(ocw.NAMES)),
            cw_circle=viz_number(self.v["cw_circle"].get(), 15, 90, "Sóng từ clip: cỡ vòng tròn từ 15 đến 90 %."),
            cw_line=viz_number(self.v["cw_line"].get(), 20, 100, "Sóng từ clip: cỡ sóng ngang từ 20 đến 100 %."),
            cw_opacity=viz_number(self.v["cw_opacity"].get(), 5, 100, "Sóng từ clip: độ đậm từ 5 đến 100."),
            cam_style=self.v["cam_style"].get(), cam_enabled=bool(self.v["cam_enabled"].get()),
            cam_parts=[p for p, var in self.cam_part_vars.items() if var.get()],
            cam_label=self.v["cam_label"].get().strip(), cam_iso=self.v["cam_iso"].get().strip(),
            cam_f=self.v["cam_f"].get().strip(), cam_speed=self.v["cam_speed"].get().strip(),
            cam_awb=self.v["cam_awb"].get().strip(),
            cta_enabled=bool(self.v["cta_enabled"].get()),
            cta_buttons=[n for n, var in self.cta_btn_vars.items() if var.get()],
            cta_corner=self.v["cta_corner"].get(),
            cta_min=cta_minutes(self.v["cta_min"].get()), cta_max=cta_minutes(self.v["cta_max"].get()),
        )
        return cfg

    def load_settings(self):
        data = read_json(self.home / "settings.json", {})
        for i in range(4):
            if isinstance(data.get("folders"), list) and i < len(data["folders"]):
                self.v[f"folder{i}"].set(str(data["folders"][i] or ""))
            if isinstance(data.get("counts"), list) and i < len(data["counts"]):
                self.v[f"count{i}"].set(int(data["counts"][i] or 0))
        for key, var in self.v.items():
            if key in ("folder0", "folder1", "folder2", "folder3", "count0", "count1", "count2", "count3"):
                continue
            if key in data:
                try:
                    var.set(data[key])
                except (tk.TclError, ValueError):
                    pass
        self._set_hms(self.tmin, data.get("minimum", self.DEFAULTS["minimum"]))
        self._set_hms(self.tmax, data.get("maximum", self.DEFAULTS["maximum"]))
        self.refresh_available()

    def _set_hms(self, group, seconds):
        try:
            seconds = int(round(float(seconds)))
        except (TypeError, ValueError):
            return
        group[0].set(str(seconds // 3600))
        group[1].set(str(seconds % 3600 // 60))
        group[2].set(str(seconds % 60))

    def save_settings(self, cfg):
        data = read_json(self.home / "settings.json", {})
        data.update({k: v for k, v in cfg.items() if isinstance(v, (str, int, float, bool, list))})
        save_json(self.home / "settings.json", data)

    # --- chạy
    def begin(self):
        try:
            cfg = self.config_values()
        except ValueError as exc:
            messagebox.showerror("MusicMix Studio", str(exc))
            return
        self.save_settings(cfg)
        self.cancel_event = threading.Event()
        self.btn_start.configure(state="disabled")
        self.btn_cancel.configure(state="normal")
        self.var_progress.set(0.0)
        self.var_log.set("")
        self.render_clock = time.monotonic()
        self.var_clock.set("Đã chạy: 00:00:00  ·  Còn khoảng: --:--:--")
        renderer = Renderer(emit=lambda **kw: self.queue.put(("update", kw)), cancel=self.cancel_event)

        def work():
            try:
                renderer.render(cfg)
                self.queue.put(("done", None))
            except Cancelled:
                self.queue.put(("cancelled", None))
            except Exception as exc:  # noqa: BLE001 - báo cho người dùng
                self.queue.put(("error", str(exc)))

        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()

    def _tick_clock(self, progress):
        elapsed = max(0.0, time.monotonic() - (self.render_clock or time.monotonic()))
        if progress > 0.02 and elapsed > 2:
            remaining = elapsed / progress * (1 - progress)
            tail = f"Còn khoảng: {stamp(remaining)}"
        else:
            tail = "Còn khoảng: --:--:--"
        self.var_clock.set(f"Đã chạy: {stamp(elapsed)}  ·  {tail}")

    def cancel(self):
        self.cancel_event.set()
        self.var_status.set("Đang hủy…")

    def poll(self):
        try:
            while True:
                kind, payload = self.queue.get_nowait()
                if kind == "update":
                    if "status" in payload:
                        self.var_status.set(str(payload["status"]))
                    if "progress" in payload:
                        progress = max(0.0, min(1.0, float(payload["progress"])))
                        self.var_progress.set(progress)
                        self._tick_clock(progress)
                elif kind in ("done", "cancelled"):
                    self.btn_start.configure(state="normal")
                    self.btn_cancel.configure(state="disabled")
                    self.var_status.set("Xong." if kind == "done" else "Đã hủy.")
                    if kind == "done":
                        self.var_progress.set(1.0)
                elif kind == "update_ready":
                    self.var_status.set("Đang cài bản cập nhật…")
                    try:
                        subprocess.Popen([payload, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"])
                        self.after(1500, self.destroy)
                    except OSError as exc:
                        messagebox.showerror("MusicMix Studio", f"Không chạy được bộ cài: {exc}")
                elif kind == "error":
                    self.btn_start.configure(state="normal")
                    self.btn_cancel.configure(state="disabled")
                    self.var_status.set("Lỗi.")
                    messagebox.showerror("MusicMix Studio", payload)
        except queue.Empty:
            pass
        self.after(120, self.poll)

    def open_output(self):
        path = self.v["output"].get().strip()
        if path and Path(path).isdir():
            try:
                os.startfile(path)  # type: ignore[attr-defined]
            except (AttributeError, OSError):
                import webbrowser
                webbrowser.open("file://" + path)

    def check_update(self):
        def check():
            try:
                url = f"https://api.github.com/repos/{UPDATE_REPO}/releases/latest"
                with urllib.request.urlopen(urllib.request.Request(url), timeout=10) as r:
                    data = json.load(r)
                latest = str(data.get("tag_name", "")).lstrip("v")
                if version_tuple(latest) > version_tuple(VERSION):
                    assets = {a["name"]: a["browser_download_url"] for a in data.get("assets", [])}
                    self.after(0, lambda: self._offer_update(latest, assets.get(SETUP_NAME)))
            except Exception:
                pass
        threading.Thread(target=check, daemon=True).start()

    def _offer_update(self, latest, download_url):
        if not messagebox.askyesno(APP, f"Có bản mới {latest} (đang dùng {VERSION}). Cập nhật ngay?"):
            return
        if not download_url:
            messagebox.showinfo(APP, "Bản mới chưa có file cài.")
            return
        self.var_status.set("Đang tải bản cập nhật…")

        def work():
            try:
                target = Path(tempfile.gettempdir()) / SETUP_NAME
                urllib.request.urlretrieve(download_url, target)
                expected = None
                with urllib.request.urlopen(download_url + ".sha256", timeout=10) as r:
                    text = r.read().decode("utf-8", "replace")
                    expected = text.split()[0].strip() if text.split() else None
                import hashlib
                digest = hashlib.sha256(target.read_bytes()).hexdigest()
                if expected and digest.lower() != expected.lower():
                    self.queue.put(("error", "Bản cập nhật không khớp chuẩn SHA-256."))
                    return
                self.queue.put(("update_ready", str(target)))
            except Exception as exc:  # noqa: BLE001
                self.queue.put(("error", f"Không tải được bản cập nhật: {exc}"))
        threading.Thread(target=work, daemon=True).start()

    def close(self):
        if self.worker and self.worker.is_alive():
            if not messagebox.askyesno(APP, "Đang tạo video. Vẫn thoát?"):
                return
            self.cancel_event.set()
        self.destroy()

    def destroy(self):
        try:
            super().destroy()
        except Exception:
            pass


def _selftest_render(root):
    """Dựng media mẫu bằng FFmpeg đi kèm rồi render thử 6 giây với đủ lớp phủ."""
    import shutil as _shutil
    _shutil.rmtree(root, ignore_errors=True)
    ff = media_tool("ffmpeg")
    music = root / "music"
    video = root / "video"
    lyric = root / "lyric"
    for d in (music, video, lyric, root / "out"):
        d.mkdir(parents=True, exist_ok=True)
    r = Renderer()
    r.run([ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=8",
           "-c:a", "libmp3lame", "-b:a", "192k", str(music / "bai1.mp3")], timeout=120)
    r.run([ff, "-y", "-loglevel", "error", "-f", "lavfi",
           "-i", "testsrc2=size=640x360:rate=30:duration=8", "-c:v", "libx264",
           "-pix_fmt", "yuv420p", str(video / "clip.mp4")], timeout=120)
    (lyric / "bai1.lrc").write_text("[00:01.00]Dòng một\n[00:03.50]Dòng hai\n", encoding="utf-8")
    cfg = {
        "folders": [str(music), "", "", ""], "counts": [1, 0, 0, 0],
        "video": str(video), "output": str(root / "out"), "output_format": FORMAT_MP4,
        "mode": "1 tổ hợp", "loop_single_video": True, "trans_enabled": False,
        "trans_seconds": 0.8, "trans_style": "Mờ chồng", "playlists": 1, "start": 1, "name": "Playlist",
        "duration_mode": "time", "minimum": 6, "maximum": 6, "fade": 1,
        "quality": "720p30", "video_bitrate": "", "acceleration": "CPU",
        "fx_enabled": True, "fx_choice": oe.EFFECT_NAMES[0], "fx_pool": [oe.EFFECT_NAMES[0]],
        "fx_per_song": True, "fx_opacity": 100,
        "cw_enabled": True, "cw_items": [ocw.NAMES[2]], "cw_circle": 70, "cw_line": 60, "cw_opacity": 100,
        "cta_enabled": True, "cta_buttons": [ob.CTA_NAMES[0]], "cta_corner": ob.CTA_CORNERS[0],
        "cta_min": 0.05, "cta_max": 0.12, "sfx_enabled": True, "sfx_banks": [osf.BANK_NAMES[0]],
        "sfx_gain": -12, "cam_enabled": True, "cam_style": oc.CAM_STYLES[0],
        "cam_parts": list(oc.CAM_PARTS), "cam_label": "", "cam_iso": "400", "cam_f": "2.8",
        "cam_speed": "1/60", "cam_awb": "AWB",
        "lyr_enabled": True, "lyr_folder": str(lyric), "lyr_font": "Segoe UI", "lyr_font_file": "",
        "lyr_size": "Vừa", "lyr_custom": "", "lyr_pos": "Dưới", "lyr_x": 50, "lyr_y": 90,
        "lyr_color": "FFFFFF", "lyr_style": "Viền đen",
    }
    r.render(cfg)
    files = sorted((root / "out").glob("*.mp4"))
    return f"RENDER OK {files[0].stat().st_size} bytes" if files else "RENDER MISSING"


def _selftest():
    """Kiểm tra nhanh bản đóng gói: dựng giao diện + (tuỳ chọn) render thử, ghi kết quả ra file."""
    out = Path(os.environ.get("TEMP", ".")) / "mm_selftest.txt"
    import traceback
    lines = []
    try:
        app = App()
        app.update_idletasks()
        app.update()
        cfg = app.config_values()
        app.refresh_preview()
        app.update()
        app.destroy()
        lines.append(f"GUI OK {len(cfg)} fields {VERSION} font={app.font_family}")
    except Exception as exc:  # noqa: BLE001
        lines.append(f"GUI FAIL {type(exc).__name__}: {exc}")
    if "render" in sys.argv[2:]:
        try:
            root = Path(os.environ.get("TEMP", ".")) / "mm_selftest"
            lines.append(_selftest_render(root))
        except Exception as exc:  # noqa: BLE001
            lines.append(f"RENDER FAIL {type(exc).__name__}: {exc}")
            lines.append(traceback.format_exc()[-800:])
    key_file = HOME / "license.key"
    if key_file.exists():
        try:
            claims = verify(key_file.read_text(encoding="utf-8").strip())
            lines.append(f"LICENSE OK lifetime={claims.get('is_lifetime')} expires={claims.get('expires')}")
        except Exception as exc:  # noqa: BLE001
            lines.append(f"LICENSE FAIL {type(exc).__name__}: {exc}")
    else:
        lines.append("LICENSE MISSING " + str(key_file))
    out.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        _selftest()
        raise SystemExit(0)
    app = App()
    app.withdraw()
    claims = require_license(app, HOME)
    if claims:
        app.authorized = True
        app.license_monitor_enabled = True
        app.title(license_title(claims))
        app.deiconify()
        app.mainloop()
    else:
        app.destroy()
