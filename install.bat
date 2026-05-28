@echo off
chcp 65001 >nul
title 渔夫日记 v2.0 - 安装程序

echo ===============================================
echo     渔夫日记 Fisherman's Diary v2.0 - 安装程序
echo     (便携版 · 免安装 · 数据随身)
echo ===============================================
echo.

:: Install directory
set "INSTALL_DIR=%APPDATA%\FishermanDiary"
echo [1/3] 复制程序到 %INSTALL_DIR%...
if not exist "%INSTALL_DIR%" mkdir "%INSTALL_DIR%"
copy /Y "%~dp0FishermanDiary.exe" "%INSTALL_DIR%\FishermanDiary.exe" >nul
copy /Y "%~dp0fisherman.bat" "%INSTALL_DIR%\fisherman.bat" >nul
echo 已复制完成

echo.
echo ===============================================
choice /C YN /M "是否开机自启动 (Y/N)？"
echo ===============================================
if errorlevel 2 goto :skip_startup

echo.
echo [2/3] 创建开机自启动...
set "STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
set "VBS_FILE=%STARTUP%\FishermanDiary.vbs"
echo Set WshShell = CreateObject("WScript.Shell") > "%VBS_FILE%"
echo WshShell.Run """%INSTALL_DIR%\FishermanDiary.exe""", 0, False >> "%VBS_FILE%"
echo 已创建开机启动项

:skip_startup
echo.
echo [3/3] 创建桌面快捷方式...
set "DESKTOP=%USERPROFILE%\Desktop"
powershell -Command "$s=(New-Object -COM WScript.Shell).CreateShortcut('%DESKTOP%\渔夫日记.lnk');$s.TargetPath='%INSTALL_DIR%\FishermanDiary.exe';$s.WorkingDirectory='%INSTALL_DIR%';$s.Description='摸鱼收入追踪悬浮窗 v2.0';$s.Save()" 2>nul
echo 已创建桌面快捷方式

echo.
echo ===============================================
echo    安装完成！
echo.
echo    程序已安装到: %INSTALL_DIR%
echo    双击桌面「渔夫日记」启动
echo    数据存储于 EXE 同目录 data\ 下（便携随身）
echo    
echo    v2.0 新功能：深色/浅色主题 | 最小化 | 退出按钮
echo ===============================================
pause
