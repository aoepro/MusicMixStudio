import sys; sys.path.insert(0, '/home/deploy/musicmix_ref')
from win import up, run

script = r'''
import os, subprocess, sys, time
os.environ['LOCALAPPDATA'] = r'C:\MMFuncData'
sys.path.insert(0, r'C:\Build_MusicMix')
import musicmix as mm

base = r'C:\MMFuncData'
tools = os.path.join(os.environ['LOCALAPPDATA'], r'Programs\MusicMix Studio\tools')
if not os.path.isdir(tools):
    tools = r'C:\Build_MusicMix\tools'
mm.media_tool = lambda name: os.path.join(tools, name + '.exe')
ff, fp = mm.media_tool('ffmpeg'), mm.media_tool('ffprobe')
for d in ('music', 'video', 'out', 'lyr'):
    os.makedirs(os.path.join(base, d), exist_ok=True)

def sh(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print('  CMD FAIL', r.stderr[-200:])
    return r

sh([ff, '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', 'sine=frequency=330:duration=30',
    '-c:a', 'libmp3lame', '-b:a', '192k', os.path.join(base, 'music', 'nhac1.mp3')])
sh([ff, '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=1920x1080:rate=30:duration=14',
    '-c:v', 'libx264', '-pix_fmt', 'yuv420p', os.path.join(base, 'video', 'clip A.mp4')])
sh([ff, '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', 'smptehdbars=size=1920x1080:rate=30:duration=10',
    '-c:v', 'libx264', '-pix_fmt', 'yuv420p', os.path.join(base, 'video', 'clip B.mp4')])
open(os.path.join(base, 'lyr', 'nhac1.lrc'), 'w', encoding='utf-8').write(
    '[00:00.00]Dong nhac dau tien\n[00:04.00]Tieng Viet co dau: e o u\n[00:07.00]Cau cuoi\n')

def cfg(**kw):
    c = {
        'folders': [os.path.join(base, 'music'), '', '', ''], 'counts': [1, 0, 0, 0],
        'video': os.path.join(base, 'video'), 'output': os.path.join(base, 'out'),
        'output_format': mm.FORMAT_MP4, 'mode': '1 tổ hợp', 'loop_single_video': False,
        'trans_enabled': True, 'trans_seconds': '0.8', 'trans_style': 'Kết hợp (ngẫu nhiên)',
        'playlists': 1, 'start': 1, 'name': 'func', 'duration_mode': 'time',
        'minimum': 8, 'maximum': 8, 'fade': '2', 'quality': '720p30', 'video_bitrate': '',
        'acceleration': 'CPU', 'fx_enabled': False, 'fx_choice': mm.oe.EFFECT_NAMES[0],
        'fx_pool': [], 'fx_per_song': False, 'fx_opacity': '100', 'cw_enabled': False,
        'cw_items': [], 'cw_circle': '70', 'cw_line': '60', 'cw_opacity': '100',
        'cta_enabled': False, 'cta_buttons': [], 'cta_corner': 'Giữa dưới', 'cta_min': '0.1', 'cta_max': '0.2',
        'sfx_enabled': False, 'sfx_banks': [], 'sfx_gain': '-12', 'cam_enabled': False,
        'cam_style': mm.oc.CAM_STYLES[2], 'cam_parts': [], 'cam_label': '', 'cam_iso': '400',
        'cam_f': '2.8', 'cam_speed': '1/60', 'cam_awb': 'AWB', 'lyr_enabled': False,
        'lyr_folder': '', 'lyr_font': 'Segoe UI', 'lyr_font_file': '', 'lyr_size': 'Vừa',
        'lyr_custom': '', 'lyr_pos': 'Dưới', 'lyr_x': '50', 'lyr_y': '90',
        'lyr_color': 'FFFFFF', 'lyr_style': 'Viền đen',
    }
    c.update(kw)
    return c

def probe(path):
    r = sh([fp, '-v', 'error', '-show_entries',
            'stream=codec_type,codec_name,width,height,r_frame_rate,bit_rate,channels,sample_rate:format=duration,size',
            '-of', 'compact=nk=0', path])
    return ' | '.join(l.strip() for l in r.stdout.strip().splitlines())

def clean():
    for f in os.listdir(os.path.join(base, 'out')):
        try: os.remove(os.path.join(base, 'out', f))
        except OSError: pass

cases = [
    ('1. MP4 720p loop 1 video + camera rec', dict(loop_single_video=True, cam_enabled=True,
        cam_style=mm.oc.CAM_STYLES[0], cam_parts=['rec'])),
    ('2. MP4 1080p 2 clip + chuyen canh + du lop phu', dict(quality='1080p30', fx_enabled=True,
        fx_choice=mm.oe.EFFECT_NAMES[0], fx_pool=[mm.oe.EFFECT_NAMES[0]], fx_per_song=True,
        cw_enabled=True, cw_items=[mm.ocw.NAMES[4]], cta_enabled=True, cta_buttons=[mm.ob.CTA_NAMES[1]],
        sfx_enabled=True, sfx_banks=[mm.osf.BANK_NAMES[0]], cam_enabled=True,
        cam_style=mm.oc.CAM_STYLES[2], cam_parts=list(mm.oc.CAM_PARTS))),
    ('3. MP3 320k', dict(output_format=mm.FORMAT_MP3)),
    ('4. MP4 + lyric .lrc', dict(lyr_enabled=True, lyr_folder=os.path.join(base, 'lyr'))),
    ('5. MP4 theo so bai (songs mode)', dict(duration_mode='songs', counts=[1, 0, 0, 0])),
    ('6. MP4 6 kieu song khac nhau', dict(cw_enabled=True, cw_items=list(mm.ocw.NAMES))),
]
for name, kw in cases:
    clean()
    t = time.time()
    try:
        mm.Renderer().render(cfg(**kw))
        dt = round(time.time() - t, 1)
        files = sorted(os.listdir(os.path.join(base, 'out')))
        print(f'[OK] {name} -> {files} ({dt}s)')
        for f in files[:2]:
            print('     ', probe(os.path.join(base, 'out', f))[:260])
    except Exception as exc:
        print(f'[FAIL] {name}: {type(exc).__name__}: {str(exc)[:400]}')
'''
open('/tmp/win_funcmatrix.py', 'w', encoding='utf-8').write(script)
print('up', up('/tmp/win_funcmatrix.py', r'C:\Build_MusicMix\win_funcmatrix.py'))
out, err = run(r'''
Remove-Item -Recurse -Force C:\MMFuncData -ErrorAction SilentlyContinue
C:\Python311Tk\python.exe C:\Build_MusicMix\win_funcmatrix.py 2>&1
''', timeout=1500)
print(out[-5000:])
print('ERR', err[:500])
