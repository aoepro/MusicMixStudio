"""Lyric: đọc .lrc/.srt trong một thư mục chung (tên file = tên bài), đặt vào đúng chỗ
theo thứ tự nối nhạc, hiện cả câu hát (không karaoke).

Dựng bằng bộ lọc `ass` của FFmpeg (libass).
"""
import os
import re
import shutil
import sys
from pathlib import Path

SIZES = (("Nhỏ", 4.0), ("Vừa", 5.5), ("Lớn", 7.0), ("Rất lớn", 9.0))
SIZE_NAMES = tuple(s[0] for s in SIZES) + ("Tự nhập",)
DEFAULT_SIZE = "Vừa"
MIN_PCT = 2.0
MAX_PCT = 15.0
POSITIONS = ("Dưới", "Giữa", "Tự chọn")
CUSTOM = "Tự chọn"
DEFAULT_X = 50.0
DEFAULT_Y = 90.0
COLORS = (
    ("Trắng", "FFFFFF"), ("Vàng", "FFE14D"), ("Hồng", "FF8FC8"), ("Xanh lá", "7CFF9B"),
    ("Xanh dương", "6EC1FF"), ("Cam", "FFA24D"), ("Đỏ", "FF5A5A"), ("Tím", "C79BFF"),
)
DEFAULT_COLOR = "FFFFFF"
STYLES = (
    ("Viền đen", {"outline": 0.075, "shadow": 0.04, "box": False}),
    ("Bóng đổ", {"outline": 0.0, "shadow": 0.1, "box": False}),
    ("Nền hộp mờ", {"outline": 0.22, "shadow": 0.0, "box": True}),
)
STYLE_NAMES = tuple(s[0] for s in STYLES)
DEFAULT_STYLE = "Viền đen"
SAMPLE_TEXT = "Xin chào, lời bài hát 123"
MAX_LINE_SECONDS = 12.0
MIN_LINE_SECONDS = 1.2
FADE_MS = 300
PREVIEW_TEXT = "Xin chào, đây là lời bài hát hiện trên video"

_LRC_STAMPS = re.compile(r"^\s*((?:\[\d+:\d+(?:[.,]\d+)?\]\s*)+)")
_KARAOKE = re.compile(r"<\d+:\d+(?:[.,]\d+)?>")
_TAGS = re.compile(r"</?(?:i|b|u|font)\b[^>]*>", re.I)
_BRACES = re.compile(r"\{[^}]*\}")
_SPACES = re.compile(r"\s+")


def parse_xy(x, y):
    """Tọa độ tâm khối chữ, % khung hình (0-100). Không phải số / ngoài khoảng -> ValueError."""
    try:
        fx = float(str(x).replace(",", "."))
        fy = float(str(y).replace(",", "."))
    except ValueError:
        raise ValueError("Lyric: tọa độ X, Y phải là số từ 0 đến 100.")
    if not (0 <= fx <= 100 and 0 <= fy <= 100):
        raise ValueError("Lyric: tọa độ X, Y phải là số từ 0 đến 100.")
    return fx, fy


def preset_xy(position, size_pct):
    """Tọa độ tương đương của hai vị trí có sẵn (để chuyển sang Tự chọn mà chữ không nhảy chỗ)."""
    if position == POSITIONS[1]:
        return (50.0, 50.0)
    return (50.0, round(93 - size_pct / 2, 1))


def text_half_width(width, x_px):
    """Nửa bề rộng tối đa của khối chữ khi tâm ở x_px: không tràn mép, không rộng hơn 84% khung."""
    return max(width * 0.06, min(min(x_px, width - x_px) - width * 0.02, width * 0.42))


