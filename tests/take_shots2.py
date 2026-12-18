import sys; sys.path.insert(0, '/home/deploy/musicmix_ref')
from win import up, run

print('up', up('/tmp/shot_ui2.py', r'C:\Build_MusicMix\shot_ui2.py'))
print('up', up('/tmp/shot_license2.py', r'C:\Build_MusicMix\shot_license2.py'))

ps = r'''
Get-Process python -ErrorAction SilentlyContinue | Where-Object { $_.SessionId -eq 2 } | Stop-Process -Force -ErrorAction SilentlyContinue
Stop-ScheduledTask -TaskName 'MMShot' -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force C:\tmp\shots -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force -Path C:\tmp\shots | Out-Null
$runner = @'
@echo off
C:\Python311Tk\python.exe C:\Build_MusicMix\shot_ui2.py > C:\tmp\shots\ui.log 2>&1
C:\Python311Tk\python.exe C:\Build_MusicMix\shot_license2.py > C:\tmp\shots\license.log 2>&1
'@
Set-Content -Path C:\tmp\shots\run_shots.bat -Value $runner -Encoding ASCII
$action = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument '/c C:\tmp\shots\run_shots.bat'
$principal = New-ScheduledTaskPrincipal -UserId 'Administrator' -LogonType Interactive -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 4)
Register-ScheduledTask -TaskName 'MMShot' -Action $action -Principal $principal -Settings $settings -Force | Out-Null
Start-ScheduledTask -TaskName 'MMShot'
Start-Sleep -Seconds 50
Get-ChildItem C:\tmp\shots | ForEach-Object { $_.Name + ' ' + [math]::Round($_.Length/1KB) + 'KB' }
"--- ui.log ---"; Get-Content C:\tmp\shots\ui.log -ErrorAction SilentlyContinue | Select-Object -Last 8
"--- lic.log ---"; Get-Content C:\tmp\shots\license.log -ErrorAction SilentlyContinue | Select-Object -Last 8
"--- done ---"; Get-Content C:\tmp\shots\license_done.txt -ErrorAction SilentlyContinue
'''
out, err = run(ps, timeout=400)
print(out[-2500:])
print('ERR', err[:600])
