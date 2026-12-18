import sys; sys.path.insert(0, '/home/deploy/musicmix_ref')
from win import run

out, err = run(r'''
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Stop-Process -Name 'MusicMix Studio' -Force -ErrorAction SilentlyContinue
if (Test-Path C:\MMTest) { Remove-Item -Recurse -Force C:\MMTest }
if (Test-Path C:\tmp\release_setup.exe) { Remove-Item C:\tmp\release_setup.exe -Force }
Invoke-WebRequest -Uri 'https://github.com/aoepro/MusicMixStudio/releases/latest/download/MusicMix-Studio-Setup.exe' -OutFile C:\tmp\release_setup.exe -UseBasicParsing
$h = (Get-FileHash C:\tmp\release_setup.exe -Algorithm SHA256).Hash.ToLower()
"downloaded sha256=" + $h
"size=" + (Get-Item C:\tmp\release_setup.exe).Length
$p = Start-Process -FilePath C:\tmp\release_setup.exe -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/DIR=C:\MMTest' -PassThru -Wait
"install exit=" + $p.ExitCode
"files installed:"
Get-ChildItem C:\MMTest | ForEach-Object { if ($_.PSIsContainer) { '  [D] ' + $_.Name } else { '  ' + $_.Name + ' ' + [math]::Round($_.Length/1KB) + 'KB' } }
"assets=" + (Get-ChildItem C:\MMTest\_internal\assets -Recurse -File | Measure-Object).Count + " tools=" + (Get-ChildItem C:\MMTest\tools -File | Measure-Object).Count
''', timeout=600)
print(out[-2500:]); print('ERR', err[:600])
