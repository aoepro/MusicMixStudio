@echo off
setlocal
set PY=C:\Python311Tk\python.exe
cd /d C:\Build_MusicMix
if not exist dist mkdir dist
%PY% -m PyInstaller --noconfirm --clean --onedir --windowed --name "MusicMix Studio" ^
  --icon musicmix.ico --add-data "assets;assets" --hidden-import PIL._tkinter_finder musicmix.py
if errorlevel 1 exit /b 1
copy /y supabase.json "dist\MusicMix Studio\supabase.json" >nul
if not exist "dist\MusicMix Studio\tools" mkdir "dist\MusicMix Studio\tools"
xcopy /y /e /i tools "dist\MusicMix Studio\tools" >nul
if not exist "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" (
  echo KHONG THAY INNO SETUP 6
  exit /b 1
)
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" MusicMixStudio.iss
if errorlevel 1 exit /b 1
%PY% -c "import hashlib,pathlib;p=pathlib.Path('dist/MusicMix-Studio-Setup.exe');h=hashlib.sha256(p.read_bytes()).hexdigest();pathlib.Path(str(p)+'.sha256').write_text(h+'  '+p.name+'\n');print('SHA256',h,round(p.stat().st_size/1048576,1),'MB')"
echo BUILD OK
