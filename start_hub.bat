@echo off
setlocal
:: RemoteControl Hub: 0.0.0.0:8090,局域网直连 + 穿透都用它
powershell -NoProfile -Command "try { $c = New-Object Net.Sockets.TcpClient('127.0.0.1', 8090); $c.Close(); exit 0 } catch { exit 1 }"
if errorlevel 1 (
    echo [RC] Starting hub on 0.0.0.0:8090...
    start "RC-Hub" /min cmd /c "cd /d D:\AI\RemoteControl\backend && D:\ProgramData\miniconda3\python.exe -m uvicorn hub:app --host 0.0.0.0 --port 8090 > D:\AI\RemoteControl\backend\data\hub.log 2>&1"
) else (
    echo [RC] Hub 8090 already running.
)
if not exist D:\AI\RemoteControl\backend\data mkdir D:\AI\RemoteControl\backend\data
powershell -NoProfile -Command "for ($i=0; $i -lt 60; $i++) { try { $c = New-Object Net.Sockets.TcpClient('127.0.0.1', 8090); $c.Close(); $t = Invoke-RestMethod http://127.0.0.1:8090/api/token; Start-Process 'http://127.0.0.1:8090/?token=' + $t.token; exit 0 } catch { Start-Sleep -Seconds 1 } }; exit 1"