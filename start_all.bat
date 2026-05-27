@echo off
echo Starting ChoiceBot Deployment (Server + Tunnel)...
start "ChoiceBot Server" cmd /k "d:\Projects\choicebot\start_server.bat"
timeout /t 1
start "Cloudflare Tunnel" cmd /k "d:\Projects\choicebot\start_tunnel.bat"
echo Done! Visit https://amxsvip.site
