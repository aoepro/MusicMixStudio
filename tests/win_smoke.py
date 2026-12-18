import sys; sys.path.insert(0, '/home/deploy/musicmix_ref')
from win import run, up

script = r'''
import sys, os
sys.path.insert(0, r'C:\Build_MusicMix')
os.environ['LOCALAPPDATA'] = r'C:\MMTestData'
import musicmix as mm

base = r'C:\MMTestData'
ff = r'C:\MMTest\tools\ffmpeg.exe'
mm.media_tool = lambda name: (r'C:\MMTest\tools' + '\\' + name + '.exe')

media = mm.Renderer()
for cmd in (
    [ff, '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', 'sine=frequency=440:duration=20',
     '-c:a', 'libmp3lame', '-b:a', '192k', base + r'\music\bài một.mp3'],
    [ff, '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=1280x720:rate=30:duration=15',
     '-c:v', 'libx264', '-pix_fmt', 'yuv420p', base + r'\video\clip 1.mp4'],
):
    os.makedirs(os.path.dirname(cmd[-1]), exist_ok=True)
    media.run(cmd, timeout=120)

os.makedirs(base + r'\lyric', exist_ok=True)
open(base + r'\lyric\bài một.lrc', 'w', encoding='utf-8').write(
    '[00:01.00]Dòng một tiếng Việt\n[00:04.50]Dòng hai\n[00:08.00]Dòng ba\n')

cfg = {
    'folders': [base + r'\music', '', '', ''], 'counts': [1, 0, 0, 0],
    'video': base + r'\video', 'output': base + r'\out', 'output_format': mm.FORMAT_MP4,
    'mode': '1 tổ hợp', 'loop_single_video': True, 'trans_enabled': False,
    'trans_seconds': 0.8, 'trans_style': 'Mờ chồng', 'playlists': 1, 'start': 1, 'name': '',
    'duration_mode': 'time', 'minimum': 10, 'maximum': 10, 'fade': 2,
    'quality': '1080p30', 'video_bitrate': '', 'acceleration': 'CPU',
    'fx_enabled': True, 'fx_choice': 'Ngẫu nhiên', 'fx_pool': ['Bokeh ấm'], 'fx_per_song': True,
    'fx_opacity': 100, 'cw_enabled': True, 'cw_items': ['Vòng xanh dương mảnh'],
    'cw_circle': 70, 'cw_line': 60, 'cw_opacity': 100,
    'cta_enabled': True, 'cta_buttons': ['Bộ nút 1 (giữa dưới)'], 'cta_corner': 'Giữa dưới',
    'cta_min': 0.05, 'cta_max': 0.12,
    'cam_enabled': True, 'cam_style': 'Tự vẽ (chỉnh được từng phần)',
    'cam_parts': ['Khung bo góc', 'Chấm REC', 'Đồng hồ', 'Nhãn chất lượng', 'Pin', 'ISO / F', 'MENU'],
    'cam_label': '', 'cam_iso': '400', 'cam_f': '2.8', 'cam_speed': '1/60', 'cam_awb': 'AWB',
    'sfx_enabled': True, 'sfx_banks': ['Lửa cháy'], 'sfx_gain': -12,
    'lyr_enabled': True, 'lyr_folder': base + r'\lyric', 'lyr_font': 'Segoe UI',
    'lyr_font_file': '', 'lyr_size': 'Vừa', 'lyr_custom': '', 'lyr_pos': 'Dưới',
    'lyr_x': 50, 'lyr_y': 90, 'lyr_color': 'FFFFFF', 'lyr_style': 'Viền đen',
}
steps = []
r = mm.Renderer(emit=lambda **kw: steps.append(kw.get('status', '')))
try:
    ok = r.render(cfg)
    print('RENDER', ok)
    out = base + r'\out\01.mp4'
    print('EXISTS', os.path.exists(out), os.path.getsize(out) if os.path.exists(out) else 0)
except Exception as exc:
    print('RENDER FAILED:', type(exc).__name__, exc)
print('LAST STATUS:', steps[-1] if steps else '')
'''

open('/tmp/win_smoke.py', 'w', encoding='utf-8').write(script)
print('uploaded', up('/tmp/win_smoke.py', r'C:\Build_MusicMix\win_smoke.py'))
out, err = run(r'''
Set-Location C:\Build_MusicMix
C:\Python311\python.exe C:\Build_MusicMix\win_smoke.py 2>&1
''', timeout=900)
print(out[-3000:]); print('ERR', err[:800])
