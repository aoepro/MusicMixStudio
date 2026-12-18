# MusicMix Studio 1.4.4 (bản viết lại)

- Viết lại từ đầu: Python 3.11 + Tkinter + FFmpeg (PyInstaller onedir + Inno Setup).
- Giống bản gốc ở tên file đầu ra: chế độ Loop 1 video → tên file video gốc;
  ghép nhiều clip → `<STT> - <tên>` (STT không đệm 0).
- Đủ tính năng 1.4.3: nguồn nhạc 4 nhóm, kho video nền, Loop 1 video, chuyển cảnh xfade 10 kiểu,
  hiệu ứng nhạc (18), sóng nhạc từ clip (6), khung Máy Quay Live (tự vẽ + 8 kiểu clip),
  Nút Kêu Gọi (4 bộ), Lyric .lrc/.srt (ASS, xem trước 16:9, kéo vị trí), sound effect, MP3 320k,
  chất lượng 720p/1080p/1440p/4K30, NVENC hoặc CPU, CBR, GOP 15.
- Bản quyền: key offline CODE_HASH hoặc key online qua Supabase (project render-music-pro).
- Tự kiểm: `MusicMix Studio.exe --selftest render`.
