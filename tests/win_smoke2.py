import sys; sys.path.insert(0, '/home/deploy/musicmix_ref')
from win import up, run

script = r'''
import sys, os, subprocess, time
os.environ['LOCALAPPDATA'] = r'C:\MMTestData2'
sys.path.insert(0, r'C:\Build_MusicMix')
import musicmix as mm

base = r'C:\MMTestData2'
ff = r'C:\MMTest\tools\ffmpeg.exe'
fp = r'C:\MMTest\tools\ffprobe.exe'
mm.media_tool = lambda name: (r'C:\MMTest\tools\\' + name + '.exe')
for d in ('music', 'video', 'out'):
    os.makedirs(base + '\\' + d, exist_ok=True)

def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print('CMD FAIL', r.stderr[-400:])
    return r.returncode

run([ff, '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', 'sine=frequency=330:duration=40',
     '-c:a', 'libmp3lame', '-b:a', '192k', base + r'\music\nhac1.mp3'])
run([ff, '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', 'sine=frequency=550:duration=40',
     '-c:a', 'libmp3lame', '-b:a', '192k', base + r'\music\nhac2.mp3'])
run([ff, '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=1920x1080:rate=30:duration=12',
     '-c:v', 'libx264', '-pix_fmt', 'yuv420p', base + r'\video\clip A.mp4'])
run([ff, '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', 'smptehdbars=size=1920x1080:rate=30:duration=9',
     '-c:v', 'libx264', '-pix_fmt', 'yuv420p', base + r'\video\clip B.mp4'])

cfg = {
    'folders': [base + r'\music', '', '', ''], 'counts': [2, 0, 0, 0],
    'video': base + r'\video', 'output': base + r'\out', 'output_format': mm.FORMAT_MP4,
    'mode': '1 tổ hợp', 'loop_single_video': False, 'trans_enabled': True,
    'trans_seconds': 0.8, 'trans_style': 'Kết hợp (ngẫu nhiên)', 'playlists': 1,
    'start': 1, 'name': 'gpu test', 'duration_mode': 'time', 'minimum': 30, 'maximum': 30,
    'fade': 2, 'quality': '1080p30', 'video_bitrate': '', 'acceleration': 'CPU + GPU',
    'fx_enabled': True, 'fx_choice': mm.oe.EFFECT_NAMES[0], 'fx_pool': [mm.oe.EFFECT_NAMES[0]],
    'fx_per_song': False, 'fx_opacity': 100,
    'cw_enabled': True, 'cw_items': [mm.ocw.NAMES[4]], 'cw_circle': 70, 'cw_line': 60, 'cw_opacity': 100,
    'cta_enabled': True, 'cta_buttons': [mm.ob.CTA_NAMES[1]], 'cta_corner': 'Giữa dưới',
    'cta_min': 0.1, 'cta_max': 0.2, 'sfx_enabled': True, 'sfx_banks': [mm.osf.BANK_NAMES[0]],
    'sfx_gain': -12, 'cam_enabled': True, 'cam_style': mm.oc.CAM_STYLES[2],
    'cam_parts': list(mm.oc.CAM_PARTS), 'cam_label': '', 'cam_iso': '400', 'cam_f': '2.8',
    'cam_speed': '1/60', 'cam_awb': 'AWB', 'lyr_enabled': False, 'lyr_folder': '',
    'lyr_font': 'Segoe UI', 'lyr_font_file': '', 'lyr_size': 'Vừa', 'lyr_custom': '',
    'lyr_pos': 'Dưới', 'lyr_x': 50, 'lyr_y': 90, 'lyr_color': 'FFFFFF', 'lyr_style': 'Viền đen',
}
r = mm.Renderer()
print('gpu available:', r.gpu_available())
t = time.time()
try:
    print('RENDER', r.render(cfg), 'in', round(time.time() - t, 1), 's')
except Exception as exc:
    print('RENDER FAILED:', type(exc).__name__, str(exc)[:600])
out = base + r'\out\01 - gpu test.mp4'
print('exists', os.path.exists(out), os.path.getsize(out) if os.path.exists(out) else 0)
if os.path.exists(out):
    pr = subprocess.run([fp, '-v', 'error', '-show_entries',
                         'stream=codec_name,profile,level,width,height,r_frame_rate,pix_fmt,bit_rate:format=duration,size',
                         '-of', 'compact', out], capture_output=True, text=True)
    print(pr.stdout)
    kf = subprocess.run([fp, '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                         'frame=pict_type', '-of', 'csv=p=0', out], capture_output=True, text=True)
    types = kf.stdout.split()
    print('frames', len(types), 'keyframes', types.count('I'))
'''
open('/tmp/win_smoke2.py', 'w', encoding='utf-8').write(script)
print('uploaded', up('/tmp/win_smoke2.py', r'C:\Build_MusicMix\win_smoke2.py'))
out, err = run(r'''
Remove-Item -Recurse -Force C:\MMTestData2 -ErrorAction SilentlyContinue
C:\Python311Tk\python.exe C:\Build_MusicMix\win_smoke2.py 2>&1
''', timeout=900)
print(out[-2500:]); print('ERR', err[:600])
