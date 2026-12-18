import sys, time, zipfile, pathlib
sys.path.insert(0, '/home/deploy/musicmix_ref')
from win import up, run

BASE = pathlib.Path('/home/deploy/projects/MusicMixStudio')


def make_zip(name, paths):
    out = BASE / name
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for p in paths:
            p = BASE / p
            if p.is_dir():
                for f in p.rglob('*'):
                    if f.is_file():
                        z.write(f, str(f.relative_to(BASE)))
            else:
                z.write(p, str(p.relative_to(BASE)))
    return out


src = make_zip('src.zip', ['musicmix.py', 'licensing.py', 'ui_icons.py', 'overlay_blocks.py',
                           'overlay_camera.py', 'overlay_clipwave.py', 'overlay_effects.py',
                           'overlay_lyrics.py', 'overlay_sfx.py', 'overlay_transitions.py',
                           'musicmix.ico', 'supabase.json', 'MusicMixStudio.iss', 'build.bat'])
assets = make_zip('/tmp/mm_assets_build.zip', ['assets'])
print('src', src.stat().st_size, 'assets', assets.stat().st_size)

print('upload src', up(str(src), r'C:\tmp\mm_src.zip'))
print('upload assets', up(str(assets), r'C:\tmp\mm_assets_build.zip'))

ps = r'''
New-Item -ItemType Directory -Force -Path C:\Build_MusicMix | Out-Null
"=== inno setup ==="
if (-not (Test-Path 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe')) {
  if (-not (Test-Path C:\tmp\innosetup.exe)) {
    Invoke-WebRequest -Uri 'https://github.com/jrsoftware/issrc/releases/download/is-6_7_4/innosetup-6.7.4.exe' -OutFile C:\tmp\innosetup.exe -UseBasicParsing
  }
  $p = Start-Process -FilePath C:\tmp\innosetup.exe -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/SP-' -PassThru -Wait
  "inno install exit=" + $p.ExitCode
}
Test-Path 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe'
"=== extract ==="
Expand-Archive -Path C:\tmp\mm_src.zip -DestinationPath C:\Build_MusicMix -Force
Expand-Archive -Path C:\tmp\mm_assets_build.zip -DestinationPath C:\Build_MusicMix -Force
if (Test-Path C:\Build_MusicMix\tools) { Remove-Item -Recurse -Force C:\Build_MusicMix\tools }
New-Item -ItemType Directory -Force -Path C:\Build_MusicMix\tools | Out-Null
Expand-Archive -Path C:\tmp\mm_tools.zip -DestinationPath C:\Build_MusicMix\xtmp -Force
Move-Item C:\Build_MusicMix\xtmp\tools\* C:\Build_MusicMix\tools\
Remove-Item -Recurse -Force C:\Build_MusicMix\xtmp
Get-ChildItem C:\Build_MusicMix | Select-Object -ExpandProperty Name
'''
out, err = run(ps, timeout=600)
print(out[-3000:])
print('ERR', err[:800])
