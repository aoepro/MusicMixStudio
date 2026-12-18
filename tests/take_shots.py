import sys; sys.path.insert(0, '/home/deploy/musicmix_ref')
from win import up, run

print('up1', up('/tmp/shot_ui.py', r'C:\Build_MusicMix\shot_ui.py'))
print('up2', up('/tmp/shot_license.py', r'C:\Build_MusicMix\shot_license.py'))

ps = r'''
Remove-Item -Recurse -Force C:\tmp\shots -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force -Path C:\tmp\shots | Out-Null

$runner = @'
@echo off
C:\Python311Tk\python.exe C:\Build_MusicMix\shot_ui.py > C:\tmp\shots\ui.log 2>&1
C:\Python311Tk\python.exe C:\Build_MusicMix\shot_license.py > C:\tmp\shots\license.log 2>&1
'@
Set-Content -Path C:\tmp\shots\run_shots.bat -Value $runner -Encoding ASCII

$action = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument '/c C:\tmp\shots\run_shots.bat'
$principal = New-ScheduledTaskPrincipal -UserId 'Administrator' -LogonType Password -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$task = New-ScheduledTask -Action $action -Principal $principal -Settings $settings
Register-ScheduledTask -TaskName 'MMShot' -InputObject $task -User 'Administrator' -Password 'Nyfh$7GW^8' -Force | Out-Null
Start-ScheduledTask -TaskName 'MMShot'
Start-Sleep -Seconds 45
Get-ChildItem C:\tmp\shots | ForEach-Object { $_.Name + ' ' + [math]::Round($_.Length/1KB) + 'KB' }
Get-Content C:\tmp\shots\ui.log -ErrorAction SilentlyContinue | Select-Object -Last 5
Get-Content C:\tmp\shots\license.log -ErrorAction SilentlyContinue | Select-Object -Last 5
'''
out, err = run(ps, timeout=400)
print(out[-2500:])
print('ERR', err[:800])
