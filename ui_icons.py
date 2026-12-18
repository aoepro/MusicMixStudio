"""Icon giao diện nhỏ (24x24), vẽ bằng Pillow rồi đưa vào Tk dạng PNG."""
import base64
import io

import tkinter as tk
from PIL import Image, ImageDraw

NAMES = ("source", "playlist", "time", "effect", "export", "video")
SIZE = 24
SS = 8  # vẽ lớn gấp SS lần rồi thu nhỏ để khử răng cưa


def _draw(name, color, size):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    k = size / 24.0
    w = max(1, int(round(2 * k)))

    def box(x0, y0, x1, y1):
        return (x0 * k, y0 * k, x1 * k, y1 * k)

    if name == "source":  # thư mục
        d.polygon([(3 * k, 5 * k), (10 * k, 5 * k), (12 * k, 8 * k), (21 * k, 8 * k),
                   (21 * k, 19 * k), (3 * k, 19 * k)], outline=color, width=w)
    elif name == "playlist":  # danh sách
        for y in (6, 12, 18):
            d.ellipse(box(3, y - 1.5, 6, y + 1.5), fill=color)
            d.line([(9 * k, y * k), (21 * k, y * k)], fill=color, width=w)
    elif name == "time":  # đồng hồ
        d.ellipse(box(3, 3, 21, 21), outline=color, width=w)
        d.line([(12 * k, 7 * k), (12 * k, 12 * k)], fill=color, width=w)
        d.line([(12 * k, 12 * k), (16 * k, 14 * k)], fill=color, width=w)
    elif name == "effect":  # lấp lánh
        d.polygon([(10 * k, 3 * k), (12.5 * k, 9.5 * k), (19 * k, 12 * k), (12.5 * k, 14.5 * k),
                   (10 * k, 21 * k), (7.5 * k, 14.5 * k), (1 * k, 12 * k), (7.5 * k, 9.5 * k)],
                  fill=color)
        d.polygon([(19 * k, 2 * k), (20 * k, 5 * k), (23 * k, 6 * k), (20 * k, 7 * k),
                   (19 * k, 10 * k), (18 * k, 7 * k), (15 * k, 6 * k), (18 * k, 5 * k)], fill=color)
    elif name == "export":  # mũi tên ra khỏi khung
        d.line([(4 * k, 12 * k), (16 * k, 12 * k)], fill=color, width=w)
        d.polygon([(13 * k, 7 * k), (21 * k, 12 * k), (13 * k, 17 * k)], fill=color)
        d.line([(4 * k, 4 * k), (8 * k, 4 * k)], fill=color, width=w)
        d.line([(4 * k, 4 * k), (4 * k, 20 * k)], fill=color, width=w)
        d.line([(4 * k, 20 * k), (8 * k, 20 * k)], fill=color, width=w)
    else:  # video
        d.rectangle(box(3, 5, 21, 19), outline=color, width=w)
        d.polygon([(10 * k, 8 * k), (16 * k, 12 * k), (10 * k, 16 * k)], fill=color)
    return img


def create_icons(master, color):
    """{tên: tk.PhotoImage} cho các icon giao diện."""
    result = {}
    for name in NAMES:
        img = _draw(name, color, SIZE * SS).resize((SIZE, SIZE), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        data = base64.b64encode(buf.getvalue()).decode("ascii")
        result[name] = tk.PhotoImage(master=master, data=data)
    return result
