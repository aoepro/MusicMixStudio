import sys; sys.path.insert(0, '/home/deploy/musicmix_ref')
from win import up, run

print('uploaded', up('/tmp/python-3.11.9-amd64.exe', r'C:\tmp\python-3.11.9-amd64.exe'))
out, err = run(r'''
$p = Start-Process -FilePath 'C:\tmp\python-3.11.9-amd64.exe' -ArgumentList '/quiet','InstallAllUsers=0','TargetDir=C:\Python311Tk','Include_tcltk=1','Include_pip=1','PrependPath=0','Include_test=0','Include_launcher=0','Shortcuts=0' -PassThru -Wait
"python install exit=" + $p.ExitCode
Test-Path C:\Python311Tk\DLLs\_tkinter.pyd
Test-Path C:\Python311Tk\tcl
C:\Python311Tk\python.exe -c "import tkinter; print('tk', tkinter.TkVersion)"
C:\Python311Tk\python.exe -m pip install --quiet pillow pyinstaller 2>&1 | Select-Object -Last 2
C:\Python311Tk\python.exe -m PyInstaller --version
C:\Python311Tk\python.exe -c "import PIL; print('pillow', PIL.__version__)"
''', timeout=600)
print(out[-2000:]); print('ERR', err[:600])
