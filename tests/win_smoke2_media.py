import sys; sys.path.insert(0, '/home/deploy/musicmix_ref')
from win import up, run

script = r'''
import sys, os, time
sys.path.insert(0, r'C:\MMTest\_internal')
os.environ['LOCALAPPDATA'] = r'C:\MMTestData2'

base = r'C:\MMTestData2'
ff = r'C:\MMTest\tools\ffmpeg.exe'
import shutil
for d in ('music', 'video', 'out'):
    os.makedirs(base + '\\' + d, exist_ok=True)
def run(cmd):
    import subprocess
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print('CMD FAIL', r.stderr[-300:])
    return r.returncode

run([ff, '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', 'sine=frequency=330:duration=40',
     '-c:a', 'libmp3lame', '-b:a', '192k', base + r'\music\nhac1.mp3'])
run([ff, '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', 'sine=frequency=550:duration=40',
     '-c:a', 'libmp3lame', '-b:a', '192k', base + r'\music\nhac2.mp3'])
run([ff, '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=1920x1080:rate=30:duration=12',
     '-c:v', 'libx264', '-pix_fmt', 'yuv420p', base + r'\video\clip A.mp4'])
run([ff, '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', 'smptehdbars=size=1920x1080:rate=30:duration=9',
     '-c:v', 'libx264', '-pix_fmt', 'yuv420p', base + r'\video\clip B.mp4'])

# test qua chính exe đóng gói: dùng module đã build? Chạy Renderer từ source cài đặt không có.
# -> dùng lại mã nguồn trong _internal của bản cài không có .py; nên chạy qua selftest của exe.
print('media ready')
'''
# NOTE: bản cài không có .py (đã frozen) -> test NVENC qua ffmpeg trực tiếp bằng bộ lọc của app.
print('uploaded', up('/tmp/win_smoke2_media.py', r'C:\Build_MusicMix\win_smoke2_media.py') if False else 'skip')
