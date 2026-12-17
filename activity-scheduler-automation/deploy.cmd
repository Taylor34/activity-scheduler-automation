@echo off
rem 雙擊這個檔就部署：重跑產生器 + 傳網頁 + 確認。要一起更新後台程式請在 PowerShell 打 .\deploy.ps1 -Server
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0deploy.ps1" %*
echo.
pause
