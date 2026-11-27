@echo off
rem  .\hand_test quiet   starts it without opening a new browser tab
if /i not "%~1"=="quiet" start "" http://localhost:8765
py -B "%~dp0hand\hand_server.py"
