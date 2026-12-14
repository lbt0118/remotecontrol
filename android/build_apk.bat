@echo off
setlocal
set SDK=D:\Dev\Android\Sdk
set BT=%SDK%\build-tools\34.0.0
set AJ=%SDK%\platforms\android-34\android.jar
set JDK=D:\Dev\Java\jdk-17\bin
set SRC=%~dp0app\src\main
set B=%~dp0build

if exist "%B%" rmdir /s /q "%B%"
mkdir "%B%\gen" "%B%\obj" "%B%\dex" 2>nul

"%BT%\aapt2.exe" compile --dir "%SRC%\res" -o "%B%\res.zip" || goto :err
"%BT%\aapt2.exe" link -o "%B%\base.apk" -I "%AJ%" --manifest "%SRC%\AndroidManifest.xml" --java "%B%\gen" "%B%\res.zip" || goto :err
"%JDK%\javac.exe" -encoding UTF-8 -source 8 -target 8 -classpath "%AJ%" -d "%B%\obj" "%B%\gen\local\remotecontrol\R.java" "%SRC%\java\local\remotecontrol\MainActivity.java" "%SRC%\java\local\remotecontrol\RcProvider.java" || goto :err
pushd "%B%\obj" && "%JDK%\jar.exe" cf "%B%\classes.jar" local && popd
"%JDK%\java.exe" -cp "%BT%\lib\d8.jar" com.android.tools.r8.D8 --release --min-api 24 --lib "%AJ%" --output "%B%\dex" "%B%\classes.jar" || goto :err
copy /y "%B%\base.apk" "%B%\app.unsigned.apk" >nul
pushd "%B%\dex" && "%JDK%\jar.exe" uf "%B%\app.unsigned.apk" classes.dex && popd
"%BT%\zipalign.exe" -f 4 "%B%\app.unsigned.apk" "%B%\app.aligned.apk" || goto :err
if not exist "%~dp0debug.keystore" "%JDK%\keytool.exe" -genkeypair -keystore "%~dp0debug.keystore" -storepass android -alias androiddebugkey -keypass android -dname "CN=Android Debug,O=Android,C=US" -keyalg RSA -validity 10000
"%BT%\apksigner.bat" sign --ks "%~dp0debug.keystore" --ks-pass pass:android --out "%~dp0RemoteControl.apk" "%B%\app.aligned.apk" || goto :err
echo OK: %~dp0RemoteControl.apk
exit /b 0
:err
echo BUILD FAILED
exit /b 1