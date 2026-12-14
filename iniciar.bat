@echo off
rem Executado automaticamente ao entrar no Windows (atalho na pasta Inicializar).
chcp 65001 >nul
title Resgate Grátis
cd /d "%~dp0"
set PYTHONUTF8=1
".venv\Scripts\python.exe" -m resgategratis resgatar --inicializacao