def size_percent(name, custom):
    for label, value in SIZES:
        if label == name:
            return value
    try:
        value = float(str(custom).replace(",", "."))
    except ValueError:
        raise ValueError(
            f"Lyric: cỡ chữ tự nhập phải là số từ {MIN_PCT:g} đến {MAX_PCT:g} (% chiều cao khung)."
        )
    if not (MIN_PCT <= value <= MAX_PCT):
        raise ValueError(
            f"Lyric: cỡ chữ tự nhập phải là số từ {MIN_PCT:g} đến {MAX_PCT:g} (% chiều cao khung)."
        )
    return value


def valid_color(text):
    text = str(text).strip().lstrip("#").upper()
    return text if re.fullmatch(r"[0-9A-F]{6}", text) else None


def style_spec(name):
    for label, spec in STYLES:
        if label == name:
            return spec
    return STYLES[0][1]


def _clean(text):
    text = _KARAOKE.sub("", text)
    text = _TAGS.sub("", text)
    text = _BRACES.sub("", text)
    text = _SPACES.sub(" ", text)
    return text.strip()


def parse_lrc(text):
    """Trả (bắt đầu, None, chữ). Dòng chỉ có mốc giờ (chữ rỗng) được giữ lại để kết thúc câu trước."""
    offset = 0.0
    m = re.search(r"^\s*\[offset:\s*([+-]?\d+)\s*\]", text, re.I | re.M)
    if m:
        offset = int(m.group(1)) / 1000.0
    rows = []
    for raw in text.splitlines():
        m = _LRC_STAMPS.match(raw)
        if not m:
            continue
        body = _clean(raw[m.end():])
        for mm, ss in re.findall(r"\[(\d+):(\d+(?:[.,]\d+)?)\]", m.group(1)):
            rows.append((max(0.0, int(mm) * 60 + float(ss.replace(",", ".")) - offset), None, body))
    rows.sort(key=lambda r: r[0])
    return rows


def _srt_time(text):
    h, m, s = text.strip().split(":")
    return int(h) * 3600 + int(m) * 60 + float(s.replace(",", "."))


def parse_srt(text):
    rows = []
    blocks = re.split(r"\n\s*\n", text.replace("\r\n", "\n"))
    for block in blocks:
        lines = [ln.strip() for ln in block.strip().split("\n") if ln.strip()]
        if not lines:
            continue
        m = None
        time_index = None
        for i, line in enumerate(lines):
            m = re.match(r"(\d+:\d+:\d+[,.]\d+)\s*-->\s*(\d+:\d+:\d+[,.]\d+)", line)
            if m:
                time_index = i
                break
        if not m:
            continue
        body = _clean(" ".join(lines[time_index + 1:]))
        if not body:
            continue
        rows.append((_srt_time(m.group(1)), _srt_time(m.group(2)), body))
    rows.sort(key=lambda r: r[0])
    return rows


def find_lyric_files(folder, stem):
    """Các file lyric trùng tên bài (không phân biệt hoa thường), thứ tự thử: .lrc rồi .srt."""
    found = []
    folder = Path(folder)
    if folder.is_dir():
        wanted = {stem.casefold() + ext: ext for ext in (".lrc", ".srt")}
        for p in folder.iterdir():
            if p.is_file() and p.name.casefold() in wanted:
                found.append(p)
    found.sort(key=lambda p: 0 if p.suffix.lower() == ".lrc" else 1)
    return found


def read_lines(path):
    """Trả danh sách (bắt đầu, kết thúc hoặc None, chữ) theo giây trong bài."""
    path = Path(path)
    data = path.read_bytes()
    text = None
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            text = data.decode("utf-16")
        except UnicodeError:
            text = None
    if text is None:
        for enc in ("utf-8-sig", "cp1252", "cp1258"):
            try:
                text = data.decode(enc)
                break
            except UnicodeError:
                continue
        else:
            text = data.decode("utf-8", errors="replace")
    if path.suffix.lower() == ".srt":
        return parse_srt(text)
    return parse_lrc(text)


