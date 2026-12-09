@echo off
rem Build a standalone PK Player folder in dist\pkplayer (requires: pip install pyinstaller pillow)
setlocal
cd /d "%~dp0"
python tools_make_icon.py || exit /b 1
python -m PyInstaller --noconfirm --clean --windowed --onedir --name pkplayer ^
  --icon assets\pkplayer.ico ^
  --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets ^
  --exclude-module PySide6.Qt3DCore --exclude-module PySide6.QtQuick --exclude-module PySide6.QtQml ^
  --exclude-module PySide6.QtPdf --exclude-module PySide6.QtCharts --exclude-module PySide6.QtDataVisualization ^
  --exclude-module PySide6.QtMultimedia --exclude-module PySide6.QtNetwork ^
  --exclude-module tkinter ^
  run.pyw || exit /b 1
rem Drop files a widgets app does not need
del /q dist\pkplayer\_internal\PySide6\opengl32sw.dll 2>nul
rmdir /s /q dist\pkplayer\_internal\PySide6\translations 2>nul
rem Licence texts must travel with the binaries
copy /y LICENSE dist\pkplayer\LICENSE.txt >nul
copy /y THIRD_PARTY_NOTICES.txt dist\pkplayer\ >nul
xcopy /y /i /q licenses dist\pkplayer\licenses >nul
echo Built dist\pkplayer\pkplayer.exe
