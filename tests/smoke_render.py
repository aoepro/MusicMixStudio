"""Chạy thử Renderer của bản viết lại (không GUI)."""
import sys, json
sys.path.insert(0, '/home/deploy/projects/MusicMixStudio')
import musicmix as mm

cfg = {
    "folders": ["/tmp/mmtest/music", "", "", ""], "counts": [2, 0, 0, 0],
    "unlimited_duration": False,
    "video": "/tmp/mmtest/video", "output": "/tmp/mmtest/out",
    "output_format": mm.FORMAT_MP4, "mode": "1 tổ hợp",
    "loop_single_video": True, "trans_enabled": False,
    "trans_seconds": 0.8, "trans_style": "Mờ chồng",
    "playlists": 1, "start": 1, "name": "",
    "duration_mode": "time", "minimum": 12, "maximum": 12, "fade": 2,
    "quality": "1080p30", "video_bitrate": "", "acceleration": "CPU",
    "fx_enabled": False, "fx_choice": "Ngẫu nhiên", "fx_pool": [], "fx_per_song": True, "fx_opacity": 100,
    "lyr_enabled": False, "lyr_folder": "", "lyr_font": "Segoe UI", "lyr_font_file": "",
    "lyr_size": "Vừa", "lyr_custom": "", "lyr_pos": "Dưới", "lyr_x": 50, "lyr_y": 90,
    "lyr_color": "FFFFFF", "lyr_style": "Viền đen",
    "sfx_enabled": False, "sfx_banks": [], "sfx_gain": -12,
    "cw_enabled": False, "cw_items": [], "cw_circle": 70, "cw_line": 60, "cw_opacity": 100,
    "cam_style": "Tự vẽ (chỉnh được từng phần)", "cam_enabled": False, "cam_parts": [],
    "cam_label": "", "cam_iso": "400", "cam_f": "2.8", "cam_speed": "1/60", "cam_awb": "AWB",
    "cta_enabled": False, "cta_buttons": [], "cta_corner": "Giữa dưới", "cta_min": 5, "cta_max": 10,
}

def emit(**kw):
    if "status" in kw:
        print("  STATUS:", kw["status"], f'{kw.get("progress", 0):.2f}')

r = mm.Renderer(emit=emit)
if len(sys.argv) > 1:
    for kv in sys.argv[1:]:
        k, v = kv.split("=", 1)
        try:
            cfg[k] = json.loads(v)
        except ValueError:
            cfg[k] = v
print(r.render(cfg))