def fit_lines(rows, song_length):
    """Mốc kết thúc từng dòng: tới lúc dòng kế bắt đầu nhưng không quá MAX_LINE_SECONDS,
    trong phạm vi bài, không đè dòng sau."""
    out = []
    for i, (start, end, text) in enumerate(rows):
        if not text:
            continue
        nxt = max(start, rows[i + 1][0]) if i + 1 < len(rows) else song_length
        stop = end if (end is not None and end > start) else nxt
        stop = min(stop, nxt, start + MAX_LINE_SECONDS, song_length)
        if stop - start < MIN_LINE_SECONDS:
            stop = min(start + MIN_LINE_SECONDS, nxt, song_length)
        if stop - start <= 0.1:
            continue
        if not start < song_length:
            continue
        out.append((start, stop, text))
    return out


def build_events(songs, folder, target):
    """songs: [(đường dẫn, bắt đầu trong video, thời lượng đã dùng, bị cắt)].

    Trả (events, thiếu, rỗng): events=[(bắt đầu, kết thúc, chữ)] theo giờ video;
    thiếu = bài không có file lyric đọc được; rỗng = bài có lyric nhưng không dòng nào
    nằm trong phạm vi video.
    """
    events, missing, empty = [], [], []
    for path, offset, length, _cut in songs:
        stem = Path(path).stem
        rows = []
        for found in find_lyric_files(folder, stem):
            try:
                rows = read_lines(found)
            except OSError:
                rows = []
            if any(r[2] for r in rows):
                break
            rows = []
        if not rows:
            missing.append(stem)
            continue
        count = 0
        for start, stop, text in fit_lines(rows, length):
            a, b = offset + start, min(offset + stop, offset + length, target)
            if b - a <= 0.1 or not a < target:
                continue
            events.append((a, b, text))
            count += 1
        if not count:
            empty.append(stem)
    return events, missing, empty


