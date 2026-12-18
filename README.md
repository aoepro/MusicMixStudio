# MusicMix Studio (bản viết lại)

Trộn nhạc + kho video nền thành video YouTube MP4 (hoặc MP3 320k) trên Windows.
Viết lại từ đầu bằng Python + Tkinter + FFmpeg, dựa trên spec đo từ bản 1.4.3.

## Cấu trúc
- `musicmix.py` — Renderer (dựng filter_complex 1 lượt) + App (Tkinter 3 tab).
- `overlay_blocks.py` — khối Nút Kêu Gọi (4 bộ nút clip trong suốt).
- `overlay_effects.py` — 18 hiệu ứng nhạc (CC0 DAEDAL), blend screen.
- `overlay_clipwave.py` — 6 kiểu sóng nhạc từ clip.
- `overlay_camera.py` — khung Máy Quay Live (tự vẽ bằng Pillow + 8 kiểu clip).
- `overlay_lyrics.py` — lyric .lrc/.srt → ASS (libass), xem trước 16:9.
- `overlay_sfx.py` — sound effect (lửa cháy) + trộn nhạc.
- `overlay_transitions.py` — chuyển cảnh xfade giữa các clip.
- `licensing.py` — key offline (CODE_HASH) + key online qua Supabase (RPC `validate_musicmix_license`).
- `ui_icons.py` — icon 24x24.
- `assets/` — clip nền cho các lớp phủ.
- `tools/` — FFmpeg/FFprobe (bản BtbN, có libass/zscale/NVENC).

## Chạy thử
```
uv run --python 3.12 --with pillow python musicmix.py
```

## Kiểm chứng
- `tests/difftest.py` — so hàm/hằng số của các module phụ với bytecode gốc (đều SAME).
- `tests/smoke_render.py` — render 1080p thật: nền loop, chuyển cảnh, hiệu ứng, sóng,
  nút, camera tự vẽ, lyric, sfx; và MP3 320k.

## Build Windows
Trên Win111 (`103.182.17.111`, Python 3.11 + PyInstaller 6.22.3 + Inno Setup 6.7.4):
```
C:\Build_MusicMix> build.bat
```
→ `dist\MusicMix-Studio-Setup.exe` + `.sha256`.
