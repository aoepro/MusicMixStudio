import sys; sys.path.insert(0, '/home/deploy/musicmix_ref')
from win import run

ps = r'''
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Stop-Process -Name 'MusicMix Studio' -Force -ErrorAction SilentlyContinue

# gỡ bản test cũ nếu có
if (Test-Path 'C:\MMTest\unins000.exe') {
  Start-Process -FilePath 'C:\MMTest\unins000.exe' -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART' -Wait
  Start-Sleep -Seconds 2
  if (Test-Path C:\MMTest) { Remove-Item -Recurse -Force C:\MMTest -ErrorAction SilentlyContinue }
}
if (Test-Path 'C:\tmp\mm148_setup.exe') { Remove-Item C:\tmp\mm148_setup.exe -Force }

Invoke-WebRequest -Uri 'https://github.com/aoepro/MusicMixStudio/releases/latest/download/MusicMix-Studio-Setup.exe' -OutFile C:\tmp\mm148_setup.exe -UseBasicParsing
$h = (Get-FileHash C:\tmp\mm148_setup.exe -Algorithm SHA256).Hash.ToLower()
"downloaded sha256=$h size=" + (Get-Item C:\tmp\mm148_setup.exe).Length

$p = Start-Process -FilePath C:\tmp\mm148_setup.exe -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/TASKS=desktopicon' -PassThru -Wait
"install exit=" + $p.ExitCode
$lic = Join-Path $env:LOCALAPPDATA 'MusicMixStudio'
New-Item -ItemType Directory -Force -Path $lic | Out-Null
Set-Content -Path "$lic\license.key" -Value 'xanh-musicmix-lifetime-2026' -Encoding ASCII -NoNewline
"license.key written auto-activation"

$dir = Join-Path $env:LOCALAPPDATA 'Programs\MusicMix Studio'
"install dir: $dir exists=" + (Test-Path $dir)
if (Test-Path $dir) {
  Get-ChildItem $dir | ForEach-Object { if ($_.PSIsContainer) { '  [D] ' + $_.Name } else { '  ' + $_.Name + ' ' + [math]::Round($_.Length/1KB) + 'KB' } }
  "assets=" + (Get-ChildItem "$dir\_internal\assets" -Recurse -File | Measure-Object).Count + " tools=" + (Get-ChildItem "$dir\tools" -File | Measure-Object).Count
}
"shortcut desktop=" + (Test-Path "$env:USERPROFILE\Desktop\MusicMix Studio.lnk")
"shortcut startmenu=" + (Test-Path "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\MusicMix Studio.lnk")
$un = Get-ItemProperty 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*' -ErrorAction SilentlyContinue | Where-Object DisplayName -like '*MusicMix*'
"registry: " + $un.DisplayName + ' ' + $un.DisplayVersion + ' @ ' + $un.InstallLocation
'''
out, err = run(ps, timeout=600)
print(out[-2500:])
print('ERR', err[:600])
