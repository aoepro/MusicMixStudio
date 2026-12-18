import sys, json, subprocess
sys.path.insert(0, '/home/deploy/projects/MusicMixStudio')
import musicmix as mm

class Dump(mm.Renderer):
    def ffmpeg_progress(self, args, total_seconds, label, base_progress):
        open('/tmp/mmtest/cmd.json', 'w').write(json.dumps([self.ffmpeg_exe] + args, ensure_ascii=False, indent=1))
        out = subprocess.run([self.ffmpeg_exe, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                              "-progress", "pipe:1"] + args, capture_output=True, text=True)
        print("RC", out.returncode)
        print("STDERR", out.stderr[-3000:])
        raise SystemExit(0)

cfg = {
    "folders": ["/tmp/mmtest/music", "", "", ""], "counts": [2, 0, 0, 0],
    "unlimited_duration": False, "video": "/tmp/mmtest/video", "output": "/tmp/mmtest/out2",
    "output_format": mm.FORMAT_MP4, "mode": "1 tổ hợp", "loop_single_video": True,
    "trans_enabled": False, "trans_seconds": 0.8, "trans_style": "Mờ chồng",
    "playlists": 1, "start": 5, "name": "", "duration_mode": "time",
    "minimum": 12, "maximum": 12, "fade": 2, "quality": "1080p30",
    "video_bitrate": "", "acceleration": "CPU",
    "fx_enabled": True, "fx_choice": "Ngẫu nhiên", "fx_pool": ["Bokeh ấm", "Ánh hoàng hôn"],
    "fx_per_song": True, "fx_opacity": 100,
    "lyr_enabled": True, "lyr_folder": "/tmp/mmtest/lyric",
    "lyr_font": "Segoe UI", "lyr_font_file": "/usr/share/fonts/truetype/freefont/FreeSerif.ttf",
    "lyr_size": "Vừa", "lyr_custom": "", "lyr_pos": "Dưới", "lyr_x": 50, "lyr_y": 90,
    "lyr_color": "FFFFFF", "lyr_style": "Viền đen",
    "sfx_enabled": True, "sfx_banks": ["Lửa cháy"], "sfx_gain": -12,
    "cw_enabled": True, "cw_items": ["Vòng xanh dương mảnh", "Cột trắng (equalizer)"],
    "cw_circle": 70, "cw_line": 60, "cw_opacity": 100,
    "cam_style": "Tự vẽ (chỉnh được từng phần)", "cam_enabled": True,
    "cam_parts": ["Khung bo góc", "Chấm REC", "Đồng hồ", "Nhãn chất lượng", "Pin", "ISO / F", "MENU"],
    "cam_label": "", "cam_iso": "400", "cam_f": "2.8", "cam_speed": "1/60", "cam_awb": "AWB",
    "cta_enabled": True, "cta_buttons": ["Bộ nút 1 (giữa dưới)"], "cta_corner": "Giữa dưới",
    "cta_min": 5, "cta_max": 10,
}
r = Dump(emit=lambda **kw: None)
r.render(cfg)
