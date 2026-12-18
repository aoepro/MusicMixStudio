import sys; sys.path.insert(0, '/home/deploy/musicmix_ref')
from win import up, run

print('up', up('/tmp/shot_ui3.py', r'C:\Build_MusicMix\shot_ui3.py'))

ps = r'''
Get-Process python -ErrorAction SilentlyContinue | Where-Object { $_.SessionId -eq 2 } | Stop-Process -Force -ErrorAction SilentlyContinue
Stop-ScheduledTask -TaskName 'MMShot' -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force C:\tmp\shots -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force -Path C:\tmp\shots | Out-Null
$runner = @'
@echo off
C:\Python311Tk\python.exe C:\Build_MusicMix\shot_ui3.py > C:\tmp\shots\ui.log 2>&1
'@
Set-Content -Path C:\tmp\shots\run_ui.bat -Value $runner -Encoding ASCII
$action = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument '/c C:\tmp\shots\run_ui.bat'
$principal = New-ScheduledTaskPrincipal -UserId 'Administrator' -LogonType Interactive -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 3)
Register-ScheduledTask -TaskName 'MMShot' -Action $action -Principal $principal -Settings $settings -Force | Out-Null
Start-ScheduledTask -TaskName 'MMShot'
Start-Sleep -Seconds 25
"--- progress ---"
Get-Content C:\tmp\shots\ui_progress.txt -ErrorAction SilentlyContinue
"--- files ---"
Get-ChildItem C:\tmp\shots | ForEach-Object { $_.Name + ' ' + [math]::Round($_.Length/1KB) + 'KB' }
"--- ui.log ---"; Get-Content C:\tmp\shots\ui.log -ErrorAction SilentlyContinue | Select-Object -Last 10
'''
out, err = run(ps, timeout=300)
print(out[-2500:])
print('ERR', err[:500])
