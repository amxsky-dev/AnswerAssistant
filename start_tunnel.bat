@echo off
echo Starting Cloudflare Tunnel for amxsvip.site...
.\cloudflared.exe tunnel --protocol http2 run choicebot-tunnel
pause