def _ass_time(seconds):
    cs = int(round(seconds * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02}:{cs // 100 % 60:02}.{cs % 100:02}"


def build_ass(events, width, height, font, size_pct, position, color_hex, style_name, x_pct, y_pct):
    """File ASS: PlayRes = khung hình thật, cỡ chữ theo % chiều cao, tự xuống dòng."""
    spec = style_spec(style_name)
    color_hex = valid_color(color_hex) or DEFAULT_COLOR
    px = max(8, round(height * size_pct / 100))
    outline = max(1, round(px * spec["outline"], 1)) if spec["outline"] > 0 else 0
    shadow = round(px * spec["shadow"], 1)
    primary = f"&H00{color_hex[4:6]}{color_hex[2:4]}{color_hex[0:2]}"
    if spec["box"]:
        border_style, outline_colour, back_colour = 3, "&H78000000", "&H78000000"
    else:
        border_style, outline_colour, back_colour = 1, "&H00000000", "&H8C000000"
    custom = position == CUSTOM
    align = 2 if position == POSITIONS[0] else 5
    margin_v = round(height * 0.07) if align == 2 else 0
    margin_h = round(width * 0.08)
    font = font.replace(",", " ")
    if custom:
        x_px = round(width * x_pct / 100)
        y_px = round(height * y_pct / 100)
        half = text_half_width(width, x_px)
        margin_l = max(0, round(x_px - half))
        margin_r = max(0, round(width - x_px - half))
        place = f"{chr(92)}an5{chr(92)}pos({x_px},{y_px})"
    else:
        margin_l = margin_r = 0
        place = ""
    head = "".join([
        "[Script Info]\nScriptType: v4.00+\nWrapStyle: 0\nScaledBorderAndShadow: yes\nPlayResX: ", str(width),
        "\nPlayResY: ", str(height),
        "\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
        "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\nStyle: Lyric,",
        str(font), ",", str(px), ",", primary, ",", primary, ",", outline_colour, ",", back_colour,
        ",0,0,0,0,100,100,0,0,", str(border_style), ",", str(outline), ",", str(shadow), ",", str(align),
        ",", str(margin_h), ",", str(margin_h), ",", str(margin_v),
        ",1\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n",
    ])
    body = "".join(
        f"Dialogue: 0,{_ass_time(a)},{_ass_time(b)},Lyric,,{margin_l},{margin_r},0,,{{{place}"
        f"{chr(92)}fad({FADE_MS},{FADE_MS})}}{text.replace(chr(92), '/')}\n"
        for a, b, text in events
    )
    return head + body


def font_family_of_file(path):
    from PIL import ImageFont
    try:
        return ImageFont.truetype(str(path), 20).getname()[0]
    except (OSError, ValueError):
        raise ValueError("Lyric: không đọc được file font đã chọn.")


def _font_registry():
    """[(tên mục, đường dẫn file)] của các font đã cài (HKLM và HKCU)."""
    entries = []
    try:
        import winreg
    except ImportError:
        return entries
    windir = os.environ.get("WINDIR", "C:/Windows")
    fonts_dir = Path(windir) / "Fonts"
    key_path = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(root, key_path) as key:
                i = 0
                while True:
                    try:
                        name, value, _type = winreg.EnumValue(key, i)
                    except OSError:
                        break
                    i += 1
                    p = Path(str(value))
                    if not p.is_absolute():
                        p = fonts_dir / p
                    if p.is_file():
                        entries.append((name, str(p)))
        except OSError:
            continue
    return entries


_STYLE_WORDS = re.compile(r"\b(Bold|Italic)\b", re.I)
_NOT_PLAIN = re.compile(r"(Bold|Italic)", re.I)


def installed_font_files(family):
    """File của một họ font đã cài. Mục gộp kiểu 'Cambria & Cambria Math' được tách theo ' & '."""
    want = family.casefold()
    out = []
    for name, path in _font_registry():
        label = re.sub(r"\s*\((TrueType|OpenType)\)\s*$", "", name)
        label = re.sub(r"\s+(Bold Italic|Bold|Italic|Regular)$", "", label, flags=re.I)
        for part in re.split(r"\s+&\s+", label):
            if part.strip().casefold() == want:
                out.append(path)
                break
    return out


def regular_font_file(family):
    """File kiểu thường của họ font (dùng vẽ chữ mẫu); không có thì lấy file đầu tiên."""
    files = installed_font_files(family)
    for path in files:
        if not _NOT_PLAIN.search(Path(path).stem):
            return path
    return files[0] if files else None


def prepare_fonts(font_choice, font_file, temp_dir):
    """Chép font cần dùng vào một thư mục riêng để libass tìm đúng.
    Trả (tên họ font cho ASS, thư mục font)."""
    fonts_dir = Path(temp_dir) / "fonts"
    fonts_dir.mkdir(parents=True, exist_ok=True)
    if font_file:
        src = Path(font_file)
        if not src.is_file():
            raise ValueError("Lyric: không tìm thấy file font đã chọn.")
        family = font_family_of_file(src)
        shutil.copy2(src, fonts_dir / src.name)
        return family, fonts_dir
    files = installed_font_files(font_choice)
    if not files:
        raise ValueError(
            f'Lyric: không tìm thấy file của font "{font_choice}" trên máy. '
            "Hãy chọn font khác hoặc chọn file .ttf."
        )
    for path in files:
        src = Path(path)
        if src.is_file():
            shutil.copy2(src, fonts_dir / src.name)
    return font_choice, fonts_dir


def filter_path(path):
    """Đường dẫn trong bộ lọc FFmpeg trên Windows: \\ -> /, : -> \\:, bọc nháy đơn."""
    text = str(path).replace("\\", "/").replace(":", "\\:")
    return "'" + text.replace("'", "'\\\\\\''") + "'"


def ass_filter(ass_path, fonts_dir):
    return f"ass=filename={filter_path(ass_path)}:fontsdir={filter_path(fonts_dir)}"


_FALLBACK_FONT_FILES = (
    r"C:\Windows\Fonts\segoeui.ttf",
    r"C:\Windows\Fonts\arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
)


def _pil_font(font_path, size):
    """Font PIL cho khung xem trước; luôn nhắm tới font có dấu tiếng Việt."""
    from PIL import ImageFont
    for cand in ([font_path] if font_path else []) + list(_FALLBACK_FONT_FILES):
        try:
            return ImageFont.truetype(str(cand), size)
        except (OSError, TypeError, ValueError):
            continue
    return ImageFont.load_default()


def preview_image(font_path, color_hex, style_name, text, size, width, height):
    """Ảnh chữ mẫu cho giao diện (PIL, RGB). Chỉ gần giống libass."""
    from PIL import Image, ImageDraw
    spec = style_spec(style_name)
    color_hex = valid_color(color_hex) or DEFAULT_COLOR
    rgb = tuple(int(color_hex[i:i + 2], 16) for i in (0, 2, 4))
    img = Image.new("RGB", (width, height), (52, 70, 108))
    draw = ImageDraw.Draw(img)
    font = _pil_font(font_path, size)
    try:
        bbox = draw.textbbox((0, 0), text, font=font)
    except Exception:
        bbox = (0, 0, width, height)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x = max(4, (width - tw) // 2)
    y = max(4, (height - th) // 2)
    if spec["box"]:
        draw.rectangle((x - 6, y - 4, x + tw + 6, y + th + 4), fill=(0, 0, 0, 135))
    if spec["shadow"] > 0:
        draw.text((x + max(1, round(size * spec["shadow"])), y + max(1, round(size * spec["shadow"]))),
                  text, font=font, fill=(0, 0, 0, 140))
    if spec["outline"] > 0:
        draw.text((x, y), text, font=font, fill=rgb + (255,),
                  stroke_width=max(1, round(size * spec["outline"])), stroke_fill=(0, 0, 0, 255))
    else:
        draw.text((x, y), text, font=font, fill=rgb + (255,))
    return img


def preview_layer(width, height, font_path, color_hex, style_name, size_pct, position, x_pct, y_pct, text):
    """Lớp chữ trong suốt (RGBA) cỡ khung xem trước, đặt chữ giống file ASS của video."""
    from PIL import Image, ImageDraw
    spec = style_spec(style_name)
    color_hex = valid_color(color_hex) or DEFAULT_COLOR
    rgb = tuple(int(color_hex[i:i + 2], 16) for i in (0, 2, 4))
    px = max(8, round(height * size_pct / 100))
    font = _pil_font(font_path, px)
    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    if position == CUSTOM:
        cx, cy = round(width * x_pct / 100), round(height * y_pct / 100)
    else:
        cx = width // 2
        cy = height // 2 if position == POSITIONS[1] else round(height * 0.93 - px / 2)
    half = text_half_width(width, cx)
    lines = []
    for part in text.split():
        trial = (lines[-1] + " " + part).strip() if lines else part
        if lines and draw.textlength(trial, font=font) <= half * 2:
            lines[-1] = trial
        else:
            lines.append(part)
    lines = lines or [""]
    try:
        metrics = font.getmetrics()
        line_h = sum(metrics)
    except Exception:
        line_h = px
    top = cy - line_h * len(lines) / 2
    for i, line in enumerate(lines):
        tw = draw.textlength(line, font=font)
        x = max(0, min(width - tw, cx - tw / 2))
        y = top + i * line_h
        if spec["box"]:
            draw.rectangle((x - 6, y - 2, x + tw + 6, y + line_h + 2), fill=(0, 0, 0, 135))
        if spec["shadow"] > 0:
            draw.text((x + max(1, round(px * spec["shadow"])), y + max(1, round(px * spec["shadow"]))),
                      line, font=font, fill=(0, 0, 0, 140))
        if spec["outline"] > 0:
            draw.text((x, y), line, font=font, fill=rgb + (255,),
                      stroke_width=max(1, round(px * spec["outline"])), stroke_fill=(0, 0, 0, 255))
        else:
            draw.text((x, y), line, font=font, fill=rgb + (255,))
    return layer
