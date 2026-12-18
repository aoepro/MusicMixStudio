import sys
sys.path.insert(0, '/home/deploy/musicmix_ref')
from win import up, run

print('uploaded', up('/tmp/innosetup-6.7.4.exe', r'C:\tmp\innosetup-6.7.4.exe'))
out, err = run(r'''
$p = Start-Process -FilePath 'C:\tmp\innosetup-6.7.4.exe' -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/SP-' -PassThru -Wait
"inno install exit=" + $p.ExitCode
Test-Path 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe'
"=== Build dir ==="
Get-ChildItem C:\Build_MusicMix | ForEach-Object { if ($_.PSIsContainer) { '[D] ' + $_.Name } else { $_.Name + ' ' + [math]::Round($_.Length/1KB) + 'KB' } }
"=== assets ==="
(Get-ChildItem C:\Build_MusicMix\assets -Recurse -File -ErrorAction SilentlyContinue | Measure-Object).Count
"=== tools ==="
(Get-ChildItem C:\Build_MusicMix\tools -File -ErrorAction SilentlyContinue | Measure-Object).Count
''', timeout=400)
print(out[-2500:])
print('ERR', err[:500])
