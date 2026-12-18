import sys; sys.path.insert(0, '/home/deploy/musicmix_ref')
from win import up, run

script = r'''
import os, subprocess, sys, time
os.environ['LOCALAPPDATA'] = r'C:\MMFuncData2'
sys.path.insert(0, r'C:\Build_MusicMix')
import musicmix as mm
import overlay_transitions as ot, overlay_camera as oc, overlay_blocks as ob, overlay_sfx as osf
import overlay_clipwave as ocw, overlay_lyrics as oly, overlay_effects as oe

base = r'C:\MMFuncData2'
tools = r'C:\Build_MusicMix\tools'
mm.media_tool = lambda name: os.path.join(tools, name + '.exe')
ff, fp = mm.media_tool('ffmpeg'), mm.media_tool('ffprobe')
for d in ('music1', 'music2', 'video', 'out', 'lyr'):
    os.makedirs(os.path.join(base, d), exist_ok=True)

def sh(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)

def tone(path, f, dur):
    sh([ff, '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', f'sine=frequency={f}:duration={dur}',
        '-c:a', 'libmp3lame', '-b:a', '192k', path])

def clip(path, src, dur, size='1920x1080'):
    sh([ff, '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', f'{src}=size={size}:rate=30:duration={dur}',
        '-c:v', 'libx264', '-pix_fmt', 'yuv420p', path])

tone(os.path.join(base, 'music1', 'a1.mp3'), 330, 25)
tone(os.path.join(base, 'music1', 'a2.mp3'), 440, 25)
tone(os.path.join(base, 'music2', 'b1.mp3'), 550, 25)
clip(os.path.join(base, 'video', 'clip A.mp4'), 'testsrc2', 14)
clip(os.path.join(base, 'video', 'clip B.mp4'), 'smptehdbars', 10)
clip(os.path.join(base, 'video', 'clip C.mp4'), 'rgbtestsrc', 8)
open(os.path.join(base, 'lyr', 'a1.lrc'), 'w', encoding='utf-8').write(
    '[00:00.00]Dong 1 tieng Viet co dau: e o u\n[00:04.00]Dong 2\n')
open(os.path.join(base, 'lyr', 'a1.srt'), 'w', encoding='utf-8').write(
    '1\n00:00:00,000 --> 00:00:04,000\nDong SRT so 1\n\n2\n00:00:04,000 --> 00:00:09,000\nDong SRT so 2\n')
fontfile = r'C:\Windows\Fonts\arial.ttf'

def cfg(**kw):
    c = {
        'folders': [os.path.join(base, 'music1'), '', '', ''], 'counts': [1, 0, 0, 0],
        'video': os.path.join(base, 'video'), 'output': os.path.join(base, 'out'),
        'output_format': mm.FORMAT_MP4, 'mode': '1 tổ hợp', 'loop_single_video': False,
        'trans_enabled': True, 'trans_seconds': '0.8', 'trans_style': ot.MIX_LABEL,
        'playlists': 1, 'start': 1, 'name': 'func2', 'duration_mode': 'time',
        'minimum': 5, 'maximum': 5, 'fade': '2', 'quality': '720p30', 'video_bitrate': '',
        'acceleration': 'CPU', 'fx_enabled': False, 'fx_choice': oe.RANDOM_LABEL,
        'fx_pool': [], 'fx_per_song': False, 'fx_opacity': '100', 'cw_enabled': False,
        'cw_items': [], 'cw_circle': '70', 'cw_line': '60', 'cw_opacity': '100',
        'cta_enabled': False, 'cta_buttons': [], 'cta_corner': 'Giữa dưới', 'cta_min': '0.1', 'cta_max': '0.2',
        'sfx_enabled': False, 'sfx_banks': [], 'sfx_gain': '-12', 'cam_enabled': False,
        'cam_style': oc.CAM_STYLES[0], 'cam_parts': [], 'cam_label': '', 'cam_iso': '400',
        'cam_f': '2.8', 'cam_speed': '1/60', 'cam_awb': 'AWB', 'lyr_enabled': False,
        'lyr_folder': '', 'lyr_font': 'Segoe UI', 'lyr_font_file': '', 'lyr_size': 'Vừa',
        'lyr_custom': '', 'lyr_pos': 'Dưới', 'lyr_x': '50', 'lyr_y': '90',
        'lyr_color': 'Trắng', 'lyr_style': 'Viền đen',
    }
    c.update(kw)
    return c

def clean():
    out = os.path.join(base, 'out')
    for f in os.listdir(out):
        try: os.remove(os.path.join(out, f))
        except OSError: pass

def probe(path):
    r = sh([fp, '-v', 'error', '-show_entries',
            'stream=codec_type,codec_name,width,height,r_frame_rate,bit_rate:format=duration,size',
            '-of', 'compact=nk=0', path])
    return ' | '.join(l.strip() for l in r.stdout.strip().splitlines())

def run_case(title, **kw):
    clean()
    t = time.time()
    try:
        mm.Renderer().render(cfg(**kw))
        dt = round(time.time() - t, 1)
        files = sorted(f for f in os.listdir(os.path.join(base, 'out')) if f.lower().endswith(('.mp4', '.mp3')))
        info = ''
        if files:
            info = probe(os.path.join(base, 'out', files[0]))[:200]
        print(f'[OK] {title} -> {files} ({dt}s) {info}')
    except Exception as exc:
        print(f'[FAIL] {title}: {type(exc).__name__}: {str(exc)[:300]}')

# 1. chế độ nhiều tổ hợp
run_case('1. 2 to hop (2 nhom nhac)', **{'mode': '2 tổ hợp', 'folders': [os.path.join(base, 'music1'), os.path.join(base, 'music2'), '', ''],
      'counts': [1, 1, 0, 0]})
run_case('1b. 4 to hop day du nhom', **{'mode': '4 tổ hợp', 'folders': [os.path.join(base, 'music1'), os.path.join(base, 'music2'),
      os.path.join(base, 'music1'), os.path.join(base, 'music2')], 'counts': [1, 1, 1, 1], 'maximum': 8, 'minimum': 8})
# 2. nhiều playlist + STT bắt đầu + tên
run_case('2. 2 playlist STT 5 ten Piano chill', playlists=2, start=5, name='Piano chill')
# 3. chất lượng cao + bitrate đè
run_case('3. 1440p30 bitrate 12', quality='1440p30', video_bitrate='12', minimum=4, maximum=4)
run_case('3b. 4K30 mac dinh', quality='4K30', minimum=3, maximum=3)
# 4. MP3 + fade
run_case('4. MP3 320k fade 2', output_format=mm.FORMAT_MP3, fade='2', playlists=1)
# 5. tất cả kiểu chuyển cảnh
for st in ot.NAMES:
    run_case(f'5. chuyen canh "{st}"', trans_style=st, minimum=4, maximum=4)
# 6. 8 kiểu khung máy quay clip
for i, st in enumerate(oc.CAM_STYLES[1:], 1):
    run_case(f'6.{i} camera clip {st[:22]}', cam_enabled=True, cam_style=st, minimum=4, maximum=4)
# 7. CTA 4 bộ + sfx + 6 kiểu sóng
run_case('7. CTA 4 bo + sfx + 6 song + 18 hieu ung', cta_enabled=True, cta_buttons=list(ob.CTA_NAMES),
         sfx_enabled=True, sfx_banks=list(osf.BANK_NAMES), cw_enabled=True, cw_items=list(ocw.NAMES),
         fx_enabled=True, fx_choice=oe.RANDOM_LABEL, fx_pool=list(oe.EFFECT_NAMES), fx_per_song=True,
         cam_enabled=True, cam_style=oc.CAM_STYLES[0], cam_parts=list(oc.CAM_PARTS),
         minimum=5, maximum=5)
# 8. lyric: srt, kiểu chữ, vị trí, font file, cỡ tự nhập, màu
run_case('8. lyric .lrc mac dinh', lyr_enabled=True, lyr_folder=os.path.join(base, 'lyr'), minimum=5, maximum=5)
run_case('8b. lyric .srt + font file arial + Tu chon + Nen hop mo + Vang',
         lyr_enabled=True, lyr_folder=os.path.join(base, 'lyr'), lyr_font_file=fontfile,
         lyr_pos='Tự chọn', lyr_x='50', lyr_y='70', lyr_style='Nền hộp mờ', lyr_color='Vàng',
         lyr_size='Tự nhập', lyr_custom='8')
run_case('8c. lyric Giua + Bong do + Xanh la', lyr_enabled=True, lyr_folder=os.path.join(base, 'lyr'),
         lyr_pos='Giữa', lyr_style='Bóng đổ', lyr_color='Xanh lá')
# 9. Loop 1 video
run_case('9. Loop 1 video', loop_single_video=True, minimum=9, maximum=9)
# 10. Tắt giới hạn thời lượng (theo hết bài nhạc ngắn)
run_case('10. Tat gioi han thoi luong', loop_single_video=True, duration_mode='songs', counts=[1, 0, 0, 0], minimum=0, maximum=0)
'''
open('/tmp/win_funcmatrix2.py', 'w', encoding='utf-8').write(script)
print('up', up('/tmp/win_funcmatrix2.py', r'C:\Build_MusicMix\win_funcmatrix2.py'))
out, err = run(r'''
Remove-Item -Recurse -Force C:\MMFuncData2 -ErrorAction SilentlyContinue
C:\Python311Tk\python.exe C:\Build_MusicMix\win_funcmatrix2.py 2>&1
''', timeout=2400)
print(out[-6000:])
print('ERR', err[:400])
