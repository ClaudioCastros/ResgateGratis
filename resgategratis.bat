@echo off
rem Atalho para os comandos: resgategratis login | status | resgatar | historico | instalar
chcp 65001 >nul
set PYTHONUTF8=1
"%~dp0.venv\Scripts\python.exe" -m resgategratis %*
