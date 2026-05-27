@echo off
:: ChoiceBot 开机自启注册脚本 (需要管理员权限运行)
:: 注册两个定时任务：Flask 服务器 + Cloudflare 隧道

echo [1/2] 注册 ChoiceBot 服务器自启任务...
schtasks /Create /TN "ChoiceBot-Server" /TR "cmd /c \"set PYTHONIOENCODING=utf-8 && cd /d d:\Projects\choicebot && .venv\Scripts\python.exe serve.py\"" /SC ONLOGON /RL HIGHEST /F

echo [2/2] 注册 Cloudflare Tunnel 自启任务...
schtasks /Create /TN "ChoiceBot-Tunnel" /TR "cmd /c \"cd /d d:\Projects\choicebot && timeout /t 10 && cloudflared.exe tunnel --protocol http2 run choicebot-tunnel\"" /SC ONLOGON /RL HIGHEST /F

echo.
echo ✅ 注册完成! 下次开机登录后将自动启动。
echo    - 手动启动: schtasks /Run /TN "ChoiceBot-Server"
echo    - 手动停止: schtasks /End /TN "ChoiceBot-Server"
echo    - 删除任务: schtasks /Delete /TN "ChoiceBot-Server" /F
pause
