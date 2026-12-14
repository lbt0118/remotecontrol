@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
if not exist "android\RemoteControl.apk" (
    echo [错误] 未找到 android\RemoteControl.apk,先跑 android\build_apk.bat
    pause
    exit /b 1
)
if not exist "backend\data\updates" mkdir "backend\data\updates"
copy /y "android\RemoteControl.apk" "backend\data\updates\RemoteControl.apk" >nul
set /p VCODE="输入新版本号 version_code(整数,例如 2): "
set /p VNAME="输入版本名 version_name(例如 1.0.1): "
set /p VLOG="输入更新说明: "
D:\ProgramData\miniconda3\python.exe -c "import json; json.dump({'version_code': int('%VCODE%'), 'version_name': '%VNAME%', 'changelog': '%VLOG%', 'force': False}, open('backend/data/updates/version.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=2)"
echo [完成] 已发布到 backend\data\updates\,App 启动即检测。记得 git push 让 GitHub 同步 APK。
pause