@echo off
setlocal
cd /d "%~dp0"
tasklist /fi "IMAGENAME eq frpc.exe" /fo csv 2>nul | findstr /i "frpc.exe" >nul && (echo [RC] frpc already running. & exit /b 0)
start "RC-frpc" /min cmd /c "D:\stzb-tunnel\frpc.exe -c D:\AI\RemoteControl\frpc.toml > D:\AI\RemoteControl\frpc.log 2>&1"
echo [RC] frpc started: 35.212.227.85:8443 -> 127.0.0.1:8090